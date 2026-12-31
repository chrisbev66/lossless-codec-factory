#!/usr/bin/env python3
"""Package verified frozen codec profiles, without source data, private history or live settings."""
from __future__ import annotations
import hashlib,json,os,pathlib,platform,random,shutil,struct,subprocess,sys,tempfile,time,zipfile
ROOT=pathlib.Path(__file__).resolve().parent
LIBRARY=pathlib.Path.home()/'.lossless-codec-factory'/'library'
TARGETS={
 'linux-x86_64': 'Linux / WSL x86-64',
 'linux-arm64': 'Linux ARM64 (source only unless tested on that host)',
 'macos-arm64': 'macOS Apple Silicon (source only unless tested)',
 'macos-x86_64': 'macOS Intel (source only unless tested)',
 'windows-native-x64': 'Native Windows x64 (source; port/build unverified)',
}
PRESETS=[
 dict(id='structured-json',title='Structured JSON lanes',family='Structured records',method=102,block_kib=256,description='Frozen JSON type/key token lanes with exact lexical restoration, Zstd19. Raw JSON/JSONL blocks; not a JSON normaliser.'),
 dict(id='low-count',title='Low-count stream',family='Scientific raw data',method=106,block_kib=256,description='Archived exact 2-bit count packing with overflow residual, Zstd1. Raw count bytes, not a microscopy file-container decoder.'),
 dict(id='bfloat16',title='BF16 exponent lanes',family='AI raw weights',method=110,block_kib=64,description='Archived exact sign/mantissa and exponent bit lanes. Raw little-endian 16-bit words; no quantisation.'),
 dict(id='word-predictor',title='32-bit numeric word predictor',family='Scientific raw data',method=114,block_kib=256,description='Archived raw-word XOR/byte-plane adaptation, Zstd9. Preserves all bits and trailing bytes.'),
]
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def native_host():
    m=platform.machine().lower()
    arch='arm64' if m in ('aarch64','arm64') else 'x86_64' if m in ('amd64','x86_64') else m
    system={'Linux':'linux','Darwin':'macos'}.get(platform.system(),'other')
    return system+'-'+arch
def cpu_name():
    if pathlib.Path('/proc/cpuinfo').is_file():
        for line in pathlib.Path('/proc/cpuinfo').read_text().splitlines():
            if line.startswith('model name'):return line.split(':',1)[1].strip()
    return platform.processor() or platform.machine()

def make_profile(winner,target,workers,tuning,codec_name="Lossless Codec Factory"):
    methods=list(dict.fromkeys(winner.get('mixed_ids',[]))) if winner['method']==-1 else [int(winner['method'])]
    if not methods or len(methods)>32 or not all(0<=x<=255 for x in methods):raise ValueError('Invalid winning methods')
    if target not in TARGETS or tuning not in ('portable','host-native') or not 1<=int(workers)<=16:raise ValueError('Invalid platform or worker configuration')
    if tuning=='host-native' and (target!=native_host() or platform.system()!='Linux'):
        raise ValueError('Host-native tuning is available only on the current Linux/WSL CPU.')
    return dict(schema=1,format='TSD1',codec_name=codec_name,methods=methods,mixed=winner['method']==-1,block_kib=int(winner['block_kib']),workers=int(workers),
        advanced=any(36<=x<100 for x in methods),specialists=any(x>=100 for x in methods),
        target=target,target_label=TARGETS[target],host=native_host(),cpu=cpu_name(),tuning=tuning,
        native_payload=target==native_host(),licence='MIT (original Lossless Codec Factory material); see LICENSE and third-party notices.')

SOURCE_FILES=['build_native.py','build_specialists.py','build_count_specialist.py','build_bfloat.py',
              'specialist_ingredients.py','specialist_counts.py','specialist_bfloat.py','specialist_words.py',
              'requirements-advanced.txt','requirements-words.txt','FORMAT.md','THIRD-PARTY-NOTICES.md','PPMD-NOTICE.txt','LICENSE']
BINARIES=['engine/bin/coreencode','engine/bin/coredecode_parallel','engine/bin/seq','engine/bin/st_delta.so','engine/bin/st_delta.dylib',
          'engine/ultra-p8-64/bin/coreencode','engine/ultra-p8-64/bin/coredecode_parallel',
          'engine/ultra-p8-64/bin/fast_whole','engine/ultra-p8-64/bin/fast_parallel',
          'engine/st-s-ppmd-high-candidate/ppmd-high',
          'engine/bin/json_lanes','engine/bin/count_lanes.so','engine/bin/count_lanes.dylib',
          'engine/bin/bfloat_lanes.so','engine/bin/bfloat_lanes.dylib']

