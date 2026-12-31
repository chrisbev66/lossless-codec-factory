import json,pathlib,tempfile,subprocess,sys,time
root=pathlib.Path.cwd()
p=pathlib.Path(tempfile.mkdtemp(prefix="lossless-codec-factory-all-methods-"))
train=p/'training.bin'; hold=p/'holdout.bin'
train.write_bytes((b'Benchmark entry 1234567890; local reversible numeric structure.\n'*1300)+bytes(range(256))*64)
hold.write_bytes(b'New independently chosen record 09087654321.\n'*1000+bytes(range(251))*20)
reg=json.loads(subprocess.check_output([sys.executable,str(root/'workbench_worker.py'),'--registry','--advanced'],text=True))
d=p/'result';d.mkdir()
cfg=dict(train=str(train),holdout=str(hold),advanced=True,methods=[r['id'] for r in reg],block_kib=[64],mode='full',objective='size',jobs=2,memory_mib=8192,time_seconds=300,sample_kib=64,gate_kib=128,shortlist=8,finalists=4,mixed=True,mixed_limit=4)
(d/'config.json').write_text(json.dumps(cfg))
res=subprocess.run([sys.executable,str(root/'workbench_worker.py'),'--config',str(d/'config.json'),'--run-dir',str(d)],timeout=300)
r=json.loads((d/'report.json').read_text()); rows=r.get('phases',{}).get('full_training',{}).get('rows',[])
print(json.dumps(dict(status=r['status'], methods=len(reg),exact=sum(x.get('exact',False) for x in rows),failures=[x for x in rows if not x.get('exact')],winner=r.get('winner'),holdout=r.get('holdout'),mixed=r.get('phases',{}).get('mixed_training'),runtime=r.get('runtime_seconds'),path=str(d)),indent=2))
if res.returncode:sys.exit(res.returncode)
for name,src in [('winner.tt',train),('holdout.tt',hold)]:
 out=p/(name+'.decoded');subprocess.run([sys.executable,str(root/'codec_factory.py'),'--advanced','decode',str(d/name),str(out)],check=True);assert out.read_bytes()==src.read_bytes()
print('Independent CLI restores exact')
