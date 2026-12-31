# Lossless Codec Factory method reference

This catalogue describes the 67 registered method IDs in the Workbench RC2 registry. Optional methods require their matching helpers/dependencies. Descriptions describe implementations, not benchmark guarantees. All methods target byte-exact restoration; the Workbench can select literal blocks if a candidate does not shrink data. Standard backends are identified separately from reversible preprocessing. Test on representative holdout data.

## 0 - Literal

**Family:** Literal

Stores original block bytes without a compression transform.

- **Suitable data:** Already compressed or incompressible bytes; fallback for other methods.
- **Trade-offs:** No payload savings; TSD1 framing still costs bytes.
- **Decoder:** TSD1 reader only.

## 1 - Core Mix P8

**Family:** Native compression

Native adaptive byte compressor; evaluates context models and an automatic small-block fallback, choosing the smallest representation.

- **Suitable data:** General mixed binary and text.
- **Trade-offs:** Model search and independent blocks cost CPU and memory; can lose to a more specialized transform.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8).

## 2 - Exact repeat+arithmetic/P8

**Family:** Sequence discovery

Finds profitable exact repeated byte patterns (up to 16 bytes) and constant-step modular integer sequences (1, 2, 4 or 8-byte words); stores sequence records and residual bytes separately, compressed with P8.

- **Suitable data:** Counter arrays, repeated records, regularly spaced numerical values.
- **Trade-offs:** Scanning and record overhead may outweigh savings; no approximate matches.
- **Decoder:** TSD1 reader, P8 native decoder and seq inverse.

## 3 - Exact repeat+arithmetic+quadratic/P8

**Family:** Sequence discovery

Adds exact constant-second-difference integer sequences to repeated patterns and constant-step runs, using the same P8-compressed record and residual streams.

- **Suitable data:** Regular numeric trends, counters, repeated binary patterns.
- **Trade-offs:** Extra candidate scanning; noisy data rarely matches a complete exact run.
- **Decoder:** TSD1 reader, P8 native decoder and seq inverse.

## 4 - One correction split/P8

**Family:** Sequence discovery

Searches repeating and constant-step integer runs, allowing one exact outlier in a qualifying arithmetic run. Splits records, outlier positions, outlier values and residual bytes into four P8 streams.

- **Suitable data:** Counters or regular binary sequences with occasional isolated exceptions.
- **Trade-offs:** Multiple streams incur framing costs and extra scan time; more than one outlier is not represented in the same corrected run.
- **Decoder:** TSD1 reader, P8 decoder, correction-lane merge and seq inverse.

## 5 - Delta/P8

**Family:** Byte transform

Replaces each byte with its difference from the previous byte modulo 256, starting from zero; compresses with P8.

- **Suitable data:** Smooth byte sequences or recurring changes.
- **Trade-offs:** Can destroy existing repetition or create noisy differences; exact inverse only, not numerical approximation.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Inverse byte accumulation.

## 6 - Shuffle2/P8

**Family:** Byte transform

Groups byte positions within consecutive 2-byte words into 2 separate planes; preserves a partial trailing word and compresses with P8.

- **Suitable data:** Aligned 2-byte integer/float bit patterns and fixed-width records with similar byte positions.
- **Trade-offs:** Wrong alignment or mixed-width data may reduce locality; extra copy and inverse.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Inverse 2-byte shuffle.

## 7 - Shuffle4/P8

**Family:** Byte transform

Groups byte positions within consecutive 4-byte words into 4 separate planes; preserves a partial trailing word and compresses with P8.

- **Suitable data:** Aligned 4-byte integer/float bit patterns and fixed-width records with similar byte positions.
- **Trade-offs:** Wrong alignment or mixed-width data may reduce locality; extra copy and inverse.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Inverse 4-byte shuffle.

## 8 - Shuffle8/P8

**Family:** Byte transform

Groups byte positions within consecutive 8-byte words into 8 separate planes; preserves a partial trailing word and compresses with P8.

