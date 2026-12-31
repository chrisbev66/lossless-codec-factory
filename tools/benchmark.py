#!/usr/bin/env python3
"""Compare explicit trusted input files; complete archive size and exact restoration."""
import argparse,bz2,gzip,hashlib,json,lzma,pathlib,platform,statistics,subprocess,sys,tempfile,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def timed(fn):
    t=time.perf_counter();v=fn();return v,time.perf_counter()-t
def main():
    p=argparse.ArgumentParser();p.add_argument('inputs',nargs='+',type=pathlib.Path);p.add_argument('--runs',type=int,default=3);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('report exists')
    if not 1<=a.runs<=10:p.error('runs 1..10')
    result={'platform':platform.platform(),'cpu':platform.processor(),'python':platform.python_version(),'timing_boundary':'Lossless Codec Factory end-to-end CLI file IO and candidate verification; stdlib controls in memory; not a matched speed leaderboard','files':[]}
    for f in a.inputs:
        raw=f.read_bytes();n=len(raw);rows=[]
        with tempfile.TemporaryDirectory() as d:
            d=pathlib.Path(d);source=d/'source';source.write_bytes(raw)
            for i in range(a.runs):
                z=d/f'archive-{i}';out=d/f'out-{i}';rep=d/f'report-{i}.json';cmd=[sys.executable,str(ROOT/'codec_factory.py')]
                _,enc=timed(lambda:subprocess.run([*cmd,'encode',str(source),str(z),'--report',str(rep),'--jobs','1'],check=True,stdout=subprocess.DEVNULL))
                _,dec=timed(lambda:subprocess.run([*cmd,'decode',str(z),str(out)],check=True,stdout=subprocess.DEVNULL))
                if out.read_bytes()!=raw:raise RuntimeError('Lossless Codec Factory restore mismatch')
                rows.append({'codec':'Lossless Codec Factory base','bytes':z.stat().st_size,'archive_sha256':sha(z.read_bytes()),'encode_s':enc,'decode_s':dec,'exact':True})
                for name,encode,decode in [('gzip-9',lambda:gzip.compress(raw,compresslevel=9,mtime=0),gzip.decompress),('bz2-9',lambda:bz2.compress(raw,compresslevel=9),bz2.decompress),('XZ-9',lambda:lzma.compress(raw,preset=9),lzma.decompress)]:
                    b,e=timed(encode);v,t=timed(lambda:decode(b))
                    if v!=raw:raise RuntimeError(name+' restore mismatch')
                    rows.append({'codec':name,'bytes':len(b),'archive_sha256':sha(b),'encode_s':e,'decode_s':t,'exact':True})
        sums=[]
        for name in dict.fromkeys(x['codec'] for x in rows):
            r=[x for x in rows if x['codec']==name];en=statistics.median(x['encode_s'] for x in r);de=statistics.median(x['decode_s'] for x in r)
            sums.append({'codec':name,'median_archive_bytes':statistics.median(x['bytes'] for x in r),'encode_MB_s':n/1e6/en,'decode_MB_s':n/1e6/de,'all_exact':True})
        result['files'].append({'name':f.name,'input_bytes':n,'input_sha256':sha(raw),'summary':sorted(sums,key=lambda x:x['median_archive_bytes']),'trials':rows})
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print('All benchmark restores verified')
if __name__=='__main__':main()
