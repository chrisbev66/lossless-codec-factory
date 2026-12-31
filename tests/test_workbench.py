import json, os, pathlib, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1]
WORKER=ROOT/'workbench_worker.py'
SERVER=ROOT/'workbench.py'

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=pathlib.Path(self.tmp.name)
        self.train=self.p/'train.bin'
        self.train.write_bytes((b'Lossless Codec Factory research data, 0001234\n'*2200)+bytes(range(256))*160)
        self.hold=self.p/'hold.bin'
        self.hold.write_bytes((b'Another independent file of numbered entries\n'*1700)+bytes(range(127))*120)
        self.cfg=dict(train=str(self.train),holdout=str(self.hold),advanced=False,methods=[0,1,4,5,7,9],block_kib=[64,128],mode='sampled',objective='size',jobs=1,memory_mib=2048,time_seconds=120,sample_kib=64,gate_kib=128,shortlist=6,finalists=3,mixed=True,mixed_limit=3)
    def tearDown(self): self.tmp.cleanup()
    def run_worker(self,**kwargs):
        cfg=self.cfg|kwargs
        d=self.p/'run';d.mkdir()
        conf=d/'config.json';conf.write_text(json.dumps(cfg))
        result=subprocess.run([sys.executable,str(WORKER),'--config',str(conf),'--run-dir',str(d)],capture_output=True,text=True,timeout=120)
        return result,json.loads((d/'report.json').read_text()),d
    def test_registry(self):
        raw=subprocess.check_output([sys.executable,str(WORKER),'--registry'],text=True)
        items=json.loads(raw);self.assertEqual(len(items),32)
        self.assertIn(11,{t['id'] for t in items})
    def test_sampled_full_holdout_and_mix(self):
        result,r,d=self.run_worker()
        self.assertEqual(result.returncode,0,r)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['phases']['screening']['planned'],12)
        self.assertEqual(r['phases']['gate']['planned'],6)
        self.assertEqual(r['phases']['full_training']['planned'],3)
        self.assertTrue(r['winner']['exact'])
        self.assertTrue(r['holdout']['exact'])
        self.assertEqual(r['winner']['method'],r['holdout']['method'])
        self.assertEqual(r['winner']['block_kib'],r['holdout']['block_kib'])
        self.assertTrue(r['phases']['mixed_training']['rows'][0]['exact'])
        for name,src in [('winner.tt',self.train),('holdout.tt',self.hold)]:
            out=d/(name+'.decoded')
            subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'decode',str(d/name),str(out)],check=True)
            self.assertEqual(out.read_bytes(),src.read_bytes())
    def test_iterative_refinement(self):
        result,r,d=self.run_worker(mode='iterative',methods=[0,1,4,5],block_kib=[64],rounds=3,round_trials=6,mixed=True,mixed_limit=4,shortlist=6,finalists=3)
        self.assertEqual(result.returncode,0,r)
        self.assertEqual(r['status'],'complete')
        self.assertEqual(r['refinement']['completed_rounds'],3)
        rows=[x for k,p in r['phases'].items() if k=='screening' or k.startswith('refinement_') for x in p['rows']]
        keys=[(x['method'],x['block_kib'],tuple(x.get('mixed_ids',[]))) for x in rows]
        self.assertEqual(len(keys),len(set(keys)))
        self.assertGreater(len(keys),4)
        self.assertTrue(any(x['method']==-1 for x in rows))
        self.assertTrue(any(x['block_kib']!=64 for x in rows))
        self.assertEqual(r['winner']['method'],r['holdout']['method'])
        self.assertEqual(r['winner']['mixed_ids'],r['holdout']['mixed_ids'])
        self.assertEqual(r['winner']['block_kib'],r['holdout']['block_kib'])
        for name,src in [('winner.tt',self.train),('holdout.tt',self.hold)]:
            out=d/(name+'.decoded')
            subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'decode',str(d/name),str(out)],check=True)
            self.assertEqual(out.read_bytes(),src.read_bytes())
    def test_refinement_planner(self):
        sys.path.insert(0,str(ROOT))
        from workbench_search import propose,candidate_key
        ranked=[dict(method=r,block_kib=256,mixed_ids=[]) for r in (1,5,7)]
        seen={candidate_key(x) for x in ranked}
        candidates=propose(ranked,seen,12,True,3)
        self.assertEqual(len(candidates),len(set(candidates)))
        self.assertTrue(all(c not in seen and 64<=c[1]<=49152 for c in candidates))
        self.assertTrue(any(c[0]==-1 and len(c[2])>=2 for c in candidates))
        self.assertFalse(any(c[0]==-1 for c in propose(ranked,seen,12,False,3)))
    def test_decode_with_size_constraint(self):
        result,r,d=self.run_worker(mode='full',methods=[0,1],block_kib=[64],objective='decode',min_saving_pct=30,mixed=False)
        self.assertEqual(result.returncode,0,r)
        self.assertTrue(r['winner']['size_constraint_met'])
        self.assertLessEqual(r['winner']['archive_pct'],70)
        rows=r['phases']['full_training']['rows']
        self.assertTrue(any(x['method']==0 and not x['size_constraint_met'] for x in rows))
        self.assertTrue((d/'winner.tt').exists())
    @unittest.skipUnless((ROOT/'engine/bin/json_lanes').is_file(),'specialist helper not built')
    def test_specialist_discovery_and_cli(self):
        raw=lambda start: b''.join((f'{{"category":"c-{j%9}","id":{j},"amount":{j%200}.00,"active":true}}\n'.encode() for j in range(start,start+2600)))
        self.train.write_bytes(raw(0));self.hold.write_bytes(raw(20000))
        reg=json.loads(subprocess.check_output([sys.executable,str(WORKER),'--registry','--advanced','--specialists'],text=True))
        self.assertTrue(set(range(100,106)) <= {x['id'] for x in reg})
        result,r,d=self.run_worker(mode='iterative',methods=[0,9,100,102,105],block_kib=[64],objective='size',min_saving_pct=20,mixed=True,specialists=True,rounds=2,round_trials=6,shortlist=6,finalists=4)
        self.assertEqual(result.returncode,0,r)
        self.assertTrue(r['winner']['size_constraint_met'])
        self.assertTrue(r['holdout']['exact'])
        for name,src in [('winner.tt',self.train),('holdout.tt',self.hold)]:
            out=d/(name+'.decoded')
            subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'--specialists','decode',str(d/name),str(out)],check=True)
            self.assertEqual(out.read_bytes(),src.read_bytes())
        # Exercise the normal CLI discovery wrapper as a separate encode/decode path.
        arc=d/'cli.tt';out=d/'cli.restored';rep=d/'cli.json'
        subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'--specialists','encode',str(self.train),str(arc),'--report',str(rep),'--block-mib','1','--no-grid','--no-catalogue','--jobs','1'],check=True,capture_output=True)
        subprocess.run([sys.executable,str(ROOT/'codec_factory.py'),'--specialists','decode',str(arc),str(out)],check=True)
        self.assertEqual(out.read_bytes(),self.train.read_bytes())
    def test_no_feasible_archive(self):
        result,r,d=self.run_worker(mode='full',methods=[0],block_kib=[64],objective='decode',min_saving_pct=0,mixed=False)
        self.assertEqual(result.returncode,2,r)
        self.assertEqual(r['status'],'no_feasible')
        self.assertNotIn('winner',r)
        self.assertFalse((d/'winner.tt').exists())
        self.assertTrue((d/'best-unconstrained.tt').exists())
        self.assertFalse(r['best_unconstrained']['size_constraint_met'])
    def test_full_and_balanced(self):
        result,r,d=self.run_worker(mode='full',methods=[0,1],block_kib=[64],objective='balanced',mixed=False)
        self.assertEqual(result.returncode,0,r)
        self.assertEqual(r['phases']['full_training']['planned'],2)
        self.assertTrue(r['winner']['exact'])
        self.assertTrue((d/'winner.tt').is_file())
    def test_duplicate_holdout_rejected(self):
        self.hold.write_bytes(self.train.read_bytes())
        result,r,d=self.run_worker()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('same bytes',r['error'])
    def test_errors_not_ranked(self):
        result,r,d=self.run_worker(methods=[99])
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(r['status'],'failed')
    def test_local_web(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        env=os.environ|{'HOME':str(self.p)}
        proc=subprocess.Popen([sys.executable,str(SERVER),'--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        url=f'http://127.0.0.1:{port}'
        try:
            html=None
            for _ in range(40):
                try:
                    html=urllib.request.urlopen(url+'/',timeout=1).read().decode();break
                except OSError:time.sleep(.1)
            self.assertIsNotNone(html)
            token=html.split("const token='",1)[1].split("'",1)[0]
            self.assertIn('Run experiment',html)
            self.assertIn('id="pickTrain"',html)
            self.assertIn('id="pickHoldout"',html)
            with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(url+'/api/status')
            self.assertEqual(e.exception.code,403)
            def api(path,body=None):
                req=urllib.request.Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers={'X-Workbench-Token':token,'Content-Type':'application/json'})
                return json.loads(urllib.request.urlopen(req,timeout=20).read())
            self.assertEqual(len(api('/api/registry')),32)
            api('/api/start',self.cfg|dict(codec_name='Tightwad Test',methods=[0,1],block_kib=[64],mode='full',mixed=False))
            for _ in range(150):
                r=api('/api/status')
                if r['status']!='running':break
                time.sleep(.1)
            self.assertEqual(r['status'],'complete',r)
            self.assertTrue(r['winner']['exact'])
            self.assertTrue(r['holdout']['exact'])
            rid=r['run_id']
            history=api('/api/runs')
            self.assertTrue(any(x['run_id']==rid and x['codec_name']=='Tightwad Test' for x in history))
            self.assertEqual(r['codec_name'],'Tightwad Test')
            recipe=next(x['recipe'] for x in api('/api/library')['recipes'] if x['run_id']==rid)
            self.assertEqual(recipe['codec_name'],'Tightwad Test')
            self.assertEqual(recipe['methods'],[r['winner']['method']])
            self.assertEqual(recipe['block_kib'],r['winner']['block_kib'])
            self.assertTrue(recipe['holdout']['exact'])
            self.assertEqual(json.loads((pathlib.Path(r['run_directory'])/'recipe.json').read_text()),recipe)
            self.assertEqual(api('/api/report?run_id='+rid)['status'],'complete')
            self.assertEqual(len(api('/api/methods')),67)
            self.assertTrue('packages' in api('/api/library'))
            targets=api('/api/targets')
            receipt=api('/api/export',dict(run_id=rid,target=targets['host'],workers=2,tuning='portable',verify_holdout=True))
            self.assertTrue(receipt['validation']['independent_holdout']['exact'])
            self.assertTrue(receipt['filename'].startswith('codec-Tightwad-Test-'))
            self.assertEqual(receipt['profile']['codec_name'],'Tightwad Test')
            builds=next(x['builds'] for x in api('/api/library')['recipes'] if x['run_id']==rid)
            self.assertTrue(any(x['filename']==receipt['filename'] for x in builds))
            req=urllib.request.Request(url+'/api/download?kind=export&id='+rid+'&filename='+receipt['filename'],headers={'X-Workbench-Token':token})
            blob=urllib.request.urlopen(req,timeout=20).read()
            self.assertEqual(len(blob),receipt['bytes'])
            self.assertTrue(blob.startswith(b'PK'))
            import io, zipfile
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                self.assertEqual(json.loads(z.read('profile.json'))['codec_name'],'Tightwad Test')
                self.assertIn(b'Tightwad Test frozen codec package',z.read('README.md'))
            with self.assertRaises(urllib.error.HTTPError) as bad:
                api('/api/start',self.cfg|dict(codec_name='../bad'))
            self.assertEqual(bad.exception.code,400)
            # Stop a separate run with a sufficiently slow search.
            api('/api/start',self.cfg|dict(methods=list(range(12)),block_kib=[64,128,256],mode='full'))
            r=api('/api/stop',{})
            self.assertEqual(r['status'],'stopped')
        finally:
            proc.terminate()
            proc.wait(timeout=5)
if __name__=='__main__':unittest.main()
