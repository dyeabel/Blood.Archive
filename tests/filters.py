"""PPMd, the filters of 7z and those of XZ, packed by 7-Zip and xz.

python filters.py <work folder> <blood.exe>
"""
import subprocess, pathlib, sys, hashlib, lzma, shutil, concurrent.futures as cf
S=pathlib.Path(sys.argv[1]); S.mkdir(parents=True,exist_ok=True); exe=str(shutil.copy(sys.argv[2],S/'blood.exe')); Z=r'C:\Program Files\7-Zip\7z.exe'
src=S/'in'; src.mkdir(parents=True,exist_ok=True)
data={'prog.bin':pathlib.Path(r'C:\Windows\System32\shell32.dll').read_bytes()[:6_000_000],'text.txt':b''.join(p.read_bytes() for p in sorted(pathlib.Path(__file__).resolve().parent.parent.joinpath('app').glob('*.blood')))*6}
import random
r=random.Random(1); data['noise.bin']=bytes(r.choice([0xeb,0x40,0x48,0x7f,0xf0,0xf8,0x94,0,1,5,0x17,0xef,0xff]) if r.random()<.6 else r.randrange(256) for _ in range(1_500_000))
for n,b in data.items(): (src/n).write_bytes(b)
cases=[]
for m in ['PPMd','PPMd:o=32:mem=1m','PPMd:o=2:mem=22' ,'PPMd:o=16:mem=64m']: cases.append((m.replace(':','_').replace('=',''),[f'-m0={m}']))
for f in ['PPC','IA64','ARM','ARMT','SPARC','SWAP2','SWAP4','BCJ','Delta:4','ARM64']: cases.append((f.replace(':',''),[f'-m0={f}','-m1=LZMA2:x=1']))
def seven(c):
    a=S/f'{c[0]}.7z'; a.unlink(missing_ok=True)
    p=subprocess.run([Z,'a',str(a),str(src)+r'\*','-ms=on',*c[1]],capture_output=True,text=True)
    if p.returncode: return f'?? {c[0]}: 7-Zip {p.stderr.strip()[-200:]} {p.stdout[-200:]}'
    return check(a)
def xz(c):
    n,opts=c; a=S/f'{n}.bin.xz'
    a.write_bytes(subprocess.run(['xz','-c',*opts,str(src/'noise.bin')],capture_output=True).stdout+(subprocess.run(['xz','-c','-1',str(src/'prog.bin')],capture_output=True).stdout if n.endswith('2') else b''))
    if not a.stat().st_size: return f'?? {n}: xz refused'
    want=data['noise.bin']+(data['prog.bin'] if n.endswith('2') else b'')
    o=S/f'o-{n}'; shutil.rmtree(o,ignore_errors=True)
    p=subprocess.run([exe,'extract',str(a),'-o',str(o)],capture_output=True,text=True)
    ok=p.returncode==0 and next(o.iterdir()).read_bytes()==want
    return ('ok  ' if ok else 'BAD ')+n+('' if ok else p.stderr[-300:])
def check(a):
    o=S/('o-'+a.stem); shutil.rmtree(o,ignore_errors=True)
    p=subprocess.run([exe,'extract',str(a),'-o',str(o)],capture_output=True,text=True)
    ok=p.returncode==0 and all((o/n).read_bytes()==b for n,b in data.items())
    return ('ok  ' if ok else 'BAD ')+a.name+('' if ok else ' '+p.stderr[-300:]+str([n for n,b in data.items() if not (o/n).exists() or (o/n).read_bytes()!=b]))+' '+p.stdout.strip()[-40:]
L='--lzma2=preset=1'
xs=[(k,[f'--{k}',L]) for k in ['x86','arm','armthumb','arm64','powerpc','ia64','sparc','riscv']]+[('delta',['--delta=dist=3',L]),('two',['--delta=dist=4','--arm',L]),('blocks',['--block-size=300KiB','--arm',L]),('arm2',['--arm',L]),('start',['--arm=start=4096',L])]
with cf.ThreadPoolExecutor(6) as p:
    for t in list(p.map(seven,cases))+list(p.map(xz,xs)): print(t)
