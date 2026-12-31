#!/usr/bin/env python3
"""Loopback-only, dependency-free web UI for the Lossless Codec Factory local workbench."""
from __future__ import annotations
import argparse, json, os, pathlib, re, secrets, signal, shutil, subprocess, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from workbench_worker import validate, write_report, codec_name, codec_slug, saved_recipe
from codec_export import LIBRARY, TARGETS, native_host, make_profile, package, digest

ROOT=pathlib.Path(__file__).resolve().parent
RUN_ROOT=pathlib.Path.home()/'.lossless-codec-factory'/'runs'
WORKER=ROOT/'workbench_worker.py'
UI=ROOT/'workbench.html'
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.Lock()
PICK_LOCK=threading.Lock()
CURRENT=None
CACHE={}

def get_registry(advanced=False,specialists=False):
    key=(bool(advanced),bool(specialists))
    if key not in CACHE:
        if advanced:
            missing=[p for p in (
                ROOT/'engine/st-s-ppmd-high-candidate/ppmd-high',
                ROOT/'engine/ultra-p8-64/bin/coreencode',
                ROOT/'engine/ultra-p8-64/bin/coredecode_parallel',
                ROOT/'engine/ultra-p8-64/bin/fast_whole',
                ROOT/'engine/ultra-p8-64/bin/fast_parallel') if not p.is_file()]
            if missing: raise ValueError('Advanced helpers not built. See INSTALL.md.')
        args=[sys.executable,str(WORKER),'--registry']+(['--advanced'] if advanced else [])+(['--specialists'] if specialists else [])
        proc=subprocess.run(args,capture_output=True,text=True,timeout=20)
        if proc.returncode: raise ValueError('Cannot load engine registry: '+proc.stderr.strip()[-400:])
        CACHE[key]=json.loads(proc.stdout)
    return CACHE[key]

def choose_file():
    """Pick an existing file with the local desktop, not a browser upload."""
    if not PICK_LOCK.acquire(blocking=False):
        raise ValueError('A file picker is already open.')
    try:
        windows=pathlib.Path('/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe')
        if windows.is_file():
            script=r"""
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$owner=New-Object System.Windows.Forms.Form
$owner.TopMost=$true
$owner.ShowInTaskbar=$false
$owner.Opacity=0
$owner.Width=1
$owner.Height=1
$owner.StartPosition='CenterScreen'
$owner.Show()
$dialog=New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title='Choose a Lossless Codec Factory input file'
$dialog.Filter='All files (*.*)|*.*'
$dialog.CheckFileExists=$true
$dialog.Multiselect=$false
$dialog.InitialDirectory=[Environment]::GetFolderPath('MyDocuments')
try { if($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK){[Console]::WriteLine($dialog.FileName)} }
finally { $dialog.Dispose(); $owner.Close(); $owner.Dispose() }
"""
            result=subprocess.run([str(windows),'-NoProfile','-STA','-Command',script],capture_output=True,encoding='utf-8',timeout=300)
        else:
            script="import tkinter as t; from tkinter import filedialog; root=t.Tk(); root.withdraw(); print(filedialog.askopenfilename(title='Choose a Lossless Codec Factory input file')); root.destroy()"
            result=subprocess.run([sys.executable,'-c',script],capture_output=True,text=True,timeout=300)
        if result.returncode:
            raise ValueError('Local picker unavailable; paste the file path instead. '+result.stderr.strip()[-180:])
        return result.stdout.strip()
    finally:
        PICK_LOCK.release()
def group_rss(pgid):
    """Sample process-group RSS; intentionally conservative with shared pages."""
    kb=0
    for p in pathlib.Path('/proc').iterdir():
        if not p.name.isdigit(): continue
        try:
            stat=(p/'stat').read_text()
            tail=stat[stat.rindex(')')+2:].split()
            if int(tail[2])==pgid:
                kb+=int(tail[21])*os.sysconf('SC_PAGE_SIZE')//1024
        except (OSError,ValueError,IndexError): continue
    return kb/1024

