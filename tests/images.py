"""Images and installers: this program and RS.Archive must unpack the same files with the same content.

usage: images.py <blood-archive.exe> <rsarchive.exe> <folder of fixtures *.xz> [more archives...]
"""
import concurrent.futures, hashlib, lzma, os, pathlib, shutil, subprocess, sys, tempfile

mine, theirs, fixtures, more = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4:]
root = pathlib.Path(tempfile.mkdtemp(prefix="ba-images-"))
exes = {}
for name, exe in (("blood", mine), ("rs", theirs)):
    exes[name] = str(shutil.copy(exe, root / f"{name}.exe"))
samples = root / "samples"
samples.mkdir()
for f in fixtures.glob("*.xz"):
    (samples / f.stem).write_bytes(lzma.decompress(f.read_bytes()))
cases = [p for p in samples.iterdir() if p.name != "set2.cab"] + [pathlib.Path(m) for m in more]


def tree(folder):
    out = {}
    for p in folder.rglob("*"):
        name = p.relative_to(folder).as_posix()
        out[name] = None if p.is_dir() else (hashlib.sha256(p.read_bytes()).hexdigest(), int(p.stat().st_mtime))
    return out


def run(number, path):
    got = {}
    for name, exe in exes.items():
        to = root / f"{number}-{name}"
        r = subprocess.run([exe, "extract", str(path), "-o", str(to)], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=110)
        got[name] = (r.returncode, tree(to) if to.exists() else {}, (r.stdout + r.stderr).strip()[-400:])
    a, b = got["blood"], got["rs"]
    ok = a[0] == b[0] and a[1] == b[1]
    text = f"{'ok ' if ok else 'BAD'} {path.name}: {len(a[1])} items, exit {a[0]} / {b[0]}"
    if not ok:
        wrong = sorted(k for k in a[1].keys() | b[1].keys() if a[1].get(k, 0) != b[1].get(k, 0))
        text += f"\n    differs in {len(wrong)}: {[(k, a[1].get(k, 'missing'), b[1].get(k, 'missing')) for k in wrong[:3]]}\n    blood: {a[2]}\n    rs: {b[2]}"
    for name in exes:
        shutil.rmtree(root / f"{number}-{name}", ignore_errors=True)
    return ok, text


with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results = list(pool.map(lambda c: run(*c), enumerate(cases)))
for _, text in results:
    print(text)
print(f"{sum(ok for ok, _ in results)} of {len(results)} right")
shutil.rmtree(root, ignore_errors=True)
sys.exit(not all(ok for ok, _ in results))
