"""Deterministic adaptive search over valid existing methods and mixed candidate sets.

All screening scores are on the same training sample. The holdout must never be
provided to this module. Candidate identities include their frozen mixture.
"""
from itertools import combinations, zip_longest

def candidate_key(item):
    if isinstance(item,dict):
        return (int(item['method']),int(item['block_kib']),tuple(sorted(set(item.get('mixed_ids',[])))))
    if len(item)==2: return (int(item[0]),int(item[1]),())
    return (int(item[0]),int(item[1]),tuple(sorted(set(item[2]))))

def neighbours(block):
    """Explore both finer and coarser block geometry, quantised to 64 KiB."""
    values=[]
    for v in (block//2,block*2,block*3//4,block*5//4):
        v=min(49152,max(64,round(v/64)*64))
        if v!=block and v not in values: values.append(v)
    return values

def propose(ranked, seen, width, allow_mix, mixed_limit):
    """Round-robin across strong candidates, preserving diversity and avoiding repeats."""
    seeds=ranked[:max(4,min(12,width))]
    queues=[]
    for row in seeds:
        rid,block,mix=candidate_key(row)
        queues.append([(rid,b,mix) for b in neighbours(block)])
    if allow_mix:
        # Explicitly test a cross-family portfolio: a method that excels in
        # one data region may rank poorly on the entire screening sample.
        # Stable recipe ranges identify independently probed specialist families.
        families=[set(range(100,106)),set(range(106,109)),{110},set(range(111,115))]
        best_per_family=[]
        for fam in families:
            match=next((row['method'] for row in ranked if row['method'] in fam),None)
            if match is not None:best_per_family.append(match)
        if len(best_per_family)>=2:
            b=seeds[0]['block_kib']
            portfolio=tuple(sorted(best_per_family[:mixed_limit]))
            queues.insert(0,[(-1,b,portfolio)])
        # Restrict to successful methods already trained. Literal remains implicit.
        distinct=list(dict.fromkeys(r['method'] for r in ranked if r['method']>0))[:mixed_limit]
        if len(distinct)>=2:
            pairs=list(combinations(distinct,2))
            b=seeds[0]['block_kib']
            sets=[tuple(sorted(x)) for x in pairs]
            if len(distinct)>2:sets.append(tuple(sorted(distinct)))
            queues.insert(0,[(-1,b,x) for x in sets])
    out=[]
    for batch in zip_longest(*queues,fillvalue=None):
        for item in batch:
            if item is None:continue
            k=candidate_key(item)
            if k in seen or k in out:continue
            out.append(k)
            if len(out)>=width:return out
    return out
