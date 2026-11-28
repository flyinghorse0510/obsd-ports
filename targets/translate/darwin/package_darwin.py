#!/usr/bin/env python3
"""
package_darwin.py -- `translate/darwin` (`macosx`) packaging adapter for `obsd-ports`.

Consumes staged port outputs under `build/openbsd/<ver>/translate/darwin-macosx/stage/`
and `built-ports.json`, producing:
  1. `bin/<sym>`: stripped (`strip -x`), two-level-namespace-verified, host-dylib-free,
     and validly ad-hoc signed (`codesign -f -s -`) arm64 Mach-O standalone binaries.
  2. `standalone.tsv`: `<name>\t<guest_path>\t<sym>\t<abs_bin_path>` (multi-call
     aliases point to the same `<abs_bin_path>` so `stage-rootfs.py` hardlinks them
     in `system.aar` by SHA-256).
  3. `ports-applets.tsv`: `<sym>\t<guest_path>\tobsd_tool_main\tbin/<sym>`.
  4. `sysroot/usr/local/...` + `ports-owners.db` + `ports-owners.tsv`.
  5. `packages/<pkgname>.tgz` + `packages/index.tsv`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Sequence, Set, Tuple

TARGETS_ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO_ROOT = TARGETS_ROOT.parent
if str(TARGETS_ROOT / "common") not in sys.path:
    sys.path.insert(0, str(TARGETS_ROOT / "common"))
if str(REPO_ROOT / "sdk/lib") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "sdk/lib"))

import packaging as common_pkg  # noqa: E402
import obsd_toolchain as ot  # noqa: E402


def die(msg: str) -> "NoReturn":
    sys.stderr.write(f"package_darwin (translate): {msg}\n")
    raise SystemExit(1)


def verify_and_sign_macho(bin_path: pathlib.Path, sdk: str) -> None:
    if not common_pkg.is_macho_file(bin_path):
        die(f"{bin_path}: not a Mach-O binary")

    # Strip non-global/debug symbols to keep system.aar compact
    subprocess.run(
        ["/usr/bin/xcrun", "--sdk", sdk, "strip", "-x", str(bin_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )

    # Verify dynamic imports: zero Homebrew / /usr/local / host libc++.1.dylib leaks
    otool_out = subprocess.check_output(
        ["/usr/bin/xcrun", "--sdk", sdk, "otool", "-L", str(bin_path)],
        text=True,
    )
    for ln in otool_out.splitlines()[1:]:
        dep = ln.strip().split(" (", 1)[0]
        if not dep:
            continue
        if "libc++" in dep or not (
            dep.startswith("/usr/lib/libSystem") or dep.startswith("/System/Library/Frameworks/")
        ):
            die(f"{bin_path}: forbidden dynamic library dependency '{dep}'")

    # Verify MH_TWOLEVEL (0x80) and !MH_FORCE_FLAT (0x100)
    hdr_out = subprocess.check_output(
        ["/usr/bin/xcrun", "--sdk", sdk, "otool", "-h", str(bin_path)],
        text=True,
    )
    checked_hdr = False
    for ln in hdr_out.splitlines():
        toks = ln.split()
        if toks and toks[0].startswith("0x"):
            flags = int(toks[-1], 16)
            if (flags & 0x80) == 0 or (flags & 0x100) != 0:
                die(f"{bin_path}: Mach-O header lacks MH_TWOLEVEL or sets MH_FORCE_FLAT (flags=0x{flags:x})")
            checked_hdr = True
    if not checked_hdr:
        die(f"{bin_path}: could not parse Mach-O header flags")

    bin_path.chmod(0o755)
    subprocess.run(
        ["/usr/bin/codesign", "--force", "--sign", "-", str(bin_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    )
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--verbose=1", str(bin_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    )


def _detect_reloc_main_symbol(sdk: str, obj_path: pathlib.Path, explicit_entry: str, env: Dict[str, str]) -> str:
    if explicit_entry and explicit_entry != "auto":
        return explicit_entry if explicit_entry.startswith("_") else f"_{explicit_entry}"
    out = subprocess.check_output(
        ["/usr/bin/xcrun", "--sdk", sdk, "nm", "-m", str(obj_path)],
        text=True,
        env=env,
    )
    defs: Set[str] = set()
    for ln in out.splitlines():
        s = ln.strip()
        if "(__TEXT," in s and " external " in f" {s} " and "non-external" not in s and "(undefined)" not in s:
            defs.add(s.split()[-1])
    for cand in ("_obsd_tool_main", "_main", "___main_argc_argv"):
        if cand in defs:
            return cand
    die(f"{obj_path}: no _main or _obsd_tool_main found in Mach-O relocatable object")


def package_translate_binaries(
    obsd_root: pathlib.Path,
    openbsd_version: str,
    lane_dir: pathlib.Path,
    stage_dir: pathlib.Path,
    records: Sequence[Dict[str, Any]],
    sdk: str,
) -> Tuple[List[Tuple[str, str, str, str]], Set[str]]:
    bin_dir = lane_dir / "bin"
    if bin_dir.exists():
        shutil.rmtree(bin_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)

    applets_dir = lane_dir / "applets"
    if applets_dir.exists():
        shutil.rmtree(applets_dir)
    applets_dir.mkdir(parents=True, exist_ok=True)

    common_pkg.assemble_darwin_shared_ports_archive(
        obsd_root=obsd_root,
        openbsd_version=openbsd_version,
        backend="translate",
        sdk=sdk,
        lane_dir=lane_dir,
        stage_dir=stage_dir,
        ot_mod=ot,
    )

    tc = ot.DarwinToolchain(
        openbsd_version=openbsd_version,
        backend="translate",
        sdk=sdk,
        obsd_root=obsd_root,
        stage_dir=stage_dir,
    )
    senv = tc.sanitized_env()
    objcopy = tc.find_llvm_objcopy()
    commons_tool = obsd_root / "tools/build/personalities/openbsd/backends/emulate/gen_guest_commons.py"
    reloc_objs_dir = lane_dir / "reloc-objs"

    standalone_rows: List[Tuple[str, str, str, str]] = []
    tsv_rows: List[Tuple[str, str, str, str]] = []
    bundle_tsv_rows: List[Tuple[str, str, str, str]] = []
    applet_guest_paths: Set[str] = set()
    seen_syms: Set[str] = set()

    with tempfile.TemporaryDirectory(prefix=f"obsd-translate-pkg-{openbsd_version}-") as td:
        tp = pathlib.Path(td)
        for rec in records:
            for app in rec.get("applets", []):
                sym, staged_bin, paths = common_pkg.resolve_applet_spec(stage_dir, rec, app, seen_syms, die)
                staged_sha = hashlib.sha256(staged_bin.read_bytes()).hexdigest()

                out_bin = (bin_dir / sym).resolve()
                shutil.copy2(staged_bin, out_bin)
                verify_and_sign_macho(out_bin, sdk)

                rel_obj = f"bin/{sym}"
                bundle_entry = "obsd_tool_main"
                bundle_rel_obj = rel_obj

                cand_reloc = reloc_objs_dir / f"{staged_sha}.o"
                if cand_reloc.is_file():
                    work_o = tp / f"{sym}.work.o"
                    extra_inputs = [str(stage_dir / x.lstrip("/")) for x in app.get("extra_libs", [])]
                    if extra_inputs:
                        subprocess.run(
                            [*tc.cc_cmd, "-arch", "arm64", "-nostdlib", "-Wl,-r,-S,-keep_private_externs", str(cand_reloc), *extra_inputs, "-o", str(work_o)],
                            env=senv,
                            check=True,
                        )
                    else:
                        shutil.copy2(cand_reloc, work_o)

                    nm_m = subprocess.check_output(["/usr/bin/xcrun", "--sdk", sdk, "nm", "-m", str(work_o)], text=True, env=senv)
                    if " (common) " in nm_m and commons_tool.is_file():
                        commons_c = tp / f"{sym}.commons.c"
                        commons_o = tp / f"{sym}.commons.o"
                        merged_o = tp / f"{sym}.nocommon.o"
                        subprocess.run([sys.executable, "-I", "-B", str(commons_tool), "--object", str(work_o), "--output", str(commons_c)], env=senv, check=True)
                        subprocess.run(
                            [*tc.cc_cmd, "-arch", "arm64", "-ffixed-x18", "-fno-omit-frame-pointer", "-fno-stack-protector", "-fno-common", "-O2", "-c", str(commons_c), "-o", str(commons_o)],
                            env=senv,
                            check=True,
                        )
                        subprocess.run([*tc.cc_cmd, "-arch", "arm64", "-nostdlib", "-Wl,-r,-S,-keep_private_externs", str(work_o), str(commons_o), "-o", str(merged_o)], env=senv, check=True)
                        work_o = merged_o

                    ot.retype_and_wrap_macho_ctors(tc, work_o, tp, [])
                    src_entry = _detect_reloc_main_symbol(sdk, work_o, app.get("entry", "auto"), senv)
                    ot.promote_macho_symbol_external(work_o, src_entry)
                    target_entry_c = f"obsd_applet_{sym}_main"
                    target_entry_macho = f"_{target_entry_c}"

                    undef_out = subprocess.check_output(["/usr/bin/xcrun", "--sdk", sdk, "nm", "-u", str(work_o)], text=True, env=senv)
                    needs_crypto_ctor = any(
                        u.startswith(("_SSL_", "_OPENSSL_", "_EVP_", "_CRYPTO_", "_X509_", "_BIO_", "_TLS_"))
                        for u in (ln.strip().split()[-1] for ln in undef_out.splitlines() if ln.strip())
                    )
                    if needs_crypto_ctor:
                        real_main_macho = f"___obsd_port_real_{sym}_main"
                        real_main_c = f"__obsd_port_real_{sym}_main"
                        subprocess.run([str(objcopy), "--redefine-sym", f"{src_entry}={real_main_macho}", str(work_o)], env=senv, check=True)
                        wrap_c = tp / f"{sym}.crypto_wrap.c"
                        wrap_o = tp / f"{sym}.crypto_wrap.o"
                        wrap_c.write_text(
                            "\n".join(
                                [
                                    "extern void openssl_init_crypto_constructor(void);",
                                    f"extern int {real_main_c}(int, char **, char **);",
                                    f"int {target_entry_c}(int argc, char **argv, char **envp);",
                                    f"int {target_entry_c}(int argc, char **argv, char **envp) {{",
                                    "\topenssl_init_crypto_constructor();",
                                    f"\treturn {real_main_c}(argc, argv, envp);",
                                    "}",
                                ]
                            )
                            + "\n",
                            encoding="utf-8",
                        )
                        subprocess.run(
                            [*tc.cc_cmd, "-arch", "arm64", "-ffixed-x18", "-fno-omit-frame-pointer", "-fno-stack-protector", "-fno-common", "-O2", "-c", str(wrap_c), "-o", str(wrap_o)],
                            env=senv,
                            check=True,
                        )
                        link_objs = [str(wrap_o), str(work_o)]
                    else:
                        if src_entry != target_entry_macho:
                            subprocess.run([str(objcopy), "--redefine-sym", f"{src_entry}={target_entry_macho}", str(work_o)], env=senv, check=True)
                        link_objs = [str(work_o)]

                    exp_file = tp / f"{sym}.exports"
                    exp_file.write_text(f"{target_entry_macho}\n", encoding="utf-8")
                    loc_obj = applets_dir / f"{sym}.o"
                    subprocess.run(
                        [
                            *tc.cc_cmd,
                            "-arch",
                            "arm64",
                            "-nostdlib",
                            "-Wl,-r,-S",
                            "-Wl,-rename_section,__TEXT,__gcc_except_tab,__TEXT,__const",
                            "-Wl,-rename_section,.note.gnu.proper,\"a\",__TEXT,__const",
                            f"-Wl,-exported_symbols_list,{exp_file}",
                            *link_objs,
                            "-o",
                            str(loc_obj),
                        ],
                        env=senv,
                        check=True,
                    )
                    bundle_entry = target_entry_c
                    bundle_rel_obj = f"applets/{sym}.o"

                for gp in paths:
                    name = os.path.basename(gp)
                    applet_guest_paths.add(gp)
                    standalone_rows.append((name, gp, sym, str(out_bin)))
                    tsv_rows.append((sym, gp, "obsd_tool_main", rel_obj))
                    bundle_tsv_rows.append((sym, gp, bundle_entry, bundle_rel_obj))

    standalone_rows.sort(key=lambda r: (r[1], r[0]))
    tsv_rows.sort(key=lambda r: (r[1], r[0]))
    bundle_tsv_rows.sort(key=lambda r: (r[1], r[0]))

    standalone_lines = ["# name\tguest_path\ttarget\tbin_path"] + [
        f"{nm}\t{gp}\t{tgt}\t{bp}" for nm, gp, tgt, bp in standalone_rows
    ]
    (lane_dir / "standalone.tsv").write_text("\n".join(standalone_lines) + "\n", encoding="utf-8")

    applet_lines = ["# sym\tguest_path\tentry_sym\tobj_path"] + [
        f"{sym}\t{gp}\t{ent}\t{obj}" for sym, gp, ent, obj in tsv_rows
    ]
    (lane_dir / "ports-applets.tsv").write_text("\n".join(applet_lines) + "\n", encoding="utf-8")

    bundle_applet_lines = ["# sym\tguest_path\tentry_sym\tobj_path"] + [
        f"{sym}\t{gp}\t{ent}\t{obj}" for sym, gp, ent, obj in bundle_tsv_rows
    ]
    (lane_dir / "ports-bundle-applets.tsv").write_text("\n".join(bundle_applet_lines) + "\n", encoding="utf-8")
    return tsv_rows, applet_guest_paths


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--openbsd-version", required=True)
    ap.add_argument("--backend", default="translate")
    ap.add_argument("--pal", default="darwin")
    ap.add_argument("--sdk", default="macosx")
    ap.add_argument("--libobsdcompat-root", required=True)
    ap.add_argument("--lane-dir", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()

    obsd_root = pathlib.Path(args.libobsdcompat_root).resolve()
    lane_dir = pathlib.Path(args.lane_dir).resolve()
    stage_dir = lane_dir / "stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    records = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))

    tsv_rows, applet_guest_paths = package_translate_binaries(
        obsd_root=obsd_root,
        openbsd_version=args.openbsd_version,
        lane_dir=lane_dir,
        stage_dir=stage_dir,
        records=records,
        sdk=args.sdk or "macosx",
    )
    copied_files, owner_count = common_pkg.stage_usr_local_sysroot(
        lane_dir=lane_dir,
        stage_dir=stage_dir,
        tsv_rows=tsv_rows,
        applet_guest_paths=applet_guest_paths,
        is_binary_object=common_pkg.is_macho_file,
        emit_svfs=False,
        record_applet_stubs_in_owners=True,
    )
    pkg_count = common_pkg.emit_port_packages(lane_dir=lane_dir, stage_dir=stage_dir, records=records)

    print(
        f"[package/{args.openbsd_version}/translate/darwin-{args.sdk or 'macosx'}] packaged {pkg_count} port(s) -> "
        f"{len(tsv_rows)} standalone path(s), {copied_files} /usr/local file(s), {owner_count} owner records in {lane_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
