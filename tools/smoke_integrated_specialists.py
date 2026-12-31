#!/usr/bin/env python3
"""End-to-end synthetic mixed-specialist iterative discovery proof."""
import json,pathlib,random,struct,sys,tempfile,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_specialist_bfloat import generate
B=65536
def data(seed):
    r=random.Random(seed)
    lines=b''.join(f'{{"sensor":"sample-{j%11}","sequence":{seed*10000+j},"value":{j%17}.00,"ok":true}}\n'.encode() for j in range(2000))
    counts=bytes(r.randrange(4) if r.random()<.97 else r.randrange(4,256) for _ in range(B))
    bf=generate(seed,B//2)
    words=struct.pack('<'+'I'*(B//4),*(0x3f800000+(j//64)*256+r.randrange(4) for j in range(B//4)))
    return lines[:B]+counts+bf+words
def main():
    p=pathlib.Path(tempfile.mkdtemp(prefix='lossless-codec-factory-four-family-'))
    t=p/'train.bin';h=p/'holdout.bin';t.write_bytes(data(32));h.write_bytes(data(81))
    d=p/'output';d.mkdir()
    cfg=dict(train=str(t),holdout=str(h),advanced=True,specialists=True,
             methods=[0,1,9,51,*range(100,109),110,*range(111,115)],block_kib=[64],
             mode='iterative',objective='size',min_saving_pct=10,jobs=1,memory_mib=4096,time_seconds=180,
             sample_kib=256,gate_kib=256,shortlist=8,finalists=5,mixed=True,mixed_limit=4,rounds=2,round_trials=12)
    (d/'config.json').write_text(json.dumps(cfg))
    subprocess.run([sys.executable,str(ROOT/'workbench_worker.py'),'--config',str(d/'config.json'),'--run-dir',str(d)],check=True,timeout=180)
    report=json.loads((d/'report.json').read_text())
    for name,src in [('winner.tt',t),('holdout.tt',h)]:
        out=p/(name+'.decoded')
        subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'--advanced','--specialists','decode',str(d/name),str(out)],check=True)
        assert out.read_bytes()==src.read_bytes()
    report['configuration']['train']='Synthetic training fixture'
    report['configuration']['holdout']='Synthetic independent holdout'
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