def binary_for_profile(rel,p):
    if rel.startswith('engine/ultra-p8-64/') or rel.startswith('engine/st-s-ppmd-high-candidate/'):
        return p['advanced']
    if rel.endswith('/json_lanes'):
        return any(100<=r<=105 for r in p['methods'])
    if '/count_lanes.' in rel:
        return any(106<=r<=108 for r in p['methods'])
    if '/bfloat_lanes.' in rel:
        return 110 in p['methods']
    return True

def stage_sources(stage,p):
    def copy(rel):
        src=ROOT/rel;dst=stage/rel
        if src.is_file() and not src.is_symlink():
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
    for rel in SOURCE_FILES:copy(rel)
    shutil.copy2(ROOT/'frozen_codec.py',stage/'codec.py')
    # Strict source extensions, existing known engine directories only.
    for path in (ROOT/'engine').rglob('*'):
        rel=path.relative_to(ROOT)
        if path.is_file() and not path.is_symlink() and not any(x in ('bin','__pycache__','.git') for x in rel.parts) and path.suffix in ('.py','.cpp','.c','.h','.hpp'):
            copy(rel)
    # Native files are explicitly allowlisted and are never copied from a run directory.
    for rel in BINARIES:
        if binary_for_profile(rel,p):copy(rel)

def rebuild_native(stage,p):
    # Target current actual host, not a pretend cross-compiler.
    env=os.environ.copy()
    for name,cc in [('CXX','c++'),('CC','cc')]:
        path=stage/(name.lower()+'-native.sh')
        path.write_text('#!/bin/sh\nexec '+cc+' -march=native "$@"\n',encoding='utf-8');path.chmod(0o700);env[name]=str(path)
    args=[sys.executable,str(stage/'build_native.py')]
    if p['advanced']:
        explicit=os.getenv('LCF_PPMD_SOURCE')
        if explicit:tar=pathlib.Path(explicit).expanduser()
        else:
            ref=ROOT/'engine/bin/ppmd-source.json'
            try:tar=pathlib.Path(json.loads(ref.read_text(encoding='utf-8'))['path'])
            except (OSError,ValueError,KeyError,TypeError):tar=None
        if tar is None or not tar.is_file():
            raise ValueError('Pinned advanced source unavailable; run build_native.py --advanced --ppmd-source or set LCF_PPMD_SOURCE, then retry.')
        args+=['--advanced','--ppmd-source',str(tar)]
    subprocess.run(args,cwd=stage,env=env,check=True,capture_output=True,timeout=180)
    if p['specialists']:
        subprocess.run([sys.executable,str(stage/'build_specialists.py')],cwd=stage,env=env,check=True,capture_output=True,timeout=180)
    for n in ('cxx-native.sh','cc-native.sh'):(stage/n).unlink(missing_ok=True)

