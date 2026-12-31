#!/usr/bin/env python3
"""Local experimental Lossless Codec Factory workbench runner, using actual frozen TSD1 methods."""
from __future__ import annotations
import argparse, concurrent.futures, hashlib, importlib.util, json, math, os, pathlib, platform, re, resource, shutil, sys, tempfile, time
from collections import Counter
from workbench_search import candidate_key, propose
P = pathlib.Path
ROOT = P(__file__).resolve().parent
MIB = 1 << 20

def load_engine(advanced=False, specialists=False):
    sys.path.insert(0, str(ROOT/'engine'))
    # Each run gets a fresh base; optional layers mutate the registry in place.
    # Actual concurrent trial workers share one fully configured engine, not concurrent loads.
    sys.modules.pop('discovery',None)
    if not advanced:
        import discovery as engine
    else:
        path = ROOT/'engine/calendar-candidate/candidate.py'
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location('workbench_advanced', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        engine = module.base
    if specialists:
        import specialist_ingredients, specialist_counts, specialist_bfloat, specialist_words
        available=[m for m in (specialist_ingredients,specialist_counts,specialist_bfloat,specialist_words) if m.available()]
        if not available: raise RuntimeError('No specialist helpers or dependencies are available; see WORKBENCH.md.')
        for module in available:module.install(engine)
    return engine

def registry(advanced=False,specialists=False):
    engine = load_engine(advanced,specialists)
    return [{'id': r, 'name': n} for r, n in sorted(engine.R.items())]

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while b := f.read(MIB): h.update(b)
    return h.hexdigest()

def source_path(s):
    # Windows drive paths work from the local WSL web UI.
    s = str(s).strip().strip('"')
    if len(s) > 2 and s[1] == ':' and s[0].isalpha():
        s = '/mnt/' + s[0].lower() + '/' + s[2:].replace('\\', '/').lstrip('/')
    p = P(s).expanduser().resolve(strict=True)
    if not p.is_file(): raise ValueError('Choose an existing regular file.')
    if p.stat().st_size == 0: raise ValueError('Workbench requires a nonempty source file.')
    return p

def codec_name(value):
    if not isinstance(value,str): raise ValueError('Codec name must be text.')
    name=value.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.'-]{0,63}", name):
        raise ValueError('Codec name must be 1-64 characters: letters, digits, spaces, dots, apostrophes, underscores or hyphens.')
    return name

def codec_slug(name):
    return re.sub(r'[^A-Za-z0-9_-]+','-',codec_name(name)).strip('-_') or 'lossless-codec-factory'

def saved_recipe(report):
    w=report.get('winner')
    if report.get('status')!='complete' or not w or not w.get('exact'):return None
    cfg=report.get('configuration',{})
    name=codec_name(cfg.get('codec_name','Lossless Codec Factory experiment'))
    def metrics(row):
        return {k:row[k] for k in ('archive_bytes','archive_pct','encode_mbps','decode_mbps','exact','size_constraint_met') if k in row}
    h=report.get('holdout')
    return dict(schema=1,format='TSD1',codec_name=name,slug=codec_slug(name),created_at=report.get('created_at'),
                methods=list(w.get('mixed_ids',[])) if w['method']==-1 else [w['method']],
                method_name=w['name'],mixed=w['method']==-1,block_kib=w['block_kib'],
                objective=cfg.get('objective'),min_saving_pct=cfg.get('min_saving_pct'),
                training=metrics(w),holdout=metrics(h) if h else None,
                validation_note=report.get('validation_note'))

def validate(cfg, methods):
    c = dict(cfg)
    c['codec_name']=codec_name(c.get('codec_name','Lossless Codec Factory experiment'))
    train = source_path(c['train'])
    holdout = source_path(c['holdout']) if c.get('holdout', '').strip() else None
    if holdout and os.path.samefile(train, holdout):
        raise ValueError('Holdout must be a different file.')
    c['train'] = str(train); c['holdout'] = str(holdout) if holdout else ''
    ids = sorted(set(map(int, c['methods'])))
    if not ids or not set(ids) <= set(methods): raise ValueError('Select available method IDs.')
    c['methods'] = ids
    raw_saving=c.get('min_saving_pct')
    c['min_saving_pct']=None if raw_saving in (None,'') else float(raw_saving)
    if c['min_saving_pct'] is not None and (not math.isfinite(c['min_saving_pct']) or not 0<=c['min_saving_pct']<100): raise ValueError('Minimum size saving must be 0 to less than 100 percent.')
    c['mixed'] = bool(c.get('mixed',False))
    c['mixed_limit'] = int(c.get('mixed_limit',4))
    if not 2 <= c['mixed_limit'] <= 32: raise ValueError('Mixed shortlist must be 2–32 methods.')
    blocks = sorted(set(map(int, c['block_kib'])))
    if not blocks or len(blocks) > 10 or not all(64 <= b <= 49152 for b in blocks):
        raise ValueError('Provide 1–10 block sizes in KiB (64–49152).')
    c['block_kib'] = blocks
    for key, lo, hi in [('jobs',1,32), ('memory_mib',256,65536), ('time_seconds',5,86400),
                         ('sample_kib',64,4096), ('gate_kib',64,16384),
                         ('shortlist',1,512), ('finalists',1,512)]:
        c[key] = int(c[key])
        if not lo <= c[key] <= hi: raise ValueError(f'{key} must be between {lo} and {hi}.')
    c['rounds']=int(c.get('rounds',5))
    c['round_trials']=int(c.get('round_trials',12))
    if not 1<=c['rounds']<=30 or not 1<=c['round_trials']<=64: raise ValueError('Refinement rounds: 1-30; trials per round: 1-64.')
    if c['mode'] not in ('sampled','full','iterative'): raise ValueError('Unknown search mode.')
    if c['objective'] not in ('size','encode','decode','throughput','balanced'):
        raise ValueError('Unknown objective.')
    return c

def write_report(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)

def sample_file(src, dst, budget, spread=True):
    size = src.stat().st_size
    with src.open('rb') as inp, dst.open('xb') as out:
        if size <= budget:
            shutil.copyfileobj(inp, out)
        elif not spread:
            inp.seek((size-budget)//2)
            out.write(inp.read(budget))
        else:
            chunk = budget//8
            for i in range(8):
                inp.seek(i*(size-chunk)//7)
                out.write(inp.read(chunk))
    return dst

def trial(engine, src, rid, block_kib, arc, scratch, expected, mixed_ids=()):
    """Emit a real TSD1 archive with the selected method and per-block literal fallback.
    Decode using the existing engine reader. Timings include archive and restored file I/O.
    """
    raw_size = src.stat().st_size; block = block_kib*1024
    restored = arc.with_suffix('.restored')
    counter = Counter(); errors=Counter(); h = hashlib.sha256()
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=scratch) as td, src.open('rb') as f, arc.open('xb+') as out:
        w = engine.Work(P(td))
        out.write(engine.H.pack(b'TSD1', raw_size, block, bytes(32)))
        while raw := f.read(block):
            h.update(raw)
            if rid == -1:
                payload,used=raw,0
                for candidate in mixed_ids:
                    if candidate==0: continue
                    try:
                        z=w.encode(raw,candidate)
                        if len(z)<len(payload):
                            if w.decode(z,candidate,len(raw))!=raw: raise ValueError('Mismatch')
                            payload,used=z,candidate
                    except Exception as err:
                        errors[f'{candidate}:{type(err).__name__}']+=1
            else:
                payload = w.encode(raw, rid)
                used = rid
                if len(payload) >= len(raw):
                    payload = raw; used = 0
            counter[used] += 1
            out.write(engine.B.pack(used,len(raw),len(payload)))
            out.write(payload)
        if h.hexdigest() != expected: raise ValueError('Source changed during run')
        out.seek(0); out.write(engine.H.pack(b'TSD1',raw_size,block,h.digest()))
    encode_s = time.perf_counter()-start
    start = time.perf_counter()
    engine.decode(arc, restored)
    decode_s = time.perf_counter()-start
    if restored.stat().st_size != raw_size or sha(restored) != expected:
        raise ValueError('Exact restoration failed')
    restored.unlink()
    archive_bytes = arc.stat().st_size
    return dict(method=rid, name=("Mixed per-block" if rid==-1 else engine.R[rid]), block_kib=block_kib,
                input_bytes=raw_size, archive_bytes=archive_bytes,
                archive_pct=100*archive_bytes/raw_size, encode_s=encode_s, decode_s=decode_s,
                encode_mbps=raw_size/1e6/max(encode_s,1e-9),
                decode_mbps=raw_size/1e6/max(decode_s,1e-9),
                roundtrip_mbps=raw_size/1e6/max(encode_s+decode_s,1e-9),
                used_blocks=dict(counter), mixed_ids=list(mixed_ids), mixed_errors=dict(errors), source_sha256=expected,
                archive_sha256=sha(arc), exact=True)

def meets_size(row, minimum):
    return row.get('exact',False) and (minimum is None or row['archive_pct'] <= 100-minimum+1e-9)

def ordering(rows, objective, baseline=None, minimum=None):
    valid = [r for r in rows if r.get('exact')]
    if not valid: return []
    minima = {k: min(max(r[k],1e-9) for r in (baseline or valid)) for k in ('archive_bytes','encode_s','decode_s')}
    def score(r):
        if objective=='balanced':
            return sum(r[k]/minima[k] for k in minima)
        if objective=='size': return r['archive_bytes']
        if objective=='encode': return r['encode_s']
        if objective=='decode': return r['decode_s']
        return r['encode_s']+r['decode_s']
    return sorted(valid, key=lambda r:(0 if meets_size(r,minimum) else 1,0 if meets_size(r,minimum) else r['archive_pct'],score(r),r['method'],r['block_kib'],tuple(r.get('mixed_ids',[]))))

def run(cfg, run_dir):
    run_dir=P(run_dir).resolve()
    report_path=run_dir/'report.json'
    started=time.time()
    steady_start=time.monotonic()
    report={'status':'running','phases':{},'created_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'exactness':'SHA-256 and restored length on every trial'}
    write_report(report_path, report)
    try:
        # Linux CPU affinity limits simultaneous execution even if a native helper uses threads.
        if hasattr(os, 'sched_getaffinity'):
            cpus=sorted(os.sched_getaffinity(0))
            os.sched_setaffinity(0, cpus[:cfg['jobs']])
        resource.setrlimit(resource.RLIMIT_AS, (cfg['memory_mib']*MIB,cfg['memory_mib']*MIB))
        engine=load_engine(cfg.get('advanced',False),cfg.get('specialists',False))
        cfg=validate(cfg,engine.R)
        report['configuration']=cfg
        minimum=cfg['min_saving_pct']
        report['environment']={'platform':platform.platform(),'python':sys.version.split()[0],
                'cpu_affinity':sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,
                'notes':'Wall-clock file I/O, warm-cache eligible; concurrent trials compete for resources; choose one job for comparable timings.'}
        train=P(cfg['train']); holdout=P(cfg['holdout']) if cfg['holdout'] else None
        train_sha=sha(train)
        holdout_sha=sha(holdout) if holdout else None
        if holdout_sha==train_sha: raise ValueError('Holdout contains the same bytes as training file.')
        report['input_sha256']=train_sha; report['holdout_sha256']=holdout_sha
        combos=[(r,b) for r in cfg['methods'] for b in cfg['block_kib']]
        with tempfile.TemporaryDirectory(prefix='scratch-',dir=run_dir) as td:
            scratch=P(td)
            def phase(name,src,digest,items,keep_best=False,mixed_ids=(),soft_deadline=None):
                items=[candidate_key((*x,mixed_ids)) if len(x)==2 and x[0]==-1 else candidate_key(x) for x in items]
                part={'planned':len(items),'rows':[]}
                report['phases'][name]=part
                report['phase']=name
                write_report(report_path,report)
                def arc_for(item):
                    r,b,mix=item
                    suffix=('-'+'-'.join(map(str,mix))) if mix else ''
                    return scratch/f'{name}-{r}-{b}{suffix}.tt'
                def worker(item):
                    r,b,mix=item; arc=arc_for(item)
                    try:
                        result=trial(engine,src,r,b,arc,scratch,digest,mix)
                        return result,arc
                    except Exception as err:
                        return dict(method=r,name=("Mixed per-block" if r==-1 else engine.R[r]),block_kib=b,mixed_ids=list(mix),exact=False,error=f'{type(err).__name__}: {str(err)[:240]}'),arc
                best_row=None
                def target_for(row):
                    return run_dir/('holdout.tt' if name=='independent_holdout' else 'winner.tt' if meets_size(row,minimum) else 'best-unconstrained.tt')
                def publish(row,arc,old=None):
                    target=target_for(row)
                    arc.replace(target)
                    if old:
                        old_file=old.pop('archive',None)
                        if old_file and old_file!=target.name:(run_dir/old_file).unlink(missing_ok=True)
                    row['archive']=target.name
                    if name=='independent_holdout':report['holdout']=row
                    elif meets_size(row,minimum):
                        report['winner']=row;report.pop('best_unconstrained',None)
                    else:report['best_unconstrained']=row
                pending=iter(items)
                with concurrent.futures.ThreadPoolExecutor(max_workers=cfg['jobs']) as pool:
                    futures=set()
                    def fill():
                        while len(futures)<cfg['jobs'] and (soft_deadline is None or time.monotonic()<soft_deadline):
                            item=next(pending,None)
                            if item is None: break
                            futures.add(pool.submit(worker,item))
                    fill()
                    while futures:
                        done,futures=concurrent.futures.wait(futures,return_when=concurrent.futures.FIRST_COMPLETED)
                        for future in done:
                            row,arc=future.result()
                            if row.get('exact'):row['size_constraint_met']=meets_size(row,minimum)
                            part['rows'].append(row)
                            # Publish each exact best-so-far archive immediately for fixed objectives.
                            # Balanced uses the final set of measurements, so rebuild its final winner.
                            if keep_best and row.get('exact') and cfg['objective']!='balanced':
                                top=ordering(part['rows'],cfg['objective'],minimum=minimum)[0]
                                if top is row:
                                    publish(row,arc,best_row)
                                    best_row=row
                                else: arc.unlink(missing_ok=True)
                            else: arc.unlink(missing_ok=True)
                            arc.with_suffix('.restored').unlink(missing_ok=True)
                            write_report(report_path,report)
                        fill()
                if len(part['rows'])<len(items):
                    part['unstarted_budget']=len(items)-len(part['rows'])
                ranked=ordering(part['rows'],cfg['objective'],minimum=minimum)
                part['ranked']=[dict(method=x['method'],block_kib=x['block_kib'],mixed_ids=x.get('mixed_ids',[])) for x in ranked]
                if keep_best and ranked:
                    winner=ranked[0]
                    if best_row is not winner:
                        supplied=arc_for(candidate_key(winner))
                        rebuilt=trial(engine,src,winner['method'],winner['block_kib'],supplied,scratch,digest,winner.get('mixed_ids',[]))
                        if rebuilt['archive_sha256']!=winner['archive_sha256']:
                            raise ValueError('Winner archive rebuild was not reproducible')
                        part['rebuild_seconds']=rebuilt['encode_s']+rebuilt['decode_s']
                        publish(winner,supplied,best_row)
                write_report(report_path,report)
                if not ranked and soft_deadline is None: raise RuntimeError(f'No exact candidates in {name}; see report.')
                return ranked
            if cfg['mode'] in ('sampled','iterative'):
                s=sample_file(train,scratch/'sample.bin',cfg['sample_kib']*1024)
                digest=sha(s)
                iterative=cfg['mode']=='iterative'
                # Leave roughly half the wall budget for larger gate and full-file validation.
                first_cutoff=steady_start+cfg['time_seconds']*.35 if iterative else None
                ranked=phase('screening',s,digest,combos,soft_deadline=first_cutoff)
                if not ranked: raise RuntimeError('No exact screening candidates within budget; raise the time limit or reduce the initial grid.')
                if iterative:
                    all_rows=list(report['phases']['screening']['rows'])
                    seen={candidate_key(x) for x in combos}
                    report['refinement']={'requested_rounds':cfg['rounds'],'completed_rounds':0,'unique_trials':len(all_rows),'stop_reason':'round limit'}
                    soft_cutoff=steady_start+cfg['time_seconds']*.55
                    for n in range(1,cfg['rounds']+1):
                        if time.monotonic()>=soft_cutoff:
                            report['refinement']['stop_reason']='reserved time for gate and full-file validation';break
                        new=propose(ranked,seen,cfg['round_trials'],cfg['mixed'],cfg['mixed_limit'])
                        if not new:
                            report['refinement']['stop_reason']='no unseen neighbouring candidates';break
                        seen.update(new)
                        phase_name=f'refinement_{n:02d}'
                        rows=phase(phase_name,s,digest,new,soft_deadline=soft_cutoff)
                        part=report['phases'][phase_name]
                        all_rows.extend(part['rows'])
                        ranked=ordering(all_rows,cfg['objective'],minimum=minimum)
                        report['refinement']['completed_rounds']=n
                        report['refinement']['unique_trials']=len(all_rows)
                        report['refinement']['best_screening']=ranked[0]
                        if part.get('unstarted_budget'):
                            report['refinement']['stop_reason']='reserved time for gate and full-file validation'
                            write_report(report_path,report);break
                        write_report(report_path,report)
                    write_report(report_path,report)
                shortlisted=[candidate_key(x) for x in ranked[:cfg['shortlist']]]
                g=sample_file(train,scratch/'gate.bin',cfg['gate_kib']*1024,False)
                gate_cutoff=steady_start+cfg['time_seconds']*.75 if iterative else None
                gate_ranked=phase('gate',g,sha(g),shortlisted,soft_deadline=gate_cutoff)
                if not gate_ranked:
                    report['gate_note']='Time reserved for full-file trials; used screening shortlist.'
                combos=[candidate_key(x) for x in (gate_ranked or ranked)[:cfg['finalists']]]
            ranked=phase('full_training',train,train_sha,combos,True)
            winner=ranked[0]
            frozen_mix=list(winner.get('mixed_ids',[]))
            if cfg['mixed'] and cfg['mode']!='iterative':
                frozen_mix=list(dict.fromkeys(x['method'] for x in ranked))[:cfg['mixed_limit']]
                if len(frozen_mix)>=2:
                    report['phase']='mixed_training'
                    part={'planned':1,'rows':[]}
                    report['phases']['mixed_training']=part
                    write_report(report_path,report)
                    mixed_arc=scratch/'mixed.tt'
                    try:
                        mixed_row=trial(engine,train,-1,winner['block_kib'],mixed_arc,scratch,train_sha,frozen_mix)
                        mixed_row['size_constraint_met']=meets_size(mixed_row,minimum)
                        part['rows'].append(mixed_row)
                        if ordering(ranked+[mixed_row],cfg['objective'],baseline=ranked,minimum=minimum)[0] is mixed_row:
                            (run_dir/winner['archive']).replace(run_dir/'fixed-winner.tt')
                            winner['archive']='fixed-winner.tt'
                            target='winner.tt' if meets_size(mixed_row,minimum) else 'best-unconstrained.tt'
                            mixed_arc.replace(run_dir/target)
                            mixed_row['archive']=target
                            winner=mixed_row
                    except Exception as err:
                        part['rows'].append(dict(method=-1,name='Mixed per-block',block_kib=winner['block_kib'],exact=False,error=f'{type(err).__name__}: {err}'))
                    write_report(report_path,report)
            if not meets_size(winner,minimum):
                report.pop('winner',None)
                report['best_unconstrained']=winner
                report['status']='no_feasible'
                report['error']='No exact full-file candidate met the minimum space saving. Best available archive is reported separately; relax the constraint or broaden the search.'
                write_report(report_path,report)
                return 2
            report['winner']=winner
            report.pop('best_unconstrained',None)
            write_report(report_path,report)
            if holdout:
                rows=phase('independent_holdout',holdout,holdout_sha,[candidate_key(winner)],True)
                report['holdout']=rows[0]
                if not meets_size(rows[0],minimum):report['validation_note']='Frozen winner restored exactly but did not meet the minimum saving on the independent holdout.'
            report['status']='complete'
            write_report(run_dir/'recipe.json',saved_recipe(report))
    except Exception as exc:
        report.update(status='failed',error=f'{type(exc).__name__}: {exc}')
    finally:
        report['runtime_seconds']=time.time()-started
        write_report(report_path,report)
    return 0 if report['status']=='complete' else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry',action='store_true')
    parser.add_argument('--advanced',action='store_true')
    parser.add_argument('--specialists',action='store_true')
    parser.add_argument('--config',type=P)
    parser.add_argument('--run-dir',type=P)
    args=parser.parse_args()
    if args.registry:
        print(json.dumps(registry(args.advanced,args.specialists)))
    elif args.config and args.run_dir:
        sys.exit(run(json.loads(args.config.read_text(encoding='utf-8')),args.run_dir))
    else: parser.error('use --config and --run-dir, or --registry')
