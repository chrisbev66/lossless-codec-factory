# Build and use
Reference platform: Ubuntu 24.04 x86_64 WSL2, Python 3.12, GCC/G++ 13.3. Base uses standard library incl lzma, C++17. Build from this tree using `python3 build_native.py`. Fresh output paths only. Example commands in README. No encryption, network service or GPU.

On a fresh Ubuntu/WSL 24.04 installation, install the toolchain and create a separate Python environment. For optional native helpers, install the development libraries too:

```sh
sudo apt update
sudo apt install python3 python3-venv build-essential liblzma-dev libzstd-dev liblz4-dev
python3 -m venv .venv
source .venv/bin/activate
python3 build_native.py
```

Skip any optional libraries you do not need. The base build is dependency-free beyond Python and compiler/runtime. With the advanced source and pinned Python dependency installed, add specialists using `python3 -m pip install -r requirements-words.txt` and `python3 build_specialists.py`. To populate the local specialist ZIP library, run `python3 codec_export.py --build-library`. Reference Genome and ROOT Physics each have their own requirements and instructions in their extracted ZIPs.

For the full engine, install optional `zstandard==0.25.0` in your venv (requirements-advanced.txt). Provide the upstream [7zip 26.06 source archive](https://codeload.github.com/ip7z/7zip/tar.gz/refs/tags/26.06) (SHA-256 63bbf0ede83e4286ec8a2905ed732a12acc36dd4771984d870b054240ce761fa). Full build requires available liblzma linker/runtime. Only selected PPMd source units built, not entire 7zip application. The verified archive path is remembered locally in the ignored engine/bin directory for later host-native codec exports. Alternatively set LCF_PPMD_SOURCE to the pinned archive before starting Workbench; the build checks its SHA-256. The path is never packaged.
```sh
python3 build_native.py --advanced --ppmd-source /path/to/7zip-26.06.tar.gz
python3 codec_factory.py --advanced encode input full.tt --report full.json --jobs 1
python3 codec_factory.py --advanced decode full.tt restored
cmp input restored
```
Use advanced decoder for archives using optional IDs. Base and advanced format IDs unchanged. Generated helpers ignored; no binary distribution or SDK ABI yet. Mac (liblzma and C++17 required) and ARM64 compatibility separate; underlying little-endian details and target build tested independently before release. On Windows use WSL. Verify release hashes against SHA256SUMS; no source substitution without roundtrip tests.