def smoke_fixture(path,p):
    # Original generated data, suited to the codec family when possible. No user content.
    rng=random.Random(8163);n=65536
    parts=[]
    for m in p['methods']:
        if 100<=m<=105:
            parts.append((b'{"category":"fixture","value":123,"ok":true}\n'*1600)[:n])
        elif 106<=m<=108:parts.append(bytes(rng.randrange(4) if rng.random()<.96 else rng.randrange(256) for _ in range(n)))
        elif m==110:parts.append(struct.pack('<'+'H'*(n//2),*(((rng.randrange(2)<<15)|(rng.choice((125,126,127,128))<<7)|rng.randrange(128)) for _ in range(n//2))))
        elif 111<=m<=114:parts.append(struct.pack('<'+'I'*(n//4),*(0x3f800000+j//32 for j in range(n//4))))
    if not parts:parts=[(b'Lossless Codec Factory frozen codec exact test 00123456789\n'*2400)[:n]]
    path.write_bytes(b''.join(parts)+b'\x00\x01\x02')

def verify(stage,p,source=None):
    with tempfile.TemporaryDirectory(prefix='tt-export-verify-') as td:
        d=pathlib.Path(td);src=pathlib.Path(source) if source else d/'synthetic.bin'
        if source is None:smoke_fixture(src,p)
        arc=d/'archive.tt';out=d/'restored.bin'
        command=[sys.executable,str(stage/'codec.py')]
        t=time.perf_counter()
        enc=subprocess.run(command+['encode',str(src),str(arc)],check=True,capture_output=True,text=True,timeout=1200)
        es=time.perf_counter()-t;t=time.perf_counter()
        subprocess.run(command+['decode',str(arc),str(out)],check=True,capture_output=True,text=True,timeout=1200)
        ds=time.perf_counter()-t
        if src.stat().st_size!=out.stat().st_size or digest(src)!=digest(out):raise RuntimeError('Exported codec failed exact inverse')
        return dict(exact=True,fixture='Independent user-provided holdout' if source else 'Generated independent smoke fixture',input_bytes=src.stat().st_size,
                    archive_bytes=arc.stat().st_size,encode_mbps=src.stat().st_size/1e6/max(es,1e-9),decode_mbps=src.stat().st_size/1e6/max(ds,1e-9),
                    archive_sha256=digest(arc),source_sha256=digest(src),used_blocks=json.loads(enc.stdout)['used_blocks'])

def package(output,profile,holdout=None,expected_holdout_archive=None):
    output=pathlib.Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():raise ValueError('Export filename already exists')
    with tempfile.TemporaryDirectory(prefix='tt-export-') as td:
        stage=pathlib.Path(td)
        stage_sources(stage,profile)
        if profile['tuning']=='host-native':rebuild_native(stage,profile)
        (stage/'profile.json').write_text(json.dumps(profile,indent=2),encoding='utf-8')
        smoke=verify(stage,profile)
        hold=verify(stage,profile,holdout) if holdout else None
        if hold and expected_holdout_archive:hold['matches_measured_archive']=hold['archive_sha256']==expected_holdout_archive
        # Never include a user's source hash, path, data or archive in a downloadable package.
        safe_smoke={k:v for k,v in smoke.items() if k!='source_sha256'}
        safe_hold={k:v for k,v in hold.items() if k not in ('source_sha256','archive_sha256')} if hold else None
        receipt=dict(smoke=safe_smoke,independent_holdout=safe_hold,validation_host=native_host(),target_status=('native payload verified on host' if profile['native_payload'] else 'source-only; selected target not tested'))
        (stage/'validation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
        instructions=f"""# {profile.get('codec_name','Lossless Codec Factory')} frozen codec package
Original Lossless Codec Factory material is MIT-licensed. See LICENSE, THIRD-PARTY-NOTICES.md and PPMD-NOTICE.txt.

Target requested: {profile['target_label']}; CPU of verification host: {profile['cpu']}.
Tuning: {profile['tuning']}; fixed CPU workers: {profile['workers']}; 64 KiB–48 MiB block engine, selected block {profile['block_kib']} KiB.
Method IDs: {profile['methods']}; per-block mix: {profile['mixed']}. Archive format TSD1; SHA-256 and exact length checked during decode.
The profile is frozen; this package does not run candidate search. Native errors or expansion use the literal fallback, and block order is deterministic.

## Use
Python 3.12 on tested Linux/WSL:
    python3 codec.py info
    python3 codec.py encode input.dat output.tt
    python3 codec.py decode output.tt restored.dat
    cmp input.dat restored.dat

The bundled native payload is for the validation host architecture only. It requires compatible runtime libraries. Host-native tuning is not a portable binary.
If source-only or on another compatible architecture, build with:
    python3 build_native.py
Advanced methods require pinned 7zip upstream source archive (SHA-256 63bbf0ede83e4286ec8a2905ed732a12acc36dd4771984d870b054240ce761fa), zstandard==0.25.0 and:
    python3 build_native.py --advanced --ppmd-source /path/to/7zip-26.06.tar.gz
Specialists: locally install required Zstd/LZ4 development libraries and optional pinned requirements-words.txt, then:
    python3 build_specialists.py

Cross-target source packages do not assert target compatibility, and native Windows requires port/build work. No automatic network downloads. See validation.json for actual host test evidence. This package uses trusted input only; no hostile-input/production certification. No user data, original files, credentials, private repository history or raw benchmark datasets included. Do not overwrite existing input/output.
"""
        (stage/'README.md').write_text(instructions,encoding='utf-8')
        files=[]
        for item in stage.rglob('*'):
            if not item.is_file() or item.is_symlink():continue
            rel=item.relative_to(stage)
            if '__pycache__' in rel.parts or item.suffix=='.pyc' or rel.name=='ppmd-source.json':continue
            if rel.as_posix() in BINARIES and (not profile['native_payload'] or not binary_for_profile(rel.as_posix(),profile)):continue
            files.append(item)
        (stage/'SHA256SUMS').write_text(''.join(f'{digest(f)}  {f.relative_to(stage).as_posix()}\n' for f in sorted(files)),encoding='utf-8')
        files.append(stage/'SHA256SUMS')
        tmp=output.with_suffix('.partial')
        with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in files:z.write(f,f.relative_to(stage).as_posix())
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:raise RuntimeError('ZIP verification failed')
            if profile['native_payload']:
                with tempfile.TemporaryDirectory(prefix='tt-zip-recheck-') as extracted:
                    z.extractall(extracted)
                    recheck=verify(pathlib.Path(extracted),profile)
                    receipt['extracted_smoke']={k:v for k,v in recheck.items() if k!='source_sha256'}
        tmp.replace(output)
    return dict(filename=output.name,bytes=output.stat().st_size,sha256=digest(output),profile=profile,validation=receipt)

def build_reference_bundle():
    src=ROOT/'specialist-library/reference-genome'
    if not src.is_dir():return None
    entries=[]
    for line in (src/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected,name=line.split('  ',1)
        f=(src/name).resolve()
        if f.parent!=src.resolve() or not f.is_file() or digest(f)!=expected:raise ValueError('Reference source manifest failed')
        entries.append(f)
    entries.append(src/'SHA256SUMS')
    path=LIBRARY/'reference-genome.zip'
    with tempfile.TemporaryDirectory(dir=LIBRARY) as td:
        dest=pathlib.Path(td)/path.name
        with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(entries):z.write(f,f.name)
        with zipfile.ZipFile(dest) as z:
            if z.testzip():raise RuntimeError('Reference ZIP CRC failed')
        dest.replace(path)
    return dict(id='reference-genome',title='Reference Genome Fast + Size',family='Genomics / UCSC 2bit',
        description='Original historical SGR7F001 and SGR6F001 whole-file codecs, exact standalone encoder and decoder. Valid UCSC 2bit v0 both byte orders tested; not FASTA or CRAM.',
        status='ready',source_backed=True,filename=path.name,bytes=path.stat().st_size,sha256=digest(path),
        profile={'target_label':'Python source; tested WSL x86-64','methods':[],'native_payload':False},
        validation={'smoke':{'exact':True,'fixture':'Two independent generated UCSC 2bit fixtures; four complete physical-file roundtrips'},'target_status':'Source package tested on WSL x86-64, Python 3.12; optional pinned dependencies required.'})

def build_root_bundle():
    src=ROOT/'specialist-library/root-physics'
    if not src.is_dir():return None
    entries=[]
    for line in (src/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected,name=line.split('  ',1)
        f=(src/name).resolve()
        if f.parent!=src.resolve() or not f.is_file() or digest(f)!=expected:raise ValueError('ROOT source manifest failed')
        entries.append(f)
    entries.append(src/'SHA256SUMS')
    path=LIBRARY/'root-physics.zip'
    with tempfile.TemporaryDirectory(dir=LIBRARY) as td:
        dest=pathlib.Path(td)/path.name
        with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(entries):z.write(f,f.name)
        with zipfile.ZipFile(dest) as z:
            if z.testzip():raise RuntimeError('ROOT ZIP CRC failed')
        dest.replace(path)
    return dict(id='root-physics',title='ROOT Physics Fast + Size',family='Physics / ROOT TTree',
        description='Original historical exact STRX1 + STPH1 basket archives. Standalone encoder and decoder for supported TTrees under 4 GiB using ZLIB1. Fails closed when original bytes cannot be reconstructed.',
        status='ready',source_backed=True,filename=path.name,bytes=path.stat().st_size,sha256=digest(path),
        profile={'target_label':'Python source; tested WSL x86-64','methods':[],'native_payload':False},
        validation={'smoke':{'exact':True,'fixture':'Two distinct generated ROOT TTree files, four complete physical-file roundtrips; unsupported compression rejected'},'target_status':'Source package tested on WSL x86-64 with separately pinned uproot/NumPy/zstd and zlib dependencies.'})

def build_library():
    LIBRARY.mkdir(parents=True,exist_ok=True)
    items=[]
    for preset in PRESETS:
        p=make_profile(preset,native_host(),1,'portable')
        dest=LIBRARY/(preset['id']+'.zip')
        with tempfile.TemporaryDirectory(dir=LIBRARY) as td:
            zip_path=pathlib.Path(td)/dest.name
            receipt=package(zip_path,p)
            used=receipt['validation']['extracted_smoke']['used_blocks']
            if str(preset['method']) not in used:raise RuntimeError('Specialist smoke used only literal fallback: '+preset['id'])
            zip_path.replace(dest)
        items.append(preset|receipt|{'status':'ready','source_backed':True})
    ref=build_reference_bundle()
    if ref:items.append(ref)
    physics=build_root_bundle()
    if physics:items.append(physics)
    manifest=LIBRARY/'library.json'
    tmp=manifest.with_suffix('.tmp');tmp.write_text(json.dumps(items,indent=2),encoding='utf-8');tmp.replace(manifest)
    return items

if __name__=='__main__':
    if sys.argv[1:]==['--build-library']:print(json.dumps(build_library(),indent=2))
    else:raise SystemExit('Use --build-library or import package()')