- **Suitable data:** Aligned 8-byte integer/float bit patterns and fixed-width records with similar byte positions.
- **Trade-offs:** Wrong alignment or mixed-width data may reduce locality; extra copy and inverse.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Inverse 8-byte shuffle.

## 9 - Standard LZMA2/XZ-9

**Family:** Standard backend

Compresses the original bytes directly as an XZ stream using Python lzma preset 9; no Lossless Codec Factory preprocessing.

- **Suitable data:** Text, binaries and general files with repeated substrings.
- **Trade-offs:** High compression effort and dictionary memory; standard backend not a new compression algorithm.
- **Decoder:** TSD1 reader with Python lzma (liblzma).

## 10 - Shuffle4+delta/P8

**Family:** Byte transform

Groups complete 4-byte words by byte position, leaves trailing bytes in place, then applies modular byte differences across the entire shuffled stream and compresses with P8.

- **Suitable data:** Aligned 32-bit records with correlated byte lanes.
- **Trade-offs:** Delta applies to bytes rather than 32-bit values; wrong width or noisy lanes can worsen results.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Inverse byte accumulation, then inverse 4-byte shuffle.

## 11 - Exact number catalogue/P8

**Family:** Catalogue

Replaces exact 5–64-byte matches of predefined integer byte patterns (powers and neighbours, Fibonacci, factorials and selected special numbers, both endian orders) with gap/index records; separately P8-compresses records and unmatched bytes.

- **Suitable data:** Binary data containing exact known mathematical constants.
- **Trade-offs:** Not a fitted dictionary or formula finder for arbitrary integers; matching and index overhead may yield no benefit.
- **Decoder:** TSD1 reader with native coredecode_parallel (P8). Immutable matching catalogue and record reconstruction.

## 16 - Diagonal-global-8-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 8 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 17 - Diagonal-global-8-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 8 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 18 - Diagonal-global-16-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 16 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 19 - Diagonal-global-16-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 16 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 20 - Diagonal-global-32-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 32 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 21 - Diagonal-global-32-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 32 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 22 - Diagonal-global-64-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 64 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 23 - Diagonal-global-64-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 64 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 24 - Diagonal-global-128-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 128 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 25 - Diagonal-global-128-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 128 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 26 - Diagonal-global-256-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 256 across the block, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 27 - Diagonal-global-256-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as rows of width 256 across the block, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final row unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 28 - Diagonal-tile-4-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 4 × 4 tiles, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 29 - Diagonal-tile-4-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 4 × 4 tiles, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 30 - Diagonal-tile-8-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 8 × 8 tiles, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 31 - Diagonal-tile-8-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 8 × 8 tiles, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 32 - Diagonal-tile-16-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 16 × 16 tiles, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 33 - Diagonal-tile-16-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 16 × 16 tiles, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 34 - Diagonal-tile-32-s-1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 32 × 32 tiles, cyclically shifts successive rows at slope -1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 35 - Diagonal-tile-32-s+1/sequence+P8

**Family:** Diagonal permutation

Treats bytes as independent 32 × 32 tiles, cyclically shifts successive rows at slope +1 and emits diagonal columns. Keeps incomplete final tile unchanged, then applies the one-correction sequence/P8 method.

- **Suitable data:** Periodic or grid-like byte layouts where adjacent diagonals may expose repeated or regular values.
- **Trade-offs:** Geometry and slope are fixed; inappropriate layout can scramble useful repetition; permutation and sequence scan cost time.
- **Decoder:** TSD1 reader, matching diagonal inverse, P8 decoder, correction-lane merge and seq inverse.

## 36 - PPMd-I O4 M4MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 4, model memory 4 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 4 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 4, 4 MiB memory, restart mode.

## 37 - PPMd-I O4 M16MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 4, model memory 16 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 16 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 4, 16 MiB memory, restart mode.

