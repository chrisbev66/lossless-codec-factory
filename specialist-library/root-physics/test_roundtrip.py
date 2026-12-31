"""Synthetic ROOT TTrees with independent values, metadata and basket boundaries."""
import hashlib
import json
import pathlib as P
import subprocess
import sys
import tempfile
import time
import numpy as np
import uproot

HERE=P.Path(__file__).resolve().parent


def fixture(path,seed,n,batch,compression):
    rng=np.random.default_rng(seed)
    with uproot.recreate(path,compression=compression) as f:
        tree=f.mktree("Observations",{"event":"uint32","signal":"float32","counts":"int32","coord":"float64"},title=f"synthetic {seed}")
        for start in range(0,n,batch):
            k=min(batch,n-start)
            ix=np.arange(start,start+k,dtype="uint32")
            tree.extend({"event":ix,
                         "signal":rng.normal(1.3,0.03,k).astype("float32"),
                         "counts":rng.integers(-20,20,k,dtype="int32"),
                         "coord":(ix.astype("float64")*.0005)})
        f["README"]="Synthetic trusted test fixture; no scientific observations."


def run(*args):
    t=time.perf_counter()
    p=subprocess.run([sys.executable,str(HERE/"root_codec.py"),*map(str,args)],
                     capture_output=True,text=True,check=True)
    return time.perf_counter()-t,json.loads(p.stdout.strip())


def main():
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        root=P.Path(temp)
        for label,seed,n,batch in [("development",713,20000,3001),("holdout",894,26000,4193)]:
            src=root/(label+".root");fixture(src,seed,n,batch,uproot.ZLIB(1))
            raw=src.read_bytes()
            for profile in ("fast","size"):
                arc=root/(label+profile+".strx")
                out=root/(label+profile+".root")
                ew,e=run("encode",src,arc,"--profile",profile)
                dw,d=run("decode",arc,out)
                assert raw==out.read_bytes() and e["sha256"]==d["sha256"]==hashlib.sha256(raw).hexdigest()
                rows.append(dict(fixture=label,profile=profile,**e,**{k:v for k,v in d.items() if k!="sha256"},
                                 byte_identical=True,encode_cli_wall_s=ew,decode_cli_wall_s=dw,
                                 encode_MB_s=len(raw)/1e6/(e["encode_s"]+e["encoder_validation_s"]),
                                 decode_MB_s=len(raw)/1e6/d["decode_s"]))
        # Unsupported compressor rejects rather than silently reconstructing a different file.
        wrong=root/"unsupported.root";fixture(wrong,421,10000,3000,uproot.ZSTD(3))
        arc=root/"unsupported.strx"
        proc=subprocess.run([sys.executable,str(HERE/"root_codec.py"),"encode",str(wrong),str(arc)],
                            capture_output=True)
        assert proc.returncode!=0 and not arc.exists()
    print(json.dumps(dict(python=sys.version,uproot=uproot.__version__,numpy=np.__version__,
                          scope="synthetic ROOT TTree/ZLIB1",rows=rows,unsupported_rejected=True),indent=2))


if __name__=="__main__":
    main()
