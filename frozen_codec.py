#!/usr/bin/env python3
"""Frozen Lossless Codec Factory encoder/decoder: no search, no network, no original training data."""
import argparse, concurrent.futures, hashlib, importlib.util, itertools, json, os, pathlib, sys, tempfile, time
ROOT=pathlib.Path(__file__).resolve().parent
MIB=1<<20

def prepare_helpers(profile):
    # ZIP extractors vary in their handling of POSIX permission bits. Restore
    # owner-executable permission only for known bundled native helper paths.
    known=['engine/bin/coreencode','engine/bin/coredecode_parallel','engine/bin/seq',
           'engine/ultra-p8-64/bin/coreencode','engine/ultra-p8-64/bin/coredecode_parallel',
           'engine/ultra-p8-64/bin/fast_whole','engine/ultra-p8-64/bin/fast_parallel',
           'engine/st-s-ppmd-high-candidate/ppmd-high','engine/bin/json_lanes']
    methods=set(profile['methods'])
    required=set()
    if any(0<r<36 and r!=9 for r in methods):required.update(known[:3])
    if methods & set(range(36,51)):required.add(known[7])
    if methods & set(range(51,55)):required.update(known[:7])
    if methods & set(range(100,106)):required.add(known[8])
    for rel in known:
        path=ROOT/rel
        if not path.is_file():
            if rel in required:raise RuntimeError('Missing native helper '+rel+'; build for your platform first.')
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise ValueError('Unexpected helper path')
        if os.name=='posix' and not os.access(path,os.X_OK):path.chmod(path.stat().st_mode|0o100)
        if rel in required and not os.access(path,os.X_OK):raise RuntimeError('Native helper is not executable: '+rel)

def load(profile):
    prepare_helpers(profile)
    sys.path.insert(0,str(ROOT/'engine'))
    if profile['advanced']:
        driver=ROOT/'engine/calendar-candidate/candidate.py'
        sys.path.insert(0,str(driver.parent))
        spec=importlib.util.spec_from_file_location('frozen_advanced',driver);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);engine=mod.base
    else:
        import discovery as engine
    if profile['specialists']:
        import specialist_ingredients, specialist_counts, specialist_bfloat, specialist_words
        for module in (specialist_ingredients,specialist_counts,specialist_bfloat,specialist_words):
            if set(profile['methods']) & set(module.RECIPES):
                if not module.available():raise RuntimeError('Required specialist helper is missing; consult README.md')
                module.install(engine)
    methods=set(profile['methods'])|{0}
    if methods-set(engine.R):raise RuntimeError('Required codec methods unavailable; build helpers as instructed')
    # This package cannot silently choose a method outside its frozen profile.
    for rid in set(engine.R)-methods:engine.R.pop(rid)
    return engine

def validate_profile(p):
    methods=p['methods']
    if not isinstance(methods,list) or not methods or len(set(methods))!=len(methods) or not all(isinstance(x,int) and 0<=x<=255 for x in methods):raise ValueError('Invalid frozen method list')
    if not 1<=int(p['workers'])<=16 or not 64<=int(p['block_kib'])<=49152:raise ValueError('Invalid frozen resource settings')
    if not p['mixed'] and len(methods)!=1:raise ValueError('Fixed profile requires one method')
    return p

def encode(src,dst,profile,engine):
    bs=profile['block_kib']*1024;methods=profile['methods'];jobs=profile['workers']
    expected=src.stat().st_size;checksum=hashlib.sha256();done=0;counts={};errors=0
    def one(raw):
        with tempfile.TemporaryDirectory(prefix='tt-frozen-') as td:
            w=engine.Work(pathlib.Path(td))
            best,used=raw,0;fail=0
            for rid in methods:
                if rid==0:continue
                try:
                    z=w.encode(raw,rid)
                    if len(z)<len(best):
                        if w.decode(z,rid,len(raw))!=raw:raise ValueError('Exactness check failed')
                        best,used=z,rid
                except Exception:fail+=1
            return best,used,fail
    with src.open('rb') as f,dst.open('xb+') as o,concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        o.write(engine.H.pack(b'TSD1',expected,bs,bytes(32)))
        while batch:=list(itertools.islice(iter(lambda:f.read(bs),b''),jobs*2)):
            # Bounded batches, deterministic block order across CPU workers.
            for raw,(payload,rid,failed) in zip(batch,pool.map(one,batch)):
                checksum.update(raw);done+=len(raw);errors+=failed
                counts[str(rid)]=counts.get(str(rid),0)+1
                o.write(engine.B.pack(rid,len(raw),len(payload)));o.write(payload)
        if done!=expected:raise ValueError('Source length changed during encode')
        o.seek(0);o.write(engine.H.pack(b'TSD1',expected,bs,checksum.digest()))
    return dict(input_bytes=done,archive_bytes=dst.stat().st_size,source_sha256=checksum.hexdigest(),used_blocks=counts,candidate_errors=errors)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['encode','decode','info'])
    p.add_argument('source',type=pathlib.Path,nargs='?');p.add_argument('destination',type=pathlib.Path,nargs='?')
    a=p.parse_args()
    profile=validate_profile(json.loads((ROOT/'profile.json').read_text(encoding='utf-8')))
    if a.command=='info':
        print(json.dumps(profile,indent=2));return
    if a.source is None or a.destination is None:p.error('source and destination required')
    if not a.source.is_file() or a.destination.exists() or a.source.resolve()==a.destination.resolve():p.error('Use an existing input and a fresh output path.')
    engine=load(profile)
    tmp=a.destination.with_name(a.destination.name+'.partial')
    if tmp.exists():p.error('Partial output already exists; choose a fresh path.')
    start=time.perf_counter()
    try:
        if a.command=='encode':result=encode(a.source,tmp,profile,engine)
        else:
            engine.decode(a.source,tmp)
            result={'restored_bytes':tmp.stat().st_size}
        if a.destination.exists():raise FileExistsError('Destination appeared during operation')
        # Hard-link publish refuses overwrite even if another process creates destination.
        os.link(tmp,a.destination);tmp.unlink()
    except BaseException:
        tmp.unlink(missing_ok=True);raise
    result['wall_seconds']=time.perf_counter()-start;print(json.dumps(result,indent=2))
if __name__=='__main__':main()
