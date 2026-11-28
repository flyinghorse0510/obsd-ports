#!/usr/bin/env python3
"""Mark out-of-line FOX method overrides in xfe `src/*.cpp` weak (`N_WEAK_DEF`)
so static linking against `libFOX-1.6.a` on Mach-O (`ld_prime`, which has no
`--allow-multiple-definition`) coalesces cleanly without duplicate symbols.
"""
import pathlib
import re
import sys

src = pathlib.Path(sys.argv[1]) / "src"
pat = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_:*&\s]*\s+)?FX[A-Za-z0-9_]+::~?[A-Za-z0-9_]+\s*\(")
for fp in sorted(src.glob("*.cpp")):
    txt = fp.read_text(encoding="latin-1")
    out = []
    changed = False
    for ln in txt.splitlines():
        if (
            "__attribute__((weak))" not in ln
            and pat.match(ln)
            and not ln.lstrip().startswith("static ")
            and not ln.rstrip().endswith(";")
        ):
            ln = "__attribute__((weak)) " + ln
            changed = True
        out.append(ln)
    if changed:
        fp.write_text("\n".join(out) + "\n", encoding="latin-1")
