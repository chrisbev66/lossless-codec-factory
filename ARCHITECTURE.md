# Approach
Separate modelling and entropy coding. Each numbered candidate defines a reversible representation and coding strategy. On small inputs evaluate candidate output size, decode-verify before selection. On larger blocks sample and shortlist, test gate region then full finalists. Literal fallback is included (framing still adds overhead); size-first selection can take longer than established simple codecs.
- codec_factory.py: relative-path CLI wrapper around preserved code.
- engine/discovery.py: trial/selection, TSD1 reader/writer, full source hash.
- engine/catalogue.py and grid_scan.py: exact catalogue and reversible permutations.
- engine/native/: C++ TH01 Core Mix and exact arithmetic/repeat/sequence transforms.
- engine/simd/delta.cpp: optional native delta with Python fallback.
- engine/st-s-ppmd-high-candidate/: pinned upstream PPMd candidates.
- engine/general-extras/, ultra-p8-64/: extra P8-64 and hybrid transforms.
- engine/calendar-candidate/: typed lexical-gated calendar data; preserve partial edge bytes, literal fallback.
The original recipe IDs remain immutable. Exact restoration, full overhead and held-out testing matter. Factory-specific commissioned sample ranking, indexed frozen outputs, and separately tuned Super profiles are not implied by this base CLI. No public service, encryption or semantic indexing in base. See internal handoff for broader approach; do not conflate profile benchmark claims.
