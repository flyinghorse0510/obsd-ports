# `obsd-ports` — Multi-Release, Multi-Backend OpenBSD Ports Builder & SDK

`obsd-ports` cross-compiles and packages authentic OpenBSD release ports (`7.8`, `7.9`, `8.0`, and future releases) alongside first-class self-contained `extra/` ports against [`libobsdcompat`](../libobsdcompat) without modifying upstream OpenBSD vendor metadata.

## Multi-Axis Architecture (`3 Releases x 5 Backend/PAL Cells = 15 Matrix Cells`)

Every build is parameterized cleanly across three orthogonal axes:

1. **OpenBSD Release (`OPENBSD_VERSION`)**: `8.0` (default), `7.9`, `7.8` — declared in [`config/versions/index.tsv`](config/versions/index.tsv), the single source of truth for the release axis (the default is the newest `verified` row; Make, `tools/build_ports.py`, the SDK and every test resolve releases through [`tools/config/obsd_versions.py`](tools/config/obsd_versions.py), never from a hardcoded list), backed by SHA256-verified official OpenBSD `ports.tar.gz` catalogs (`config/versions/<ver>-catalog.tsv`, ~10,400–10,750+ ports per release), immutable port subtrees under `vendor/openbsd/versions/<ver>/ports/`, and self-contained W^X JIT-free extra ports under [`extra/`](extra/) ([`config/extra/index.tsv`](config/extra/index.tsv)).
2. **Compatibility Backend (`COMPAT_BACKEND`)**: `emulate` (default, crunched multi-call relocatable applets) and `translate` (standalone boundary executables).
3. **Platform Abstraction Layer (`COMPAT_PAL`)**: `emscripten` (active WASM64 browser & Node.js guest), `darwin` (active arm64 Mach-O lanes: `emulate` with `COMPAT_SDK=iphonesimulator|iphoneos` for multi-core banked iOS/iPadOS and `translate` with `COMPAT_SDK=macosx` for macOS), plus clean target seams for `wasi` and `linux` declared in [`config/matrix/index.tsv`](config/matrix/index.tsv).

All build outputs isolate cleanly under `build/openbsd/<OPENBSD_VERSION>/<COMPAT_BACKEND>/<COMPAT_LANE_LEAF>/`, with `SECTION=all|ports|extra` selecting both or individual port trees.

## Declaring `libobsdcompat` (Declared, Never Searched)

`obsd-ports` consumes `libobsdcompat` headers (`include-root-<ver>`), guest base libraries (`libobsdc-wasm-<ver>.a` / `libobsdc-<ver>.a`), and `wasm_object_tool.py`. Following `libobsdcompat`'s convention, the `libobsdcompat` checkout is **declared, never searched**:

1. Explicit environment or Make variable: `LIBOBSDCOMPAT_ROOT=/abs/path/to/libobsdcompat`
2. Or a gitignored single-line file at the repository root:
   ```sh
   echo /abs/path/to/libobsdcompat > .libobsdcompat-root
   ```

`make clean` works standalone with zero external dependencies.

## Prerequisites & Build Order

