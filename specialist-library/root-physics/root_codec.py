"""Original STRX1 ROOT storage prototype CLI. Trusted local ROOT TTree/ZLIB1 files only."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import exact_root as codec
import bench_physics as bp


def encode(src, dst, profile):
    if dst.exists():
        raise FileExistsError(dst)
    if src.stat().st_size >= 2**32:
        raise ValueError("original STRX1 uses a uint32 total size field")
    t=time.perf_counter()
    metadata, baskets=bp.read_file(str(src))
    if not baskets:
        raise ValueError("no supported data-bearing TTree baskets")
    original, prefix=codec.make_skeleton(src, metadata, baskets)
    archive=prefix+bp.make_archive(metadata,baskets,"ST "+profile.title())
    elapsed=time.perf_counter()-t
    # Never emit an archive until the real original inverse proves exact bytes.
    v=time.perf_counter()
    restored=codec.restore(archive)
    if restored != original:
        raise ValueError("historical format cannot exactly reproduce source")
    verify_s=time.perf_counter()-v
    with dst.open("xb") as f:
        f.write(archive)
    return dict(source_bytes=len(original),archive_bytes=len(archive),
                wrapper_bytes=len(prefix),baskets=len(baskets),encode_s=elapsed,
                encoder_validation_s=verify_s,sha256=hashlib.sha256(original).hexdigest())


def decode(src,dst):
    if dst.exists():
        raise FileExistsError(dst)
    t=time.perf_counter()
    original=codec.restore(src.read_bytes())
    with dst.open("xb") as f:
        f.write(original)
    h=hashlib.sha256(original).hexdigest()
    return dict(restored_bytes=len(original),decode_s=time.perf_counter()-t,sha256=h)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="op",required=True)
    a=sub.add_parser("encode"); a.add_argument("source",type=Path);a.add_argument("archive",type=Path)
    a.add_argument("--profile",choices=["fast","size"],default="fast")
    a=sub.add_parser("decode");a.add_argument("archive",type=Path);a.add_argument("output",type=Path)
    s=p.parse_args()
    print(json.dumps(encode(s.source,s.archive,s.profile) if s.op=="encode" else decode(s.archive,s.output)))


if __name__=="__main__":
    main()
