#!/usr/bin/env python3
"""Lossless Codec Factory release candidate: relative-path existing TSD1 entry point."""
import pathlib, runpy, sys
ROOT=pathlib.Path(__file__).resolve().parent
def main():
    args=sys.argv[1:]
    if args==['--version']:
        print('Lossless Codec Factory 0.1.0-rc2 (MIT; TSD1)');return
    flags=set()
    while args and args[0] in ('--advanced','--specialists'):
        flags.add(args.pop(0))
    advanced='--advanced' in flags
    if '--specialists' in flags:
        from workbench_worker import load_engine
        engine=load_engine(advanced,True)
        sys.argv=[str(ROOT/'codec_factory.py'),*args]
        engine.main()
        return
    driver=ROOT/'engine'/('calendar-candidate/candidate.py' if advanced else 'discovery.py')
    sys.path.insert(0,str(ROOT/'engine'))
    if advanced:sys.path.insert(0,str(driver.parent))
    sys.argv=[str(driver),*args]
    runpy.run_path(str(driver),run_name='__main__')
if __name__=='__main__':main()
