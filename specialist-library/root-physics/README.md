# Lossless Codec Factory Physics ROOT — frozen exact whole-file codec

MIT-licensed source package independent of Workbench. Includes historical STRX1
outer archive and STPH1 basket archive, original Fast and Size profiles, and
a standalone CLI encoder and decoder.

## Supported scope

Original prototype supports trusted ROOT files smaller than 4 GiB containing
data-bearing TTrees and using ROOT ZLIB level 1. The encoder reproduces
compressed TBasket payloads exactly using uproot and zlib, retaining the
untouched binary container skeleton. If a payload cannot be reproduced
exactly, it refuses to write an archive. The new CLI tests the original
inverse against the actual entire source before emitting the archive.
Other ROOT compression algorithms and RNTuple-only files are not supported.
No general ROOT format compatibility, performance superiority, or production
validation is claimed.

Use Python normally, without -O (the historical code uses assertions).
Original prototype format is not a hardened untrusted-input parser.

## Install and run

Tested Windows via WSL Ubuntu x86-64, Python 3.12.3, numpy 2.5.5,
uproot 5.7.9, zstandard 0.25.0 and system zlib 1.3 (other zlib
versions can produce different compressed bytes and are not validated).
Native Windows/macOS/ARM are not retested. The package is Python source,
not an executable or offline bundle of third-party wheels.

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python root_codec.py encode input.root input.strx --profile fast
    python root_codec.py decode input.strx restored.root

Choose --profile size for the original size-focused implementation.
Destination file must not exist. The decoder prints restored length and
whole-file SHA256; record and compare the original SHA256 printed by the
encoder. Archive includes per-basket CRC but not whole-file SHA256.

## Reproduce the validation

    python test_roundtrip.py

Generates two independent genuine ROOT TTrees with ZLIB1 and synthetic
u32/f32/i32/f64 branches, distinct seeds, lengths and basket boundaries,
and non-basket metadata. Both profiles encode and restore both files
byte-for-byte; a third ZSTD-compressed ROOT file is explicitly rejected.
ROOT writer metadata (including timestamps and UUIDs) can vary between
runs, so compare against each run's own input SHA256.

Single-thread exploratory source test. All sizes are complete archive
bytes, including directory, skeleton, metadata, indexes and compressed
payloads; the reusable software/dependencies are separate. Encode rates
include full source reading and exact inverse check, but not CLI startup
or final archive write; decode writes and hashes full file. CLI wall
timings in smoke.json include startup and all I/O. No physical ROOT
physics observations or real datasets are shipped.

| Fixture | Original bytes | Fast bytes | Size bytes |
|---|---:|---:|---:|
| Development | 226189 | 87658 | 82231 |
| Independent holdout | 280012 | 110156 | 103994 |

Holdout Fast 14.85/46.89 MB/s encode/decode, Size 4.17/42.34 MB/s.
No competitor measurements in this small smoke test.

## Source and operation

bench_physics.py and exact_root.py are unchanged original source from
the preserved ROOT Physics source snapshot (25 December 2026). The inner basket
codec chooses raw, byte shuffle, delta or XOR per lane, compresses via
Zstd, and preserves metadata and basket indexes. The exact outer wrapper
stores source directory, original skeleton and compressed basket archive.
Recovery uses original archive readers and recreates the original compressed
payloads using the original ZLIB1 settings, not a new canonical ROOT file.

Original Lossless Codec Factory material is MIT-licensed. Third-party dependencies retain their upstream licences.
