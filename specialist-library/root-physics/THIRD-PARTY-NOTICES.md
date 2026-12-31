# Third-party component inventory and notices

This inventory describes the reviewed source release and locally built ZIPs. Original Lossless Codec Factory material is MIT licensed; third-party components retain their respective licences. No third-party wheels, compiler toolchains, complete 7-Zip distribution or system shared libraries are included in the source release. The user installs the requirements and system runtime separately. If these binaries or wheels are bundled in future, re-audit the actual distribution and accompanying notices.

## Core and optional native helpers

| Component | Role and distribution boundary | Upstream licence / notice |
|---|---|---|
| Python 3.12 | Interpreter and standard library; separately installed | [Python PSF-2 licence](https://docs.python.org/3.12/license.html) |
| GCC / G++ and system C/C++ runtimes | Build toolchain; dynamically linked libstdc++, libgcc_s and libc in tested helpers; separately installed | [GCC licensing and runtime library exception](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html); [glibc licence](https://www.gnu.org/software/libc/) |
| liblzma | System library for advanced native helpers and Python XZ; dynamically linked; source version and distro packaging terms may differ | [XZ Utils licensing](https://tukaani.org/xz/) (historical liblzma public domain; newer versions 0BSD; review exact distribution) |
| Zstandard C library | Native structured JSON and low-count helpers; dynamic libzstd; no shared library bundled | [Zstd BSD-3-Clause or GPLv2](https://github.com/facebook/zstd/blob/dev/LICENSE); BSD option for this use |
| LZ4 C library | Native JSON helper; dynamically linked, not the separately licensed LZ4 CLI | [LZ4 library BSD-2-Clause](https://github.com/lz4/lz4/blob/dev/LICENSE) |
| PPMd7/8 (7-Zip tag 26.06) | Selected six C translation units plus seven transitively used headers, compiled into ppmd-high. See PPMD-NOTICE.txt. Full upstream tar not included. | Upstream source files explicitly state public domain, including Igor Pavlov, Dmitry Shkarin and Dmitry Subbotin; [pinned upstream C tree](https://github.com/ip7z/7zip/tree/26.06/C). Other upstream components have different licences. |

## Separately installed Python libraries

The requirements are pinned by component, not a promise of support on every OS/architecture. These descriptions cover the upstream source licences and locally inspected package metadata; wheel contents may carry additional third-party terms.

| Package | Pinned version(s) | Upstream licence |
|---|---|---|
| zstandard | 0.25.0 | [BSD-3-Clause](https://github.com/indygreg/python-zstandard) |
| NumPy | 2.3.5 (core/Reference Genome), 2.5.5 (ROOT) | [BSD-3-Clause and bundled wheel third-party notices](https://numpy.org/doc/stable/license.html) |
| uproot | 5.7.9 | [BSD-3-Clause](https://github.com/scikit-hep/uproot5) |
| awkward | 2.16.0 | [BSD-3-Clause](https://github.com/scikit-hep/awkward) |
| awkward-cpp | 60 | BSD-3-Clause AND MIT, per installed metadata; [Awkward source](https://github.com/scikit-hep/awkward) |
| cramjam | 2.15.1 | [MIT](https://github.com/milesgranger/pyrus-cramjam); compiled Rust dependency notices apply if bundling its wheel |
| fsspec | 2026.9.0 | [BSD-3-Clause](https://github.com/fsspec/filesystem_spec) |
| packaging | 26.4 | [Apache-2.0 OR BSD-2-Clause](https://github.com/pypa/packaging) |
| xxhash | 4.1.0 | [BSD-2-Clause](https://github.com/ifduyue/python-xxhash) |

Reference Genome and ROOT Physics standalone ZIPs include original source, generated fixture tests and requirements, not third-party wheels or datasets. ROOT uses system zlib through Python; exact reconstruction is constrained to the verified compression implementation. See [zlib licence](https://zlib.net/zlib_license.html).

## Other material and release conditions

- The printable guide contains only document font subsets, not standalone font files. [Microsoft font embedding guidance](https://learn.microsoft.com/typography/fonts/font-faq) describes the conditions that apply to embedded Windows fonts. HTML uses system font fallbacks.
- The optional direct calendar benchmark downloads a public ECB historical archive only on explicit `--download-ecb` invocation into a newly created directory; no network operation happens in the Workbench or codec. No downloaded benchmark inputs ship.
- Archived specialist and native engine implementations retain their original development lineage. Original Lossless Codec Factory material is MIT licensed; no change is made to third-party rights.
- Frozen codec ZIPs restrict native payload to the selected profile where applicable; system dependencies remain separately installed. A source-only package is not a certification of that target.
- No inherently whole-project GPL dependency was identified in the reviewed source-only scope. If redistributing additional third-party code or bundled binaries, verify their terms and provide all required notices.