def terminate(job,reason):
    if job['process'].poll() is None:
        job['stop_reason']=reason
        try: os.killpg(job['process'].pid,signal.SIGKILL)
        except ProcessLookupError: pass

def watch(job):
    proc=job['process']; cfg=job['config']
    while proc.poll() is None:
        mem=group_rss(proc.pid)
        job['peak_mib']=max(job['peak_mib'],mem)
        if time.monotonic()-job['started']>=cfg['time_seconds']:
            terminate(job,'Wall-time budget exceeded')
        elif mem>cfg['memory_mib']:
            terminate(job,'Sampled aggregate RSS budget exceeded')
        time.sleep(.25)
    proc.wait()
    if job['stop_reason']:
        # Remove only generated scratch subdirectories inside this run.
        for child in job['dir'].glob('scratch-*'):
            if child.is_dir() and not child.is_symlink() and child.resolve().parent == job['dir'].resolve():
                shutil.rmtree(child)
        path=job['dir']/'report.json'
        try: report=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError): report={'phases':{}}
        report.update(status='stopped',error=job['stop_reason'],runtime_seconds=time.monotonic()-job['started'])
        write_report(path,report)
    job['done']=True

def start(cfg):
    global CURRENT
    if EXPORT_LOCK.locked():raise ValueError('Wait until the codec export finishes.')
    advanced=bool(cfg.get('advanced'))
    specialists=bool(cfg.get('specialists'))
    reg=get_registry(advanced,specialists)
    cfg=validate(cfg,{x['id'] for x in reg})
    cfg['advanced']=advanced
    cfg['specialists']=specialists
    with LOCK:
        if EXPORT_LOCK.locked():raise ValueError('Wait until the codec export finishes.')
        if CURRENT and CURRENT['process'].poll() is None: raise ValueError('A run is already active. Stop it first.')
        run_dir=RUN_ROOT/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
        run_dir.mkdir(parents=True,mode=0o700)
        conf=run_dir/'config.json';conf.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
        with (run_dir/'worker.log').open('wb') as log:
            proc=subprocess.Popen([sys.executable,str(WORKER),'--config',str(conf),'--run-dir',str(run_dir)],
                                  stdout=log,stderr=subprocess.STDOUT,start_new_session=True,cwd=run_dir)
        CURRENT={'process':proc,'config':cfg,'dir':run_dir,'started':time.monotonic(),'peak_mib':0,'done':False,'stop_reason':None}
        threading.Thread(target=watch,args=(CURRENT,),daemon=True).start()
        return status()

def status():
    if not CURRENT: return {'status':'idle'}
    job=CURRENT
    try: report=json.loads((job['dir']/'report.json').read_text(encoding='utf-8'))
    except (FileNotFoundError,json.JSONDecodeError): report={'status':'running','phases':{}}
    if job['process'].poll() is not None: job['done']=True
    elif report.get('status') in ('complete','failed','no_feasible'): report['status']='running'
    report['run_directory']=str(job['dir'])
    report['run_id']=job['dir'].name
    report['codec_name']=job['config'].get('codec_name','Lossless Codec Factory experiment')
    report['peak_sampled_rss_mib']=round(job['peak_mib'],1)
    report['elapsed_seconds']=round(time.monotonic()-job['started'],1) if not job['done'] else report.get('runtime_seconds')
    if job['stop_reason']:
        report['status']='stopped';report['error']=job['stop_reason']
    elif job['done'] and report.get('status')=='running':
        report['status']='failed';report['error']='Worker exited before completion; see worker.log.'
    return report

# Local package/catalogue endpoints. No path supplied by the browser is ever
# served directly; only a validated run ID or fixed library manifest entry.
RUN_ID=re.compile(r'^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$')
EXPORT_NAME=re.compile(r'^codec-(?:[A-Za-z0-9_-]{1,100}-)?[0-9a-f]{12}\.zip$')
EXPORT_LOCK=threading.Lock()