## 38 - PPMd-I O6 M4MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 6, model memory 4 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 4 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 6, 4 MiB memory, restart mode.

## 39 - PPMd-I O6 M16MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 6, model memory 16 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 16 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 6, 16 MiB memory, restart mode.

## 40 - PPMd-I O8 M4MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 8, model memory 4 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 4 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 8, 4 MiB memory, restart mode.

## 41 - PPMd-I O8 M16MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 8, model memory 16 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 16 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 8, 16 MiB memory, restart mode.

## 42 - PPMd-I O12 M4MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 12, model memory 4 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 4 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 12, 4 MiB memory, restart mode.

## 43 - PPMd-I O12 M16MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 12, model memory 16 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 16 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 12, 16 MiB memory, restart mode.

## 44 - PPMd-I O16 M4MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 16, model memory 4 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 4 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 16, 4 MiB memory, restart mode.

## 45 - PPMd-I O16 M16MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 16, model memory 16 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 16 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 16, 16 MiB memory, restart mode.

## 46 - PPMd-I O12 M64MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-I prediction-by-partial-matching, context order 12, model memory 64 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 64 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-I order 12, 64 MiB memory, restart mode.

## 47 - PPMd-H O16 M512MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-H prediction-by-partial-matching, context order 16, model memory 512 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 512 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-H order 16, 512 MiB memory, restart mode.

## 48 - PPMd-H O25 M1024MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-H prediction-by-partial-matching, context order 25, model memory 1024 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 1024 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-H order 25, 1024 MiB memory, restart mode.

## 49 - PPMd-H O32 M1024MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-H prediction-by-partial-matching, context order 32, model memory 1024 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 1024 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-H order 32, 1024 MiB memory, restart mode.

## 50 - PPMd-H O16 M1024MiB restart

**Family:** Standard backend

Stock 7-Zip PPMd-H prediction-by-partial-matching, context order 16, model memory 1024 MiB, restart restoration mode. Compresses direct bytes without a Lossless Codec Factory transform.

- **Suitable data:** Natural-language text, source code and textual records with recurring contexts.
- **Trade-offs:** Model allocates up to its 1024 MiB setting plus overhead; higher orders can help longer patterns but may be slower or less effective on short/noisy blocks.
- **Decoder:** TSD1 reader and ppmd-high helper supporting PPMd-H order 16, 1024 MiB memory, restart mode.

## 51 - Core Mix P8-64

**Family:** Native compression

Uses the alternate native ultra-p8-64 Core Mix backend on original bytes, with P8 frame grouping and adaptive context coding.

- **Suitable data:** General bytes with sufficient block-level structure.
- **Trade-offs:** Alternate backend can produce different sizes and timing; not a stand-alone standard P8 codec.
- **Decoder:** TSD1 reader and matching ultra-p8-64 native coredecode_parallel.

## 52 - Exact repeats+one correction/P8-64

**Family:** Sequence discovery

Same exact run and one-correction four-lane transform as method 4, using the alternate P8-64 native backend for each lane.

- **Suitable data:** Regular integer data with occasional exceptions.
- **Trade-offs:** Additional candidate scan, four streams, and alternate native backend costs.
- **Decoder:** TSD1 reader, matching ultra-p8-64 coredecode_parallel, correction merge and seq inverse.

## 53 - Exact repeats+one correction/XZ-9 whole

**Family:** Sequence discovery

Same four-lane transform as method 4, compressing each complete nonempty lane as an XZ-9 stream in a THY1 frame.

- **Suitable data:** Repeated patterns and occasional outliers where XZ suits the residual bytes.
- **Trade-offs:** High compression cost, four lane headers and whole-lane decoding.
- **Decoder:** TSD1 reader and ultra-p8-64 fast_whole native helper linked to liblzma.

## 54 - Exact repeats+one correction/XZ-9 residual16MiB parallel

**Family:** Sequence discovery

Like 53, but splits the residual byte lane into independent chunks of at most 16 MiB; native helper decompresses chunks in parallel.

