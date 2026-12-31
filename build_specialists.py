#!/usr/bin/env python3
"""Build optional locally archived specialist helpers, without downloading dependencies."""
import pathlib, os, subprocess, platform
ROOT = pathlib.Path(__file__).resolve().parent / 'engine'
def main():
    if platform.system() not in ('Linux','Darwin'):
        raise SystemExit('Use Linux/WSL or macOS with zstd and lz4 development libraries.')
    out=ROOT/'bin';out.mkdir(exist_ok=True)
    lz4='-llz4' if platform.system()=='Darwin' else '-l:liblz4.so.1'
    subprocess.run([os.environ.get('CXX','c++'), '-std=c++17','-O3',
                    str(ROOT/'specialist-json/json_lanes.cpp'), '-lzstd',lz4,'-o',str(out/'json_lanes')],check=True)
    print('Built structured JSON specialist helper.')
    import build_count_specialist, build_bfloat, specialist_words
    build_count_specialist.main()
    build_bfloat.main()
    if specialist_words.available(): print('Optional raw-word predictors available.')
    else: print('Raw-word predictors need optional requirements-words.txt; no automatic download.')
if __name__=='__main__': main()
