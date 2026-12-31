"""Generate independent valid synthetic UCSC 2bit v0 files and measure exact roundtrips."""
import hashlib
import json
import random
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import zstandard as z

HERE = Path(__file__).resolve().parent


def make_2bit(path, seed, endian, name, bases):
    rng = random.Random(seed)
    records = []
    for i, n in enumerate(bases):
        # Mixed random, biased, repeated, and uniform packed-base segments.
        data = bytearray()
        for k in range((n+3)//4):
            j = k//8192 % 4
            data.append(rng.randrange(256) if j == 0 else
                        rng.choice((0, 0, 17, 85, 85, 170, 255)) if j == 1 else
                        ((k % 13) * 17) % 256 if j == 2 else 0)
        # Unused low bits of final packed byte zeroed.
        if n % 4:
            data[-1] &= (255 << (2 * (4-n%4))) & 255
        nstarts, nlens = [11, 1003], [7, 31]
        mstarts, mlens = [76, 1512], [11, 23]
        hdr = struct.pack(endian+"12I", n, 2, *nstarts, *nlens,
                          2, *mstarts, *mlens, 0)
        # Exactly 12 uint32 words (two extra words in struct construction removed).
        hdr = hdr[:48]
        records.append((f"{name}_{i+1}".encode("ascii"), hdr+bytes(data)))
    first = 16+sum(1+len(n)+4 for n, _ in records)
    out = bytearray(struct.pack(endian+"IIII", 0x1a412743, 0, len(records), 0))
    offset = first
    for n, body in records:
        out += bytes([len(n)]) + n + struct.pack(endian+"I", offset)
        offset += len(body)
    for _, body in records:
        out += body
    path.write_bytes(out)


def run(*args):
    t = time.perf_counter()
    cmd = [sys.executable, str(HERE/"reference_codec.py"), *map(str, args)]
    r = subprocess.run(cmd, text=True, capture_output=True, check=True)
    return time.perf_counter()-t, json.loads(r.stdout.splitlines()[-1])


def main():
    report = {"scope":"generated, valid v0 2bit only", "python":sys.version, "rows":[]}
    with tempfile.TemporaryDirectory() as root:
        root = Path(root)
        for label, seed, endian, lengths in [
                ("development", 234, ">", (1240003, 2600001)),
                ("holdout", 341, "<", (1860001, 950002, 1555555))]:
            source = root/(label+".2bit")
            make_2bit(source, seed, endian, label, lengths)
            raw = source.read_bytes()
            for profile in ("fast", "size"):
                arc, out = root/(label+profile+".sgr"), root/(label+profile+".2bit")
                ew, e = run("encode", source, arc, "--profile", profile, "--workers", 1)
                dw, d = run("decode", arc, out)
                assert out.read_bytes() == raw
                assert d["sha256"] == hashlib.sha256(raw).hexdigest()
                report["rows"].append({"fixture":label, "profile":profile, **e, **d,
                    "sha256":d["sha256"], "byte_identical":True,
                    "encode_cli_wall_s":ew, "decode_cli_wall_s":dw,
                    "encode_MB_s":len(raw)/1e6/e["encode_total_s"],
                    "decode_MB_s":len(raw)/1e6/d["decode_s"]})
            for level in (3, 16):
                t = time.perf_counter()
                packed = z.ZstdCompressor(level=level).compress(raw)
                e = time.perf_counter()-t
                t = time.perf_counter()
                assert z.ZstdDecompressor().decompress(packed) == raw
                d = time.perf_counter()-t
                report["rows"].append({"fixture":label, "profile":f"whole-zstd{level}-in-memory-control",
                    "source_bytes":len(raw),"archive_bytes":len(packed),
                    "byte_identical":True,"encode_MB_s":len(raw)/1e6/e,
                    "decode_MB_s":len(raw)/1e6/d})
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()