- **Python ≥ 3.11** for `build`/`fetch`/`package`/`check`/`list` (`tools/build_ports.py` uses `tomllib`). Make picks the newest `python3.1x` on `PATH` (falling back to `python3`) and fails early with a clear message on an older interpreter; override with `PYTHON=/path/to/python3.11+` (e.g. `PYTHON=/opt/homebrew/bin/python3.13` on macOS, whose `/usr/bin/python3` is 3.9). `sdk/bin/obsd-*` and recipe hooks reuse the same interpreter via `OBSD_PYTHON`. Metadata-only targets (`audit`, `list-catalog`, `import`, `sync-vendor`, `clean`) still run on Python 3.9.
- **Host tools**: `gmake`, `cmake` (fastfetch), `autoconf`/`automake`/`libtool` (ugrep `autoreconf -fi` on 7.9), `perl`, `bison`, `xxd`, a host `clang`/`cc` (macOS: `brew install make cmake autoconf automake libtool pkgconf`); ports built with meson need `meson` and `ninja` (`pip install meson ninja`). A few ports' own Makefiles are written for BSD make; their recipes call `bmake` (`brew install bmake`). Ports that need GNU bison 3 get Homebrew's (`brew install bison`), which the build puts before the Mac's bison 2.3. OpenBSD's `yacc` is Berkeley yacc: with `byacc` installed (`brew install byacc`) the build's `yacc` is that one. Many ports make their manual pages or generated sources with tools the Mac lacks or has too old: `brew install asciidoc asciidoctor docutils help2man sphinx-doc xmlto gperf intltool texinfo lowdown re2c swig pandoc scdoc autoconf-archive` (the build points `a2x` and `xmlto` at Homebrew's DocBook catalog).
- **libobsdcompat outputs, built first.** obsd-ports never builds libobsdcompat; for `emulate/emscripten` it consumes, per release `<v>`:
  - `$LIBOBSDCOMPAT_ROOT/deps/emsdk` (bootstrapped by libobsdcompat's `bootstrap_emsdk.sh` / `make wasm-emsdk`),
  - `$LIBOBSDCOMPAT_ROOT/build/wasm-<v>/include-root-<v>/` and `libobsdc-wasm-<v>.a` (`make -C $LIBOBSDCOMPAT_ROOT COMPAT_BACKEND=emulate COMPAT_PAL=emscripten OPENBSD_VERSION=<v> wasm-guest`),
  - `$LIBOBSDCOMPAT_ROOT/build/wasm-<v>/libobsd-wasm-host-<v>.a` for `make check` / `merge_wasm_guest.py` (`wasm-host`).

  `make build`/`package` stop with the exact missing paths and the command to produce them. On both WASM64 and Darwin (`emulate/darwin` & `translate/darwin`), X11/GUI ports (`x11/*`, `devel/fox`, `textproc/mupdf`, `www/dillo`, `www/links`, `games/ace`) also consume the out-of-tree Xenocara X11R6 + static Mesa 25.0.7 `softpipe` SDK (`OBSD_X11_BUILD_DIR`, defaulting to `/var/tmp/sonvori-xenocara/build-<rel>` on WASM64 and `/var/tmp/sonvori-xenocara/build-darwin/<rel>/<backend>-darwin-<sdk>` on Darwin). Port stamps fold in a content digest of `sdk/`, `include-root-<v>`, the active Xenocara SDK, and the compiler toolchain, so a `libobsdcompat` or Xenocara header change rebuilds dependent ports instead of leaving stale objects.

## Built & Verified Ports Catalog (99 Ports on OpenBSD 8.0, 86 on 7.9, 85 on 7.8 — 100% Parity Across WASM64 & Darwin)

All ports compile with `sdk/bin/obsd-cc`, `sdk/bin/obsd-c++`, and `sdk/bin/obsd-cargo` across WASM64 (`emulate/emscripten`) and Darwin arm64 Mach-O (`translate/darwin` `macosx` & `emulate/darwin` `iphonesimulator`/`iphoneos`), including native C++17/23 `libc++.a` + `libc++abi.a`, WASM `-msimd128` & ARM64 NEON quantized tensor kernels, hermetic `-Z build-std=std,panic_abort` Rust cross-compilation (`wasm64-unknown-openbsd` + `aarch64-apple-{darwin,ios-sim,ios}`), `B_lib` shared static archive deduplication (`libobsdports-shared-*`), and per-exec constructor/`thread_local!` banking (`ObsdGuestBankPass` on `emulate/darwin`) into **132 localized applet closures** on OpenBSD `8.0` (**130** on `7.9`, **129** on `7.8`; **189/183/179** static paths plus dynamic `coreutils` `g*` & `mupdf`/`mutool` multi-call aliases), pure-Python site-packages, static `.a` developer libraries, headers, `pkg-config` `.pc` metadata, fonts, completions, configs, and manual pages:

| Category & Port | OpenBSD 7.8 | OpenBSD 7.9 | OpenBSD 8.0 | Exported Applets, Wrappers & Static Libraries |
| :--- | :--- | :--- | :--- | :--- |
| **AI Inference, Speech, Diffusion & Coding Agents** | | | | |
| `devel/libggml` | `0.9.4` | `0.9.11` | `0.25.3p0` | `libggml.a`, `libggml-cpu.a`, `libggml-base.a`, `ggml.pc` (WASM64 `-msimd128` & ARM64 NEON quantized matmul kernels) |
| `misc/llama.cpp` | `0.0.6641` | `0.0.8631` | `0.5.0` | `llama`, `llama-cli`, `llama-server`, `llama-simple-chat`, `llama-embedding`, `llama-quantize`, `llama-gguf`, `llama-bench` (+ `llama-completion`, `llama-perplexity`, `llama-fit-params`, `llama-batched-bench`, 70-asset Agentic/MCP WebUI & C++ MCP Client on `8.0`), `libllama.a`, auto VFS `mmap` fallback |
| `audio/whisper.cpp` | `1.7.6` | `1.8.4` | `1.9.4` | `whisper`, `whisper-cli`, `whisper-server`, `whisper-bench`, `whisper-quantize`, `whisper.cpp-download-ggml-model`, `libwhisper.a` |
| `graphics/stable-diffusion.cpp` | — | `0.0.537545fac4` | `0.0.899` | `sd`, `sd-cli`, `sd-server`, `libstable-diffusion.a` (`-msimd128` / ARM64 NEON) |
| `devel/swival` | — | — | `1.0.37` | `swival` autonomous coding agent (`--repl` `prompt_toolkit` + `rich` TUI, OpenAI/Anthropic/Gemini/`llama-server` SSE tool loops, `tiktoken`, `litellm`, `--serve` A2A server) |
| `extra/devel/goose` | `1.60.2` | `1.60.2` | `1.60.2` | `goose` (`block/goose` 100% JIT-free Rust AI agent: `developer` tools, `boa_engine` JS `code-mode`, MCP, SQLite `sessions.db`) |
| `extra/devel/forgecode` | `2.14.0` | `2.14.0` | `2.14.0` | `forge`, `forgecode` (`antinomyhq/forge` 100% JIT-free Rust coding agent: `read`/`fs_search`/`write`/`patch`/`shell`, zsh plugin/theme, SQLite `.forge.db`) |
| `extra/misc/aichat` | `0.30.0` | `0.30.0` | `0.30.0` | `aichat` (`sigoden/aichat` 100% JIT-free Rust LLM CLI: SSE chat, `-e` shell assistant, `--session`, `hnsw_rs` `--rag`, `--agent`, PTY `--repl`, `--serve` Playground/Arena WebUI) |
| **X11 Desktop, GUI Toolkits, Document Viewers, Fonts & Games** | | | | |
| `x11/dmenu` | `5.3` | `5.4` | `5.4` | `dmenu`, `stest`, `dmenu_path`, `dmenu_run` suckless X11 dynamic launcher |
| `x11/st` | `0.9.2` | `0.9.3` | `0.9.3` | `st` suckless Xft/fontconfig X11 terminal emulator |
| `x11/xclip` | `0.13` | `0.13` | `0.13` | `xclip`, `xclip-copyfile`, `xclip-cutfile`, `xclip-pastefile` X11 clipboard CLI |
| `x11/fluxbox` | `1.3.7` | `1.3.7` | `1.3.7` | `fluxbox`, `fbsetroot`, `fbsetbg`, `fbrun`, `fluxbox-remote`, `fluxbox-update_configs`, `startfluxbox` C++ X11 window manager + styles |
| `x11/jwm` | `2.4.6` | `2.4.6` | `2.4.6` | `jwm` lightweight X11 window manager + `/etc/system.jwmrc` |
| `x11/fltk` | `1.3.9` | `1.3.9` | `1.3.11` | `fluid`, `fltk-config`, `libfltk*.a` (Xft + Mesa Softpipe GLX `libfltk_gl.a`) |
| `devel/fox` | `1.6.59` | `1.6.59` | `1.6.59` | `adie`, `PathFinder`, `calculator`, `shutterbug`, `reswrap`, `libFOX-1.6.a`, `libCHART-1.6.a` |
| `x11/xfe` | `1.46.2` | `1.46.2` | `2.1.11` | `xfe`, `xfi`, `xfp`, `xfv`, `xfw` (+ `xfd` on `8.0`) FOX X11 file manager, editor & image/package viewers |
| `www/dillo` | `3.2.0` | `3.2.0` | `3.3.0` | `dillo`, `dillo-install-hyphenation`, `dpid`, `dpidc` + FLTK graphical HTML/CSS/TLS browser & DPI plugins |
| `textproc/mupdf` | `1.26.10` | `1.27.2` | `1.28.5` | Unified multi-call `mupdf` (`mupdf-x11` viewer) + `mutool` + `muraster` PDF/EPUB/XPS suite |
| `games/ace` | `1.4` | `1.4` | `1.4` | `canfield`, `freecell`, `golf`, `mastermind`, `merlin`, `minesweeper`, `pegged`, `solitaire`, `taipei`, `taipedit`, `thornq` (`ace-*` X11 card/puzzle suite) |
| `fonts/terminus-font` | `4.49.1` | `4.49.1` | `4.49.1` | Terminus crisp X11 bitmap fonts (`.pcf.gz`) |
| `fonts/unifont` | `16.0.04` | `17.0.03` | `17.0.05` | GNU Unifont OpenType fonts for the whole Basic Multilingual Plane and beyond (`unifont.otf`, `unifont_upper.otf`, `unifont_jp.otf`, `unifont_csur.otf`) |
| `fonts/zh-wqy-zenhei-ttf` | `0.9.45` | `0.9.45` | `0.9.45` | WenQuanYi Zen Hei CJK TrueType/TTC font (`wqy-zenhei.ttc`) |
| **Python 3 & Pure-Python Ecosystem** | | | | |
| `lang/python/3` | `3.12.11` | `3.13.13` | `3.14.7` | `python3.{12,13,14}`, `python3`, `python`, `pydoc3` (static WASM64 & Darwin CPython: LibreSSL `ssl`/`hashlib`, `sqlite3`, `asyncio`, `subprocess`, `pty`/`termios`, `readline`, `curses`, `zlib`/`bz2`/`lzma`, `pyexpat`) |
| `devel/py-wcwidth` | `0.2.14` | `0.6.0` | `0.8.3` | `wcwidth` Unicode terminal display widths |
| `devel/py-prompt_toolkit` | `3.0.51` | `3.0.52` | `3.0.52` | `prompt_toolkit` interactive terminal prompts & REPLs |
| `textproc/py-mdurl` | `0.1.2` | `0.1.2` | `0.1.2` | `mdurl` URL utilities for Markdown parsers |
| `textproc/py-markdown-it` | `3.0.0` | `4.0.0` | `4.2.0` | `markdown_it` CommonMark Markdown parser |
| `textproc/py-pygments` | `2.19.2` | `2.20.0` | `2.21.0` | `pygmentize`, `pygments` syntax highlighting library |
| `devel/py-rich` | `13.9.4` | `13.9.4` | `15.0.0` | `rich` ANSI terminal formatting, tables & Markdown rendering |
| `security/py-fast-cipher` | — | — | `0.2.2` | `fast_cipher` pure-Python cipher & secret utilities |
| `devel/py-certifi` | — | — | `2026.7.22` | `certifi` bound to OpenBSD `/etc/ssl/cert.pem` |
| `net/py-idna` | — | — | `3.19` | `idna` RFC 5891 internationalized domain names |
| `devel/py-sniffio` | — | — | `1.3.1` | `sniffio` async event-loop detector |
| `devel/py-typing-extensions` | — | — | `4.15.0` | `typing_extensions` backported runtime type hints |
| `net/py-anyio` | — | — | `4.10.0` | `anyio` structured concurrency over `asyncio` |
| `www/py-h11` | — | — | `0.16.0` | `h11` pure-Python HTTP/1.1 state machine |
| `www/py-httpcore` | — | — | `1.0.9` | `httpcore` sync/async HTTP & `AF_UNIX` transport |
| `www/py-httpx` | — | — | `0.28.1` | `httpx` sync/async HTTP/1.1 client |
| `devel/py-click` | — | — | `8.2.0` | `click` composable CLI toolkit |
| `www/py-starlette` | — | — | `1.3.1` | `starlette` ASGI web & A2A application framework |
| `www/py-uvicorn` | — | — | `0.53.0` | `uvicorn` ASGI HTTP & UNIX-domain server |
| **VCS, Build & Dev** | | | | |
| `devel/git` | `2.51.0` | `2.53.0` | `2.55.0` | `git`, `git-remote-http`/`https`/`ftp`/`ftps`, `git-{receive,upload}-pack`, `git-shell`, `libgit.a`, `/usr/local/etc/gitconfig` |
| `devel/gmake` | `4.4.1` | `4.4.1` | `4.4.1` | `gmake` (POSIX pipe jobserver `-jN`) |
| `devel/tig` | `2.6.0` | `2.6.0` | `2.6.1` | `tig` curses Git TUI, `/usr/local/etc/tigrc` |
| `devel/universal-ctags` | `6.1.0` | `6.1.0` | `6.2.1` | `uctags`, `ureadtags` |
| `devel/pcre2` | `10.44` | `10.44` | `10.48` | `pcre2grep`, `pcre2test`, `libpcre2-{8,16,32,posix}.a` |
| `devel/pcre` | `8.45` | `8.45` | `8.45` | `pcregrep`, `pcretest`, `libpcre.a`, `libpcre16.a`, `libpcreposix.a` |
| **Languages & Databases** | | | | |
| `lang/lua/5.4` | `5.4.7` | `5.4.8` | `5.4.8` | `lua54`, `lua`, `luac54`, `liblua5.4.a` |
| `lang/quickjs` | `2024.01.13` | `2024.01.13` | `2024.01.13` | `qjs`, `qjsc`, `libquickjs.a` |
| `lang/jimtcl` | `0.80` | `0.81` | `0.81` | `jimsh`, `libjim.a` (with static SQLite3 + zlib extensions) |
| `lang/gawk` | `5.1.0` | `5.4.0` | `5.4.1` | `gawk` |
| `databases/sqlite3` | `3.50.4` | `3.51.3` | `3.53.2` | `sqlite3`, `libsqlite3.a` (FTS5 + JSON) |
| **Shells, Editors & System Monitors** | | | | |
| `shells/bash` | `5.3.3` | `5.3.9` | `5.3.20` | `bash`, `bashbug` (GNU Bourne Again Shell with Readline + iconv) |
| `editors/vim` | `9.1.1706` | `9.2.0357` | `9.2.1125` | `vim`, `vimdiff`, `rvim`, `rview`, `vimtutor`, `xxd`, full OpenBSD `share/vim` runtime |
| `editors/nano` | `8.6` | `8.7.1` | `9.2` | `nano`, `rnano`, syntax highlighting rules |
| `sysutils/htop` | `3.4.1` | `3.4.1` | `3.5.3` | `htop` widechar Unicode curses interactive process viewer |
| `sysutils/btop` | `1.4.5` | `1.4.6p0` | `1.4.7` | `btop` C++23 UTF-8/Braille resource monitor + 41 color themes |
| `sysutils/fastfetch` | `2.53.0` | `2.60.0` | `2.69.0` | `fastfetch` C system information tool + presets & completions |
| `sysutils/neofetch` | `7.1.0p0` | `7.1.0p0` | `7.1.0p0` | `neofetch` Bash system information tool |
| `sysutils/ncdu` | `1.22` | `1.22` | `1.22` | `ncdu` curses disk usage analyzer |
| **Search, Text, XML & Markdown** | | | | |
| `sysutils/ugrep` | `7.4.2` | `7.6.0` | `7.8.3` | `ugrep`, `ug`, `ugrep-indexer`, `ug+`/`ugrep+` (WASM64 & Darwin C++ + PCRE2 + `-z` archive search) |
| `textproc/the_silver_searcher` | `2.2.0` | `2.2.0` | `2.2.0` | `ag` |
| `sysutils/ggrep` | `3.11` | `3.11` | `3.11` | `ggrep`, `gegrep`, `gfgrep` (PCRE2) |
| `textproc/gsed` | `4.9` | `4.9` | `4.9` | `gsed` |
| `textproc/jq` | `1.8.1` | `1.8.1` | `1.8.2` | `jq`, `libjq.a` |
| `textproc/oniguruma` | `6.9.10` | `6.9.10` | `6.9.10` | `libonig.a` |
| `textproc/lowdown` | `2.0.2` | `3.0.1` | `3.1.1` | `lowdown`, `lowdown-diff`, `liblowdown.a` |
| `textproc/libxml` | `2.14.6` | `2.15.3` | `2.15.4` | `xmllint`, `xmlcatalog`, `libxml2.a` |
| `converters/libiconv` | `1.17` | `1.19` | `1.19` | `iconv`, `libiconv.a`, `libcharset.a` |
| `converters/dos2unix` | `7.5.2` | `7.5.5` | `7.5.7` | `dos2unix`, `mac2unix`, `unix2dos`, `unix2mac` |
| **Networking, Web & Sync** | | | | |
| `net/curl` | `8.16.0` | `8.19.0` | `8.22.0` | `curl`, `wcurl`, `libcurl.a` (LibreSSL + `/etc/ssl/cert.pem` + zlib + zstd) |
| `net/wget` | `1.25.0` | `1.25.0` | `1.25.0` | `wget`, `/usr/local/etc/wgetrc` (`ca_certificate = /etc/ssl/cert.pem`) |
| `www/links` | `1.03` (`links+` `2.30`) | `1.03` (`links+` `2.30`) | `1.03` (`links+` `2.30`) | `links` text & X11 graphical (`-g`) web browser (TLS SNI + `/etc/ssl/cert.pem`) |
| `net/rsync` | `3.4.1` | `3.4.1` | `3.5.1` | `rsync`, `rsync-ssl` (zstd + lz4 + xxh3 + iconv) |
| `net/socat` | `1.7.4.1` | `1.7.4.1` | `1.7.4.1` | `socat`, `procan`, `filan` |
| `net/iperf3` | `3.18` | `3.20` | `3.20` | `iperf3`, `libiperf.a` |
| **Archivers & Checksums** | | | | |
| `archivers/brotli` | `1.0.9` | `1.2.0` | `1.2.0` | `brotli`, `libbrotlicommon.a`, `libbrotlidec.a`, `libbrotlienc.a` |
| `archivers/bzip2` | `1.0.8` | `1.0.8` | `1.0.8` | `bzip2`, `bunzip2`, `bzcat`, `bzip2recover`, `bzgrep`, `libbz2.a` |
| `archivers/xz` | `5.8.1` | `5.8.3` | `5.8.4` | `xz`, `unxz`, `xzcat`, `lzma`, `unlzma`, `lzcat`, `xzgrep`, `liblzma.a` |
| `archivers/zstd` | `1.5.7` | `1.5.7` | `1.5.7` | `zstd`, `unzstd`, `zstdcat`, `zstdgrep`, `zstdmt`, `libzstd.a` |
| `archivers/lz4` | `1.10.0` | `1.10.0` | `1.10.0` | `lz4`, `lz4c`, `lz4cat`, `unlz4`, `liblz4.a` |
| `archivers/pigz` | `2.8` | `2.8` | `2.8` | `pigz`, `unpigz` (multi-threaded zlib) |
| `archivers/zip` | `3.0` | `3.0` | `3.0` | `zip`, `zipcloak`, `zipnote`, `zipsplit` |
| `archivers/unzip` | `6.0` | `6.0` | `6.0` | `unzip`, `zipinfo`, `funzip`, `unzipsfx`, `zipgrep` |
| `archivers/gtar` | `1.35` | `1.35` | `1.35` | `gtar` |
| `archivers/libarchive` | `3.8.1` | `3.8.7` | `3.8.9` | `bsdtar`, `bsdcpio`, `bsdcat`, `bsdunzip`, `libarchive.a` |
| `archivers/p7zip` (`7zip` on `8.0`) | `17.06` | `17.06` | `26.03` | `7z`, `7za`, `7zr` (WASM64 & Darwin C++ multi-format archiver) |
| `sysutils/xxhash` | `0.8.3` | `0.8.3` | `0.8.3` | `xxhsum`, `xxh32sum`, `xxh64sum`, `xxh128sum`, `xxh3sum`, `libxxhash.a` |
| **GNU Core/Find, Sysutils & Graphics** | | | | |
| `sysutils/coreutils` | `9.7` | `9.10` | `9.11` | Single-binary `gcoreutils` + `gls`, `gstat`, `gdate`, `gsha256sum`, `gb2sum`, `gsort`, `gshuf`, `grealpath`, `gnproc`, `ggid`, `ggod`, `ggpr`, ... (`g*` aliases) |
| `misc/findutils` | `4.10.0` | `4.10.0` | `4.10.0` | `gfind`, `gxargs`, `glocate`, `gupdatedb`, `gfrcode` |
| `sysutils/tree` | `0.62` | `0.62` | `0.62` | `tree` |
| `sysutils/pv` | `1.9.34` | `1.10.5` | `1.12.0` | `pv` |
| `sysutils/entr` | `5.7` | `5.7` | `5.8` | `entr` (`kqueue` + VFS `stat` fallback) |
| `graphics/png` | `1.6.50` | `1.6.58` | `1.6.59` | `libpng.a`, `libpng16.a` |
| `graphics/giflib` | `5.2.2` | `5.2.2` | `6.1.3` | `gif2rgb`, `gifbuild`, `gifclrmp`, `giffix`, `giftext`, `giftool`, `libgif.a` |
| `graphics/jpeg` | `3.1.2` | `3.1.4.1` | `3.2.0` | `cjpeg`, `djpeg`, `jpegtran`, `rdjpgcom`, `wrjpgcom`, `tjbench`, `libjpeg.a`, `libturbojpeg.a` |
| `graphics/libwebp` | `1.6.0` | `1.6.0` | `1.6.0` | `cwebp`, `dwebp`, `gif2webp`, `img2webp`, `webpinfo`, `webpmux`, `libwebp*.a`, `libsharpyuv.a` |
| `graphics/tiff` | `4.7.1` | `4.7.1` | `4.7.2` | `tiffcp`, `tiffdump`, `tiffinfo`, `tiffmedian`, `tiffset`, `tiffsplit`, `ppm2tiff`, `libtiff.a` |
| `graphics/libqrencode` | `4.1.1` | `4.1.1` | `4.1.1` | `qrencode`, `libqrencode.a` |

## Quickstart & Top-Level Make Targets

```sh
# Search the full ~10,750-port OpenBSD release catalog
make list-catalog OPENBSD_VERSION=8.0 FILTER=jq

# Import an unmodified OpenBSD port subtree for all active releases (7.8 + 7.9 + 8.0).
# The official ports.tar.gz archives come from the repository's Git LFS copies
# (`git lfs pull` once after cloning); UPSTREAM=1 downloads them from OpenBSD instead.
make import PORT=textproc/jq

# List declared port recipes under ports/ + extra/ (or extra/ only) and their lane build status
make list OPENBSD_VERSION=8.0
make list OPENBSD_VERSION=7.9
make list OPENBSD_VERSION=7.8
make list-extra OPENBSD_VERSION=8.0

# Fetch & verify distfile SHA256 digests against vendor/.../distinfo and extra/.../distinfo
make fetch OPENBSD_VERSION=8.0

# Cross-compile & package ports for WASM64 (`emulate/emscripten`)
make build OPENBSD_VERSION=8.0
make package OPENBSD_VERSION=8.0
make package OPENBSD_VERSION=7.9
make package OPENBSD_VERSION=7.8

# Cross-compile & package ports for macOS (`translate/darwin`) & iOS/iPadOS (`emulate/darwin`)
make package COMPAT_PAL=darwin COMPAT_BACKEND=translate COMPAT_SDK=macosx OPENBSD_VERSION=8.0
make package COMPAT_PAL=darwin COMPAT_BACKEND=emulate COMPAT_SDK=iphonesimulator OPENBSD_VERSION=8.0
make package COMPAT_PAL=darwin COMPAT_BACKEND=emulate COMPAT_SDK=iphoneos OPENBSD_VERSION=8.0

# Run SDK + full 85/86/99-port WASM64 & Darwin verification suites (Wave-1..Wave-5 Extra AI Agents)
make check OPENBSD_VERSION=8.0
make check OPENBSD_VERSION=7.9
make check OPENBSD_VERSION=7.8
make check COMPAT_BACKEND=translate COMPAT_PAL=darwin COMPAT_SDK=macosx OPENBSD_VERSION=8.0
make check COMPAT_BACKEND=emulate COMPAT_PAL=darwin COMPAT_SDK=iphonesimulator OPENBSD_VERSION=8.0
make check SECTION=extra OPENBSD_VERSION=8.0

# Run vendor immutability, extra ports anatomy, Make hierarchy, layout, and 15-cell matrix seam audits
make audit

# Remove build/ (standalone)
make clean
```

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — Repository hierarchy, Make layers, vendor immutability, and output layout.
- [`docs/port-recipes.md`](docs/port-recipes.md) — `ports/<category>/<name>/port.toml` recipe contract & examples.
- [`docs/sdk-and-targets.md`](docs/sdk-and-targets.md) — `sdk/bin/obsd-*` cross-compiler flags (`obsd-cc`, `obsd-c++`), `config.site`, CMake toolchain, and `targets/` packaging adapters.