- **Suitable data:** Larger structured blocks with substantial unmatched residuals.
- **Trade-offs:** Chunk splitting can reduce compression; parallel decoder requires more CPU and memory.
- **Decoder:** TSD1 reader and ultra-p8-64 fast_parallel native helper linked to liblzma.

## 80 - Calendar date partition / epoch adaptive

**Family:** Calendar

Tries canonical concatenated YYYYMMDD records as epoch-day offsets, delta bitpacks/varints, month dictionaries/runs or bitmaps; chooses the smallest exact typed frame, optionally Zstd-19. Edge fragments retained.

- **Suitable data:** Valid fixed-width eight-digit calendar dates without separators.
- **Trade-offs:** Not a CSV/date parser for arbitrary formats; typed record framing and probing cost bytes/time, fallback on no gain.
- **Decoder:** TSD1 reader, calendar adapter and st_calendar date inverse, Python zstandard.

## 81 - Calendar zoned time / offset dictionary adaptive

**Family:** Calendar

Tries canonical newline-separated YYYYMMDDTHHMMSS±HHMM[zone] records using epoch/day or month grouping, time-of-day and dictionaries of lexical zones and actual offsets; chooses smallest exact typed frame, optionally Zstd-19.

- **Suitable data:** Canonical second-resolution zoned timestamps, repeated zones and nearby times.
- **Trade-offs:** Other timestamp syntax is not supported; dictionary overhead and validation cost; literal fallback when no gain.
- **Decoder:** TSD1 reader, calendar adapter and st_calendar timestamp inverse, Python zstandard.

## 100 - Structured JSON type lanes / Zstd3

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by token type; emits native MJA1 archive with Zstd level 3. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 101 - Structured JSON type lanes / Zstd9

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by token type; emits native MJA1 archive with Zstd level 9. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 102 - Structured JSON type lanes / Zstd19

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by token type; emits native MJA1 archive with Zstd level 19. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 103 - Structured JSON key lanes / Zstd3

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by associated key; emits native MJA1 archive with Zstd level 3. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 104 - Structured JSON key lanes / Zstd9

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by associated key; emits native MJA1 archive with Zstd level 9. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 105 - Structured JSON key lanes / Zstd19

**Family:** JSON lexical lanes

Separates JSON-like lexical structure from values, grouping values by associated key; emits native MJA1 archive with Zstd level 19. Restores exact source bytes rather than normalized JSON.

- **Suitable data:** JSON-like records or block fragments containing repeated keys and similar values.
- **Trade-offs:** Probe requires plausible JSON-like structure; not a generic JSON parser or schema guarantee. Lane metadata and higher Zstd levels can cost time or size.
- **Decoder:** TSD1 reader and built json_lanes native helper (libzstd).

## 106 - Low-count 2-bit + exact overflow / Zstd1

**Family:** Low-count bytes

Packs low integer counts into 2-bit symbols, preserves full exact values beyond the low-count range in overflow data, and compresses using Zstd level 1.

- **Suitable data:** Raw uint8 counts, especially blocks whose sampled bytes are at least 85% values 0–3.
- **Trade-offs:** Overflow-heavy data and framing can dilute savings; heuristic does not identify microscopy container formats.
- **Decoder:** TSD1 reader and native count_lanes shared library linked to libzstd.

## 107 - Low-count 2-bit + exact overflow / Zstd3

**Family:** Low-count bytes

Packs low integer counts into 2-bit symbols, preserves full exact values beyond the low-count range in overflow data, and compresses using Zstd level 3.

- **Suitable data:** Raw uint8 counts, especially blocks whose sampled bytes are at least 85% values 0–3.
- **Trade-offs:** Overflow-heavy data and framing can dilute savings; heuristic does not identify microscopy container formats.
- **Decoder:** TSD1 reader and native count_lanes shared library linked to libzstd.