def run_path(key):
    if not isinstance(key,str) or not RUN_ID.fullmatch(key):raise ValueError('Invalid run ID')
    d=(RUN_ROOT/key).resolve()
    if d.parent!=RUN_ROOT.resolve() or not d.is_dir():raise ValueError('Run not found')
    return d

def read_run(key):
    d=run_path(key);r=json.loads((d/'report.json').read_text(encoding='utf-8'))
    r.update(run_id=key,run_directory=str(d),codec_name=r.get('configuration',{}).get('codec_name','Lossless Codec Factory experiment'))
    return r

def recent_runs():
    if not RUN_ROOT.is_dir():return []
    out=[]
    for p in sorted(RUN_ROOT.iterdir(),key=lambda x:x.name,reverse=True)[:100]:
        if not RUN_ID.fullmatch(p.name):continue
        try:
            r=read_run(p.name);w=r.get('winner',{})
            out.append(dict(run_id=p.name,status=r.get('status'),created_at=r.get('created_at'),
                            codec_name=r['codec_name'],name=w.get('name'),archive_bytes=w.get('archive_bytes')))
        except (OSError,ValueError):continue
        if len(out)>=30:break
    return out

def personal_recipes():
    out=[]
    if not RUN_ROOT.is_dir():return out
    for p in sorted(RUN_ROOT.iterdir(),key=lambda d:d.name,reverse=True):
        if not RUN_ID.fullmatch(p.name):continue
        try:
            report=read_run(p.name)
            recipe=saved_recipe(report)
            if not recipe:continue
            builds=[]
            for receipt_path in sorted((p/'exports').glob('codec-*.json'),reverse=True):
                try:
                    r=json.loads(receipt_path.read_text(encoding='utf-8'))
                    filename=r['filename']
                    if not EXPORT_NAME.fullmatch(filename) or not (p/'exports'/filename).is_file():continue
                    builds.append(dict(filename=filename,bytes=r['bytes'],target=r['profile']['target_label'],tuning=r['profile']['tuning'],workers=r['profile']['workers'],validation=r['validation']['target_status']))
                except (OSError,ValueError,KeyError,TypeError):continue
            out.append(dict(run_id=p.name,recipe=recipe,builds=builds))
        except (OSError,ValueError,KeyError,TypeError):continue
    return out

def library():
    mf=LIBRARY/'library.json'
    packages=json.loads(mf.read_text(encoding='utf-8')) if mf.is_file() else []
    cat=ROOT/'specialist_catalog.json'
    history=json.loads(cat.read_text(encoding='utf-8')) if cat.is_file() else []
    return dict(packages=packages,historical=history,recipes=personal_recipes())

