"""Optional, byte-exact specialist ingredients from the preserved research archive.

Registration is explicit and requires locally compiled helper. IDs are immutable
within this release. Intended for trusted-data experiments, not hostile archives.
"""
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parent
BIN = ROOT / 'engine/bin/json_lanes'
RECIPES = {
    100: (1, 3), 101: (1, 9), 102: (1, 19),
    103: (2, 3), 104: (2, 9), 105: (2, 19),
}
NAMES = {rid: f"Structured JSON {'type' if mode == 1 else 'key'} lanes / Zstd{level}"
         for rid, (mode, level) in RECIPES.items()}
KEY = re.compile(rb'"(?:[^"\\]|\\.){1,128}"\s*:')

def available():
    return BIN.is_file()

def probe(raw):
    """Heuristic, never a correctness assumption. Accept JSON-like block fragments."""
    if len(raw) < 64: return False
    sample = raw[:65536]
    return (b'\x00' not in sample and len(KEY.findall(sample)) >= 3
            and b'{' in sample and (b'}' in sample or b',' in sample))

def install(engine):
    """Register actual recipes on an existing base or advanced engine module.
    Each recipe is tried only on JSON-looking blocks; nonmatches use literal fallback
    in TSD1. A reader must have this helper to restore archives that actually use it.
    """
    if getattr(engine, '_specialist_json_installed', False):
        return engine
    if not available():
        raise RuntimeError('Build optional specialist helper (python3 build_specialists.py)')
    if set(RECIPES) & set(engine.R):
        raise RuntimeError('Specialist recipe ID collision')
    original = engine.Work
    previous_discover = engine.discover
    class Work(original):
        def encode(self, raw, rid):
            if rid not in RECIPES: return super().encode(raw, rid)
            if not probe(raw): return raw # outer archive records literal, not specialist id
            src, arc = self.w/'sp-input', self.w/'sp-archive'
            src.write_bytes(raw)
            mode, level = RECIPES[rid]
            block_mib = max(1, (len(raw)+(1<<20)-1)//(1<<20))
            subprocess.run([str(BIN),'encode',str(src),str(arc),str(mode),str(level),str(block_mib)],
                           check=True, capture_output=True)
            return arc.read_bytes()
        def decode(self, payload, rid, n):
            if rid not in RECIPES: return super().decode(payload, rid, n)
            if len(payload) < 17 or payload[:4] != b'MJA1' or struct.unpack_from('<Q',payload,4)[0] != n:
                raise ValueError('Invalid specialist JSON archive header')
            arc, out = self.w/'sp-archive',self.w/'sp-output'
            arc.write_bytes(payload)
            subprocess.run([str(BIN),'decode',str(arc),str(out)],check=True,capture_output=True)
            raw=out.read_bytes()
            if len(raw)!=n: raise ValueError('Specialist restore length mismatch')
            return raw
    engine.Work = Work
    def discover(raw, args):
        # Do not feed our gated IDs through the old base enumeration, and
        # restore registry after advanced layers clear/update their own IDs.
        for rid in RECIPES: engine.R.pop(rid,None)
        try:
            prior, trace = previous_discover(raw,args)
        finally:
            engine.R.update(NAMES)
        best, selected = prior,trace['selected']
        rows=[]
        if probe(raw):
            for rid in RECIPES:
                try:
                    payload,row=engine.trial(raw,rid) # trial invokes inverse and byte comparison
                    rows.append(row)
                    if len(payload)<len(best):best,selected=payload,rid
                except Exception as exc:
                    rows.append({'id':rid,'name':NAMES[rid],'exact':False,'error':type(exc).__name__})
        return best,dict(selected=selected,mode='specialist-discovery',
                         prior=trace,specialist_trials=rows)
    engine.discover=discover
    engine.R.update(NAMES)
    engine._specialist_json_installed = True
    return engine


if __name__=='__main__':
    import sys
    import workbench_worker
    args=sys.argv[1:]
    advanced=bool(args and args[0]=='--advanced')
    if advanced:args=args[1:]
    engine=install(workbench_worker.load_engine(advanced))
    sys.argv=[sys.argv[0],*args]
    engine.main()