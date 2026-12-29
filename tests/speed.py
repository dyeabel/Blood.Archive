"""Compares time and peak memory with RS.Archive and 7-Zip.

python -u -I tests/speed.py [rsarchive.exe [--small | --big]]
"""
import ctypes, itertools, random, shutil, subprocess, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OURS, RS, SEVEN = ROOT / "blood-archive.exe", Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "RS.Archive/target/release/rsarchive.exe", Path("C:/Program Files/7-Zip/7z.exe")


class Counters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in "peak ws a b c d page peakpage".split()]


info = ctypes.windll.psapi.GetProcessMemoryInfo
info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]


def measure(cmd):
    start = time.perf_counter()
    p = subprocess.Popen(list(map(str, cmd)), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    err = p.communicate()[1]
    took = time.perf_counter() - start
    assert p.returncode == 0, (cmd, err[-300:])
    c = Counters(cb=ctypes.sizeof(Counters))
    info(int(p._handle), ctypes.byref(c), c.cb)
    return took, c.peak / 2**20


work = Path(tempfile.mkdtemp(prefix="blood-archive-"))
# All programs have to run from the same drive: from some drives Windows makes every written file several times slower.
OURS, RS = (Path(shutil.copy(p, work / f"{n}.exe")) for n, p in (("blood", OURS), ("rs", RS)))
for exe in (OURS, RS, SEVEN):  # the first start is slow, a scanner looks at the program
    subprocess.run([str(exe)], capture_output=True)
small, big = work / "small", work / "big"
small.mkdir(), big.mkdir()
sources = (p for p in sorted((Path.home() / ".cargo/registry/src").rglob("*.rs")) if p.stat().st_size < 200_000)
text = []
for i, p in enumerate(itertools.islice(sources, 5000)):
    data = p.read_bytes()
    text.append(data)
    (small / str(i % 50)).mkdir(exist_ok=True)
    (small / str(i % 50) / f"{i}.rs").write_bytes(data)
text = b"".join(text)
with open(big / "big.bin", "wb") as f:  # half text, half incompressible
    rng = random.Random(1)
    while f.tell() < 300_000_000:
        f.write(text[:10_000_000])
        f.write(rng.randbytes(10_000_000))

for exe in (OURS, RS, SEVEN):  # so that no program is the first to read the new files
    measure([exe, "a" if exe == SEVEN else "create", work / "first.tar", small])
    (work / "first.tar").unlink()

print(f"{'':34}{'Blood':>16}{'RS.Archive':>16}{'7-Zip':>16}   seconds / peak MB")
for name, src in (("5000 small files", small), ("one 300 MB file", big))[1 if "--big" in sys.argv else 0 : 1 if "--small" in sys.argv else 2]:
    for ext in ("zip", "7z", "tar"):
        made, rows = {}, {"create": [], "extract": []}
        for tool, exe in (("blood", OURS), ("rs", RS), ("seven", SEVEN)):
            made[tool] = work / f"{tool}.{ext}"
            rows["create"].append(measure([exe, "a" if tool == "seven" else "create", made[tool], src] + ["--solid"] * (tool == "rs" and ext == "7z")))
        for tool, exe in (("blood", OURS), ("rs", RS), ("seven", SEVEN)):
            best = (9e9, 0)
            for _ in range(2):
                out = work / "out"
                best = min(best, measure([exe, "x", made["seven"], f"-o{out}"] if tool == "seven" else [exe, "extract", made["seven"], "-o", out]))
                shutil.rmtree(out)
            rows["extract"].append(best)
        for what, row in rows.items():
            print(f"{what + ' ' + ext + ', ' + name:34}" + "".join(f"{t:8.2f} /{m:6.0f}" for t, m in row), flush=True)
        print(f"{'  size MB':34}" + "".join(f"{made[t].stat().st_size / 1e6:16.1f}" for t in made))
        for m in made.values():
            m.unlink()
shutil.rmtree(work)
