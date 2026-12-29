"""Compares extraction with Python on real archives: crates (TAR), and ZIP files of installed programs.

python -I tests/real_world.py [how many of each] [blood-archive.exe]
"""
import collections, gzip, io, os, re, shutil, subprocess, sys, tarfile, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXE = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "blood-archive.exe"
COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 300
work = Path(tempfile.mkdtemp(prefix="blood-archive-"))


def expected(data, is_zip):
    if is_zip:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return {i.filename.replace("\\", "/"): z.read(i) for i in z.infolist() if not i.is_dir()}
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        return {m.name: t.extractfile(m).read() for m in t if m.isfile()}


def check(job):
    n, path, is_zip = job
    data = path.read_bytes() if is_zip else gzip.decompress(path.read_bytes())
    home = work / str(n)
    home.mkdir()
    (home / "x").write_bytes(data)
    r = subprocess.run([str(EXE), "extract", str(home / "x"), "-o", str(home / "d")], capture_output=True, timeout=120)
    err = r.stderr.decode("utf8", "replace")
    got = {}
    for p in (home / "d").rglob("*"):
        if p.is_file():
            got[p.relative_to(home / "d").as_posix()] = p.read_bytes()
    same = got == expected(data, is_zip)
    shutil.rmtree(home, True)
    if r.returncode == 0:
        return ("zip" if is_zip else "tar", "same" if same else "DIFFERENT"), path.name
    return ("zip" if is_zip else "tar", f"code {r.returncode}: " + re.sub(r".*?(Error\.[^\r\n]*|skipped [^:]*: [^\r\n]*)", r"\1", err.splitlines()[0])[:90]), path.name


home = Path.home()
crates = sorted((home / ".cargo/registry/cache").rglob("*.crate"))
ZIPS = (".zip", ".jar", ".nupkg", ".vsix", ".whl", ".docx", ".xlsx", ".pptx", ".dotx", ".xltx", ".potx", ".xpi", ".apk")
zips = []
for root in ("C:/Program Files", "C:/Program Files (x86)", home / "AppData/Local/Programs"):
    for folder, _, names in os.walk(root):
        zips += [Path(folder, n) for n in names if n.lower().endswith(ZIPS)]
zips = sorted(p for p in zips if zipfile.is_zipfile(p))
pick = lambda xs: [x for x in xs if x.stat().st_size < 20_000_000][:: max(1, len(xs) // COUNT)][:COUNT]
jobs = [(p, False) for p in pick(crates)] + [(p, True) for p in pick(zips)]
counts, sample = collections.Counter(), {}
with ThreadPoolExecutor(6) as pool:
    for key, name in pool.map(check, [(n, *j) for n, j in enumerate(jobs)]):
        counts[key] += 1
        sample.setdefault(key, name)
shutil.rmtree(work, True)
for key, n in counts.most_common():
    print(n, *key, "| e.g.", sample[key])
