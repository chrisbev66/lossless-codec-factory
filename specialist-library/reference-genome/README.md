# Lossless Codec Factory Reference Genome — frozen historical whole-file bundle

MIT-licensed evaluation package. This is independent of Lossless Codec Factory Workbench. It contains
the original historical reference-genome Fast (SGR7F001) and Size (SGR6F001)
encoders and block decoders, unchanged from the archived specialist source, plus
a new command-line entry point for exact whole-file restoration.

## Install and run

Validated on Windows 11 via WSL Ubuntu x86-64, Python 3.12, NumPy 2.3.5 and
zstandard 0.25.0. Native Windows, macOS and ARM64 have not been retested here.
Python package wheels are required; this distribution is not a compiled exe or
an offline dependency bundle.

In the extracted directory:

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python reference_codec.py encode reference.2bit reference.sgr --profile fast --workers 1
    python reference_codec.py decode reference.sgr restored.2bit
    python reference_codec.py sha256 reference.2bit
    python reference_codec.py sha256 restored.2bit

To choose the historical Size algorithm instead, use --profile size. The
decoder identifies either format by magic. Destination files must not exist.
The source must be a valid nonempty UCSC 2bit binary; at least one sequence
of 16,384 bases is required by historical dictionary training. It supports
neither FASTA ingestion nor other genome containers. v0 both endiannesses
were actually tested. v1 offset parser exists in source but is unvalidated.

This is historical prototype software; use on trusted local archives only.
The original formats do not embed an end-to-end checksum. The SHA256 printed
during restoration can be compared against the original externally recorded
digest. Use a temporary output path and discard any failed partial restore.
No external reference, pre-trained dictionary, or dataset is required:
dictionary bytes are derived from and included within each source archive.

## How it works

Fast: preserve input bytes, including metadata and gaps; split packed bases
into 2,048-byte (8,192-base) sequence-aligned blocks, Zstd level 3 with an 8 KiB
own-file dictionary; metadata in 256 KiB blocks at level 9. Size: 256 KiB raw
file blocks at Zstd level 16 with a 32 KiB own-file dictionary. Both use
literal or uniform-byte fallback and store format headers and block indexes.
Both archive classes expose random-access byte reads. No typed/canonical
normalisation is performed by the whole-file decoder.

## Reproduce

    python test_roundtrip.py

The test generates two valid v0 2bit files, using distinct independent seeds,
sequence names and lengths, both byte orders, N and lowercase mask arrays,
non-multiple-of-four bases and mixed random/repeated packed base segments.
It exercises both CLI encoders and full-file CLI decoders on both inputs,
compares every byte and the SHA256, and records raw Zstd controls. Test files
are synthetic and are not shipped; the executable generator is included.

Recorded exploratory run (one thread, PC/WSL, no external datasets, one
measurement per profile). All four CLI roundtrips exact. Total archive bytes
include dictionary, metadata, index, and headers but not program/dependencies,
which are reusable and distributed separately. Encode includes dictionary
training. Decode writes output and hashes. CLI wall timings in smoke.json
include process startup. In-memory Zstd controls are not matched I/O timings.

| Fixture | Original bytes | Fast bytes | Size bytes | Zstd3 control | Zstd16 control |
|---|---:|---:|---:|---:|---:|
| Development | 960150 | 361111 | 334787 | 347726 | 330206 |
| Independent holdout | 1091593 | 412108 | 381355 | 397709 | 378590 |

On holdout Fast encoded 23.83 MB/s and restored 311.82 MB/s; Size encoded
15.36 MB/s and restored 420.69 MB/s. These tiny synthetic files are not a
production genome benchmark, nor do they establish a storage win over Zstd:
both indexed historical formats were slightly larger in this test.

## Source provenance

full_fast_stream.py and size_profile.py are the exact original files from
the preserved Reference Genome Fast source snapshot (23 December 2026).
reference_codec.py adds CLI, validation and restoration using the original
Archive.block functions. requirements.txt records exact tested versions.
smoke.json records the measurements; test_roundtrip.py regenerates fixtures.
Original Lossless Codec Factory material is MIT-licensed. Third-party dependencies retain
their own upstream licences.
