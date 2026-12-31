#!/usr/bin/env python3
"""Source-only offline build; no downloads; existing recipe formats unchanged."""
import argparse,hashlib,json,os,pathlib,platform,subprocess,tarfile,tempfile
ROOT=pathlib.Path(__file__).resolve().parent/'engine'
PIN='63bbf0ede83e4286ec8a2905ed732a12acc36dd4771984d870b054240ce761fa'
def run(*args):subprocess.run([str(a) for a in args],check=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--advanced',action='store_true');p.add_argument('--ppmd-source',type=pathlib.Path);a=p.parse_args()
    if platform.system() not in ('Linux','Darwin'):p.error('use Linux/WSL or macOS; native Windows not supported')
    if a.advanced and (not a.ppmd_source or not a.ppmd_source.is_file()):p.error('advanced requires pinned --ppmd-source tar.gz')
    if a.advanced and hashlib.sha256(a.ppmd_source.read_bytes()).hexdigest()!=PIN:p.error('7zip source SHA-256 mismatch')
    cxx=os.environ.get('CXX','c++');cc=os.environ.get('CC','cc')
    out=ROOT/'bin';out.mkdir(exist_ok=True)
    for name in ('coreencode','coredecode_parallel','seq'):
        run(cxx,'-O3','-std=c++17','-pthread','-I',ROOT/'native',ROOT/'native'/f'{name}.cpp','-o',out/name)
    flag,ext=('-dynamiclib','dylib') if platform.system()=='Darwin' else ('-shared','so')
    run(cxx,'-O3','-std=c++17','-fPIC',flag,ROOT/'simd'/'delta.cpp','-o',out/f'st_delta.{ext}')
    if a.advanced:
        extroot=ROOT/'ultra-p8-64';extout=extroot/'bin';extout.mkdir(exist_ok=True)
        for name in ('coreencode','coredecode_parallel'):
            run(cxx,'-O3','-std=c++17','-pthread',extroot/'native'/f'{name}.cpp','-o',extout/name)
        lib='-llzma' if platform.system()=='Darwin' else '-l:liblzma.so.5'
        for name in ('fast_whole','fast_parallel'):
            run(cxx,'-O3','-std=c++17','-pthread',extroot/'hybrid-speed'/f'{name}.cpp',lib,'-o',extout/name)
        with tempfile.TemporaryDirectory(prefix='lossless-codec-factory-ppmd-') as td:
            with tarfile.open(a.ppmd_source) as tar:tar.extractall(td,filter='data')
            sources=list(pathlib.Path(td).rglob('Ppmd7.h'))
            if len(sources)!=1:raise RuntimeError('unexpected source layout')
            s=sources[0].parent;d=ROOT/'st-s-ppmd-high-candidate'
            names=['Ppmd7','Ppmd7Enc','Ppmd7Dec','Ppmd8','Ppmd8Enc','Ppmd8Dec']
            run(cc,'-O3','-DNDEBUG','-I',s,d/'ppmd_high.c',*(s/f'{n}.c' for n in names),'-o',d/'ppmd-high')
    if a.advanced:
        # Local build configuration, deliberately excluded from source and codec ZIPs.
        source_ref=out/'ppmd-source.json'
        source_ref.write_text(json.dumps({'path':str(a.ppmd_source.resolve()),'sha256':PIN}),encoding='utf-8')
    print('Built base'+(' and advanced' if a.advanced else '')+' helpers locally')
if __name__=='__main__':main()
