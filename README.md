# Lossless Codec Factory

**Discover, compare, validate and export lossless compression codecs.**
*Make data smaller. Keep every byte.*

Lossless Codec Factory is a lossless compression engine that discovers reversible representations, evaluates exact candidates and selects a representation of each block. Retains the information needed for exact reconstruction with a whole-file SHA-256. **Source release candidate 0.1.0-rc2. MIT-licensed original Lossless Codec Factory code. Trusted local experimentation only.**

## Quick start (Linux / Windows WSL)
```sh
python3 build_native.py
python3 codec_factory.py encode input.dat input.tt --report report.json
python3 codec_factory.py decode input.tt restored.dat
cmp input.dat restored.dat
python3 -m unittest discover -s tests -v
```

The base engine requires Python 3.12 and C++17; no network downloads. Full optional PPMd, P8-64 and calendar candidate build described in [INSTALL.md](INSTALL.md). Mac ARM64 and native Windows certification pending; WSL is not native Windows. Current CLI is TSD1 file-at-a-time, not indexed STF1/STF7/STX1 or historical tuned Super profiles. Their release qualification is separate. Benchmark all-in bytes, encode and decode, exact restore, matched hardware, independent held-out input. No claim of a new world record or official lzbench entry.

[Install](INSTALL.md) · [Approach](ARCHITECTURE.md) · [Format](FORMAT.md) · [Benchmark](BENCHMARKS.md) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT licence](LICENSE)


## User guide

[Download the illustrated five-page PDF guide](Lossless-Codec-Factory-User-Guide.pdf) | [Read the guide in HTML](USER-GUIDE.html)

## Advanced Workbench
Run python3 workbench.py and open http://127.0.0.1:8876/ after building the engine. Select any registered methods, block sizes, iterative refinement, sample/full-file strategy, objectives, minimum space savings and CPU/RAM/time budgets. Exactness is mandatory; the frozen winner can be validated on an independent holdout. [Workbench guide](WORKBENCH.md). There are 67 registered choices when the optional advanced and four specialist families are built; historical specialist formats and tuned Super profiles remain separate. See the Workbench guide for exact scope.

## Frozen codec export and specialist downloads
Use the Workbench's Produce codec ZIP action after an exact qualifying run, or choose a fixed prebuilt package in Specialist library. Each export records target CPU/platform, worker count, source/build closure and verification; only the current host's native payload is certified locally. [Method reference](METHODS.md) explains all 67 methods. Source-only packages and the original Reference Genome/ROOT formats have separate dependency and validation scope. See [Workbench guide](WORKBENCH.md).

## Third-party components

See [dependency inventory and review notices](THIRD-PARTY-NOTICES.md) and [PPMd source attribution](PPMD-NOTICE.txt). Original Lossless Codec Factory material is available under the MIT licence. Third-party components retain their own licences and notices.