## 108 - Low-count 2-bit + exact overflow / Zstd9

**Family:** Low-count bytes

Packs low integer counts into 2-bit symbols, preserves full exact values beyond the low-count range in overflow data, and compresses using Zstd level 9.

- **Suitable data:** Raw uint8 counts, especially blocks whose sampled bytes are at least 85% values 0–3.
- **Trade-offs:** Overflow-heavy data and framing can dilute savings; heuristic does not identify microscopy container formats.
- **Decoder:** TSD1 reader and native count_lanes shared library linked to libzstd.

## 110 - BF16 exact exponent lanes (archived interleaved LUT)

**Family:** BF16 bit lanes

Separates exact aligned 16-bit bit-pattern exponents from sign/mantissa; uses a stored table of nine exponents and interleaved variable-width coding, preserving all original bits.

- **Suitable data:** Little-endian BF16-like words with concentrated exponents; probe requires at least 75% in the nine most frequent sampled exponents.
- **Trade-offs:** No quantization, model training or format detection; eligibility requires alignment and size. Sparse exponent tables or lane metadata can hurt.
- **Decoder:** TSD1 reader and native bfloat_lanes shared library on a little-endian host.

## 111 - 32-bit raw delta + byte planes / Zstd1

**Family:** 32-bit word transform

Takes complete little-endian 32-bit words as unsigned bit patterns; subtracts the previous word modulo 2^32, groups four byte planes, compresses using Zstd level 1, and preserves 0–3 trailing bytes.

- **Suitable data:** Aligned raw 32-bit numeric arrays and bit patterns with locally repetitive high bytes.
- **Trade-offs:** Probe checks sampled neighbouring high-byte equality; no float interpretation or container support. Noise or misalignment may lose, and higher Zstd level costs processing.
- **Decoder:** TSD1 reader with NumPy, Python zstandard, inverse plane reorder and cumulative modular addition.

## 112 - 32-bit raw delta + byte planes / Zstd9

**Family:** 32-bit word transform

Takes complete little-endian 32-bit words as unsigned bit patterns; subtracts the previous word modulo 2^32, groups four byte planes, compresses using Zstd level 9, and preserves 0–3 trailing bytes.

- **Suitable data:** Aligned raw 32-bit numeric arrays and bit patterns with locally repetitive high bytes.
- **Trade-offs:** Probe checks sampled neighbouring high-byte equality; no float interpretation or container support. Noise or misalignment may lose, and higher Zstd level costs processing.
- **Decoder:** TSD1 reader with NumPy, Python zstandard, inverse plane reorder and cumulative modular addition.

## 113 - 32-bit raw xor + byte planes / Zstd1

**Family:** 32-bit word transform

Takes complete little-endian 32-bit words as unsigned bit patterns; XORs with the previous word, groups four byte planes, compresses using Zstd level 1, and preserves 0–3 trailing bytes.

- **Suitable data:** Aligned raw 32-bit numeric arrays and bit patterns with locally repetitive high bytes.
- **Trade-offs:** Probe checks sampled neighbouring high-byte equality; no float interpretation or container support. Noise or misalignment may lose, and higher Zstd level costs processing.
- **Decoder:** TSD1 reader with NumPy, Python zstandard, inverse plane reorder and cumulative XOR.

## 114 - 32-bit raw xor + byte planes / Zstd9

**Family:** 32-bit word transform

Takes complete little-endian 32-bit words as unsigned bit patterns; XORs with the previous word, groups four byte planes, compresses using Zstd level 9, and preserves 0–3 trailing bytes.

- **Suitable data:** Aligned raw 32-bit numeric arrays and bit patterns with locally repetitive high bytes.
- **Trade-offs:** Probe checks sampled neighbouring high-byte equality; no float interpretation or container support. Noise or misalignment may lose, and higher Zstd level costs processing.
- **Decoder:** TSD1 reader with NumPy, Python zstandard, inverse plane reorder and cumulative XOR.

