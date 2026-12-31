#!/usr/bin/env python3
"""Synthetic exact BF16 specialist versus matched direct Zstd controls, local only."""
import json, pathlib, random, struct, sys, tempfile
import zstandard as z
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import workbench_worker as w
import specialist_bfloat as bf
from test_specialist_bfloat import generate
def main():
    e=bf.install(w.load_engine(False))
    prev=e.Work
    controls={201:1,203:3,209:9,219:19}
    e.R.update({k:f'Matched direct Zstd{v} (smoke control only)' for k,v in controls.items()})
    class ControlWork(prev):
        def encode(self,b,r):
            if r in controls:return z.ZstdCompressor(level=controls[r]).compress(b)
            return super().encode(b,r)
        def decode(self,b,r,n):
            if r in controls:return z.ZstdDecompressor().decompress(b,max_output_size=n)
            return super().decode(b,r,n)
    e.Work=ControlWork
    result={'method':'Original generated BF16 words; each stream independent, all TSD1 framing included; control IDs for this smoke only, not release formats; single observed local run.','rows':[]}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td)
        for dataset,seed in [('training',120),('holdout',321)]:
            src=d/dataset;src.write_bytes(generate(seed,262144)+b'\x01\x02\x03')
            rows=[]
            for r in [110,*controls]:
                x=w.trial(e,src,r,64,d/f'{dataset}-{r}.tt',d,w.sha(src));x['dataset']=dataset;rows.append(x)
            result['rows'].extend(rows)
        train=[x for x in result['rows'] if x['dataset']=='training' and x['method'] in controls]
        frozen=min(train,key=lambda x:x['archive_bytes'])['method']
        test=[x for x in result['rows'] if x['dataset']=='holdout']
        s=next(x for x in test if x['method']==110);c=next(x for x in test if x['method']==frozen)
        result['frozen_holdout']={'specialist':s,'control':c,'saving_pct':100*(1-s['archive_bytes']/c['archive_bytes'])}
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
