# Declarative Port Recipe Contract (`ports/<portpath>/port.toml` & `extra/<portpath>/port.toml`)

Each ported package lives either at `ports/<portpath>/port.toml` (backed by immutable `vendor/openbsd/versions/$(OPENBSD_VERSION)/ports/<vendor_port>/`) or as a self-contained OpenBSD-style port under `extra/<portpath>/` (`Makefile`, optional `crates.inc`, `distinfo`, `pkg/DESCR`, `pkg/PLIST`, optional `patches/patch-*`, and `port.toml`, indexed in `config/extra/index.tsv`).

A single `port.toml` parameterizes cleanly across all **15 canonical matrix cells** (`OPENBSD_VERSION ∈ {7.8, 7.9, 8.0}` x 5 `(COMPAT_BACKEND, COMPAT_PAL)` cells: `emulate/{emscripten,wasi,darwin}` and `translate/{darwin,linux}`).

## Schema Reference

```toml
# Optional: defaults to directory path relative to ports/
port = "textproc/jq"
vendor_port = "textproc/jq"

# Topological build dependencies (built & staged into stage/usr/local first)
depends = ["textproc/oniguruma"]

# "gnu" (./configure) | "simple" | "cmake" | "meson" | "imake" | "make" | "cargo" | "script"
build_style = "gnu"
separate_build = false
use_gmake = true

# Optional 3D matrix eligibility gates (`only_versions` kept as alias for `only_for_versions`)
# only_for_versions = ["7.8", "7.9", "8.0"]
# only_for_backends = ["emulate", "translate"]
# only_for_pals = ["emscripten", "wasi", "darwin", "linux"]
# only_for_targets = ["emulate/emscripten"]
# not_for_versions = []
# not_for_backends = []
# not_for_pals = []
# not_for_targets = []

# Vendor patch & distpatch application in work/<port>/ (never mutates vendor/)
# OpenBSD PATCHFILES (e.g. bash53-001..) declared in vendor Makefile & distinfo
# are fetched, SHA256-verified, and applied automatically before vendor patches/patch-*.
apply_dist_patches = true
apply_vendor_patches = true
skip_vendor_patches = []
patch_strip = 0

# Compiler/linker additions (SDK already injects -O2, OpenBSD sysroot, and stage /usr/local)
cflags = []
cppflags = []
ldflags = []
libs = []
env = {}                       # in a value, ${VENDOR_PORT_DIR} is OpenBSD's directory of the port, ${OBSD_GUEST_ARCH} the machine

# Configure options (for build_style = "gnu" or "simple")
configure_script = "./configure"
configure_host = true          # passes --host=aarch64-unknown-openbsd<ver> --build=...
configure_default_args = true  # passes --prefix=/usr/local --sysconfdir=/etc --mandir=/usr/local/man --disable-shared --enable-static
configure_args = [
    "--with-oniguruma=/usr/local",
    "--disable-docs",
    "--disable-valgrind",
]

# In the argument lists of a recipe (configure_args, cmake_args, meson_args, imake_args, make_args,
# install_args), ${CC}, ${CXX}, ${CPP}, ${AR}, ${RANLIB}, ${LD}, ${NM}, ${STRIP}, ${CFLAGS}, ${CXXFLAGS},
# ${CPPFLAGS}, ${LDFLAGS} and ${OBSD_GUEST_ARCH} stand for the lane's own, and ${WRKDIR}, ${WRKSRC},
# ${WRKBUILD} for the port's work directories; ${LIBTOOL} is the libtool devel/libtool installs,
# for a port whose own libtool is broken (depend on devel/libtool and pass "LIBTOOL=${LIBTOOL}" in
# make_args and install_args, as OpenBSD does for every port); any other ${NAME} is
# passed on as written (so "--prefix=${DESTDIR}/usr/local" reaches a Makefile unchanged).

# Configure options for build_style = "cmake" and "meson" (passed to `cmake -S/-B` and `meson setup`).
# cmake is told where the base system's zlib, OpenSSL, expat and curses are (their headers, and a library
# file with nothing in it, since the base libraries are part of the runtime).
# meson always builds outside the sources, against a cross file the build tool writes for the lane;
# it needs `meson` and `ninja` on the host (PATH, or the Xenocara build's virtual environment).
cmake_args = []
meson_args = []

# build_style = "imake" (ports with CONFIGURE_STYLE = imake): the build tool builds imake, tradcpp and
# OpenBSD's imake configuration for the host once per release, from the sources and patches of the
# vendor ports devel/imake, devel/tradcpp and devel/imake-cf (in .cache/sdk/host-imake/<release>),
# runs imake for the OpenBSD target, then make with make_args / make_targets and
# `make install install.man` (install_target, install_args) into the stage.
imake_args = []

# Build & install overrides (for build_style = "make" or custom targets)
make_args = []
make_targets = []
install_target = "install"
install_use_destdir = true     # true -> DESTDIR=<stage>; false -> PREFIX=<stage>/usr/local
install_args = []

# Optional shell hooks (executed with bash -euo pipefail in WRKBUILD;
# $WRKSRC, $WRKBUILD, $WRKDIR (where the archives were unpacked), $STAGE_DIR, $PORT_DIR,
# $VENDOR_PORT_DIR, $PREFIX, $CC, $AR, $JOBS exported, and OpenBSD's $BSD_INSTALL_PROGRAM,
# _SCRIPT, _DATA, _MAN and their _DIR forms; `install` and `strip` on the PATH are the SDK's,
# and that `install` leaves out an owner or group it is asked for: the stage is the builder's).
# $STAGE_DIR (and DESTDIR) is a directory of the port's own, laid out like OpenBSD's fake directory;
# its files move to the lane's stage when the port has finished, so a hook may remove or rename
# anything under it.  What other ports installed is not there: it is found through the compiler,
# pkg-config and the build's PATH as usual.
# A gnu-style port gets OpenBSD's config.guess and config.sub (tools/gnu-config) before configure runs.
# wrksrc_subdir = "."  makes the unpacked directory itself the source directory (WRKDIST = ${WRKDIR}).
# wrkbuild_subdir = "build/generic"  builds in that directory of the sources, where its configure is
# (a port with WRKBUILD = ${WRKSRC}/build/generic).
# patch_subdir = "icu"  applies OpenBSD's patches there instead of in the source directory:
# they are written against WRKDIST, which some ports have above WRKSRC (icu/source).
# Archives: .tar.gz .tgz .tar.bz2 .tar.xz .tar.zst .tar.lz .tar.Z .tar .zip .shar.gz
# post_extract runs in WRKSRC before the patches (OpenBSD's post-extract and pre-patch); the others after.
post_extract = []
pre_configure = []
post_configure = []
pre_build = []
build_cmd = []
install_cmd = []
post_install = []

# Localized WASM64 applet exports (omit or leave empty for pure library ports like oniguruma)
[[applets]]
sym = "jq"
binary = "/usr/local/bin/jq"
paths = ["/usr/local/bin/jq"]
entry = "auto"                 # auto-detects __main_argc_argv, main, or obsd_tool_main

# Optional 6-layer 3D matrix overrides (resolved coarse -> specific:
# base -> [versions."<ver>"] -> [backends."<backend>"] -> [pals."<pal>"] ->
# [targets."<backend>/<pal>"] -> [matrix."<ver>/<backend>/<pal>"], shallow-merging `env`):
# [versions."7.8"]
# skip_vendor_patches = ["patch-foo"]
# [pals.darwin]
# cargo_features = ["portable-default"]
```

## Cargo (`MODULES = devel/cargo`) Recipe Fields

For `build_style = "cargo"` (typically under `extra/<category>/<name>/`):

```toml
build_style = "cargo"
cargo_packages = ["goose-cli"]
cargo_bins = ["goose"]
cargo_no_default_features = true
cargo_features = ["portable-default", "code-mode"]
cargo_args = []
cargo_patch_crates = {}
```

Generate `crates.inc` and `distinfo` automatically with `python3 -I tools/extra/gen_cargo_distinfo.py --port-dir extra/<category>/<name>`.

## Multi-Call Alias Example (`archivers/xz`)

```toml
[[applets]]
sym = "xz"
binary = "/usr/local/bin/xz"
paths = [
    "/usr/local/bin/xz",
    "/usr/local/bin/unxz",
    "/usr/local/bin/xzcat",
    "/usr/local/bin/lzma",
    "/usr/local/bin/unlzma",
    "/usr/local/bin/lzcat",
]
```

## Optional Port-Local Files

- `ports/<portpath>/patches/patch-*` — Applied after `vendor/.../patches/patch-*` inside `work/`.
- `ports/<portpath>/build.sh` — Executed when `build_style = "script"`.