def export_run(request):
    if not EXPORT_LOCK.acquire(blocking=False):raise ValueError('Another codec export is already running.')
    try:
        if CURRENT and CURRENT['process'].poll() is None:raise ValueError('Wait for the active experiment to finish before exporting.')
        key=request['run_id'];r=read_run(key);winner=r.get('winner')
        if r.get('status')!='complete' or not winner or not winner.get('exact'):
            raise ValueError('Complete an exact qualifying experiment before exporting.')
        name=codec_name(r['codec_name'])
        profile=make_profile(winner,request['target'],int(request.get('workers',1)),request.get('tuning','portable'),name)
        h=r.get('holdout');source=None;expected_archive=None
        if request.get('verify_holdout') and h:
            source=pathlib.Path(r['configuration']['holdout'])
            if not source.is_file() or digest(source)!=r['holdout_sha256']:raise ValueError('Original holdout is missing or changed; disable recheck or rerun validation.')
            expected_archive=h.get('archive_sha256')
        dest=run_path(key)/'exports'/('codec-'+codec_slug(name)+'-'+profile['target']+'-'+profile['tuning']+'-'+uuid.uuid4().hex[:12]+'.zip')
        receipt=package(dest,profile,source,expected_archive)
        receipt['run_id']=key
        (dest.with_suffix('.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8')
        return receipt
    finally:EXPORT_LOCK.release()

def download_path(kind,key,filename=None):
    if kind=='library':
        item=next((x for x in library()['packages'] if x['id']==key and x.get('status')=='ready'),None)
        if not item:raise ValueError('Package not found')
        path=(LIBRARY/item['filename']).resolve()
        if path.parent!=LIBRARY.resolve() or not path.is_file() or digest(path)!=item['sha256']:raise ValueError('Library archive missing or checksum mismatch')
        return path
    if kind=='export':
        if not filename or not EXPORT_NAME.fullmatch(filename):raise ValueError('Invalid export filename')
        exports=run_path(key)/'exports';path=(exports/filename).resolve()
        if path.parent!=exports.resolve() or not path.is_file():raise ValueError('Export not found')
        rec=json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
        if digest(path)!=rec['sha256']:raise ValueError('Export checksum mismatch')
        return path
    raise ValueError('Unknown package class')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,data,code=200,ctype='application/json; charset=utf-8'):
        body=json.dumps(data,ensure_ascii=False).encode() if ctype.startswith('application/json') else data.encode()
        self.send_response(code);self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
        self.end_headers();self.wfile.write(body)
    def authorized_host(self):
        return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
    def authorized(self):
        return self.authorized_host() and secrets.compare_digest(self.headers.get('X-Workbench-Token',''),TOKEN)
    def send_zip(self,path):
        self.send_response(200)
        self.send_header('Content-Type','application/zip')
        self.send_header('Content-Disposition',f'attachment; filename="{path.name}"')
        self.send_header('Content-Length',str(path.stat().st_size))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        with path.open('rb') as src:shutil.copyfileobj(src,self.wfile)
    def do_GET(self):
        u=urlsplit(self.path)
        if not self.authorized_host(): return self.reply({'error':'Local host only'},403)
        if u.path=='/':
            return self.reply(UI.read_text(encoding='utf-8').replace('__TOKEN__',TOKEN),ctype='text/html; charset=utf-8')
        if not self.authorized(): return self.reply({'error':'Invalid session'},403)
        try:
            if u.path=='/api/registry':
                q=parse_qs(u.query)
                return self.reply(get_registry(q.get('advanced')==['1'],q.get('specialists')==['1']))
            if u.path=='/api/status': return self.reply(status())
            q=parse_qs(u.query)
            if u.path=='/api/runs':return self.reply(recent_runs())
            if u.path=='/api/report':return self.reply(read_run(q.get('run_id',[''])[0]))
            if u.path=='/api/library':return self.reply(library())
            if u.path=='/api/targets':return self.reply({'targets':TARGETS,'host':native_host()})
            if u.path=='/api/methods':
                p=ROOT/'method_library.json'
                return self.reply(json.loads(p.read_text(encoding='utf-8')) if p.is_file() else [])
            if u.path=='/api/download':
                path=download_path(q.get('kind',[''])[0],q.get('id',[''])[0],q.get('filename',[''])[0])
                return self.send_zip(path)
            self.reply({'error':'Not found'},404)
        except Exception as e: self.reply({'error':str(e)},400)
    def do_POST(self):
        if not self.authorized(): return self.reply({'error':'Invalid session'},403)
        try:
            if self.path=='/api/start':
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=65536: raise ValueError('Invalid request length')
                cfg=json.loads(self.rfile.read(n))
                self.reply(start(cfg))
            elif self.path=='/api/export':
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=8192:raise ValueError('Invalid export request')
                self.reply(export_run(json.loads(self.rfile.read(n))))
            elif self.path=='/api/pick':
                self.reply({'path':choose_file()})
            elif self.path=='/api/stop':
                if CURRENT: terminate(CURRENT,'Stopped by user')
                self.reply(status())
            else: self.reply({'error':'Not found'},404)
        except Exception as e: self.reply({'error':str(e)},400)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8876);args=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print(f'Lossless Codec Factory Workbench: http://127.0.0.1:{server.server_port}/',flush=True)
    print('Local trusted-file experiments only. Ctrl+C stops the server.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        if CURRENT and not CURRENT['done']: terminate(CURRENT,'Server stopped')
        server.server_close()
if __name__=='__main__':main()
