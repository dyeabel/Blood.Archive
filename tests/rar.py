"""Extracts RAR samples with this program and with RS.Archive and compares the results.

python rar.py <blood.exe> <rsarchive.exe> <folder with samples> [password=file part ...]
"""
import concurrent.futures as cf, os, pathlib, shutil, subprocess, sys, tempfile

blood, rust, samples = sys.argv[1:4]
passwords = dict(reversed(a.split("=", 1)) for a in sys.argv[4:])

def tree(root):
    out = {}
    for p in sorted(root.rglob("*")):
        st = p.lstat()
        out[p.relative_to(root).as_posix()] = "folder" if p.is_dir() else (p.read_bytes(), int(st.st_mtime), st.st_file_attributes & 7)
    return out

def fits(mine, theirs):
    """RS.Archive cuts times to two seconds."""
    if mine.keys() != theirs.keys(): return False
    return all(a == b or ("folder" not in (a, b) and a[0] == b[0] and 0 <= a[1] - b[1] < 2 and a[2] == b[2]) for a, b in ((mine[k], theirs[k]) for k in mine))

def run(exe, a, out):
    extra = [x for part, pw in passwords.items() if part in a.name for x in ("--password", pw)]
    p = subprocess.run([exe, "extract", str(a), "-o", str(out), *extra], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    return p.returncode, tree(out) if out.exists() else {}, (p.stderr + p.stdout).decode("utf8", "replace").strip()

def one(a):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = pathlib.Path(t)
        mine, theirs = run(blood, a, t / "b"), run(rust, a, t / "r")
        same = fits(mine[1], theirs[1]) and (mine[0] == 0) == (theirs[0] == 0)
        return same, f"{'ok ' if same else 'BAD'} {a.name}: {len(mine[1])} items, code {mine[0]}" + ("" if same and mine[0] == 0 else f"\n   mine: {mine[2][-250:]}\n   rs:   {theirs[0]} {theirs[2][-250:]} {[k for k in mine[1].keys() | theirs[1].keys() if mine[1].get(k) != theirs[1].get(k)][:5]}")

sys.stdout.reconfigure(encoding="utf8")
with cf.ThreadPoolExecutor(4) as pool:
    done = list(pool.map(one, sorted(pathlib.Path(samples).glob("*.rar"))))
for _, line in done: print(line)
print(f"{sum(s for s, _ in done)} of {len(done)} the same")
