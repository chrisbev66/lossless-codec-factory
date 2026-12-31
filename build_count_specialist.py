#!/usr/bin/env python3
import pathlib,platform,os,subprocess
ROOT=pathlib.Path(__file__).resolve().parent/'engine'
def main():
    system=platform.system()
    if system not in ('Linux','Darwin'):raise SystemExit('Use Linux/WSL or macOS, libzstd development library required')
    out=ROOT/'bin';out.mkdir(exist_ok=True)
    flag,ext=('-dynamiclib','dylib') if system=='Darwin' else ('-shared','so')
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-O3','-fPIC',flag,str(ROOT/'specialist-counts/cryo_native.cpp'),'-lzstd','-o',str(out/f'count_lanes.{ext}')],check=True)
    print('Built archived low-count native specialist helper.')
if __name__=='__main__':main()
