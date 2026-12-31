"""Standalone exact 2bit codec CLI; historical SGR7F001 / SGR6F001 implementations."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
import full_fast_stream as fast
import size_profile as size


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive(path):
    with open(path, "rb") as f:
        magic = f.read(8)
    if magic == fast.MAGIC:
        return fast.Archive(path), fast
    if magic == size.MAGIC:
        return size.Archive(path), size
    raise ValueError("not an SGR7F001 or SGR6F001 archive")


def restore(src, dst):
    a, mod = archive(src)
    h = hashlib.sha256()
    n = 0
    t = time.perf_counter()
    with open(dst, "xb") as out:
        if mod is fast:
            blocks = (a.block(e, i) for e in a.ext for i in range(e["count"]))
        else:
            blocks = (a.block(i) for i in range(len(a.o) - 1))
        for chunk in blocks:
            n += len(chunk)
            if n > a.n:
                raise ValueError("archive exceeded declared output size")
            h.update(chunk)
            out.write(chunk)
        if n != a.n:
            raise ValueError("wrong decoded size")
    return {"restored_bytes": n, "sha256": h.hexdigest(),
            "decode_s": time.perf_counter() - t,
            "archive_bytes": os.path.getsize(src)}


def encode(src, dst, profile, workers):
    # Validate the historical format and bounds before invoking the original encoder.
    if not Path(src).is_file():
        raise ValueError("source is not a file")
    if Path(dst).exists():
        raise FileExistsError(dst)
    with open(src, "rb") as f:
        import mmap
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            records = fast.readindex(lambda p, n: m[p:p+n])
            ext = fast.make_extents(records, len(m))
            if not any(e["kind"] == "DNA" and e["size"] >= 4096 for e in ext):
                raise ValueError("need at least one sequence of 16,384 bases for historical dictionary training")
            if any(e["start"] + e["size"] > len(m) for e in ext):
                raise ValueError("2bit record outside file")
    t = time.perf_counter()
    result = (fast if profile == "fast" else size).encode(src, dst, workers)
    return {"profile": profile, "source_bytes": os.path.getsize(src),
            "archive_bytes": os.path.getsize(dst), "encode_total_s": time.perf_counter() - t}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="op", required=True)
    q = s.add_parser("encode")
    q.add_argument("source")
    q.add_argument("archive")
    q.add_argument("--profile", choices=("fast", "size"), default="fast")
    q.add_argument("--workers", type=int, default=1)
    q = s.add_parser("decode")
    q.add_argument("archive")
    q.add_argument("output")
    q = s.add_parser("sha256")
    q.add_argument("file")
    a = p.parse_args()
    if a.op == "encode":
        if a.workers < 1:
            p.error("workers must be positive")
        print(json.dumps(encode(a.source, a.archive, a.profile, a.workers)))
    elif a.op == "decode":
        print(json.dumps(restore(a.archive, a.output)))
    else:
        print(digest(a.file))


if __name__ == "__main__":
    main()
