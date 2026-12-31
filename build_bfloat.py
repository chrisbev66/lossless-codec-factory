#!/usr/bin/env python3
"""Compile archived BF16 lane implementation locally, unchanged algorithm."""
from pathlib import Path
import os,platform,subprocess,sys
ROOT=Path(__file__).resolve().parent/'engine'
def main():
    if platform.system() not in ('Linux','Darwin') or sys.byteorder!='little':
        raise SystemExit('Requires little-endian Linux/WSL or macOS.')
    dst=ROOT/'bin';dst.mkdir(exist_ok=True)
    ext,flag=('dylib','-dynamiclib') if platform.system()=='Darwin' else ('so','-shared')
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-O3','-fPIC',flag,'-D__declspec(x)=',str(ROOT/'specialist-bfloat/lut_interleave.cpp'),'-o',str(dst/f'bfloat_lanes.{ext}')],check=True)
    print('Built exact BF16 exponent lane helper')
if __name__=='__main__':main()
