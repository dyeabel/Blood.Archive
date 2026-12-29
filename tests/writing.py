"""Archives made and changed by this program: 7-Zip has to read them, and they must hold exactly what they should.
usage: writing.py [blood-archive.exe]"""
import json, os, random, shutil, subprocess, sys, tarfile, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
Z = r"C:\Program Files\7-Zip\7z.exe"
RS = str(HERE.parent.parent / "RS.Archive/target/release/rsarchive.exe")
work = Path(tempfile.mkdtemp(prefix="ba-writing-"))
exe = work / "ba.exe"
shutil.copy(sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "blood-archive.exe", exe)
rnd = random.Random(8)
words = [bytes(rnd.choices(b"abcdefghijklmnopqrstuvwxyz", k=rnd.randint(2, 9))) for _ in range(3000)]
text = lambda n: b" ".join(rnd.choice(words) for _ in range(n))
src = work / "in"
(src / "složka" / "x").mkdir(parents=True)
(src / "prázdná").mkdir()
base = {
    "in/text.txt": text(500_000), "in/noise.bin": rnd.randbytes(1_500_000), "in/zeros.bin": bytes(5_000_000), "in/empty": b"", "in/one": b"x",
    "in/složka/kůň.txt": text(900), "in/složka/x/deep.txt": text(20), "in/runs.bin": b"".join(bytes([rnd.randrange(4)]) * rnd.choice([1, 2, 3, 4, 5, 255, 256, 259, 700]) for _ in range(9000)),
    "in/" + "long-name-" * 12 + ".txt": b"long",
}
for i in range(120): base[f"in/složka/s{i:03}.txt"] = text(rnd.randrange(60))
for name, b in base.items(): (work / name).write_bytes(b)
os.utime(work / "in/one", (1_700_000_001.25, 1_700_000_001.25))


def tree(d): return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}


def ba(*args, ok=True, cwd=work):
    r = subprocess.run([exe, *map(str, args)], capture_output=True, cwd=cwd)
    if (r.returncode == 0) != ok: raise AssertionError(f"{' '.join(map(str, args))[:90]}: exit {r.returncode}: {r.stderr.decode('utf-8', 'replace').strip()[-250:]}")
    return r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def seven(archive, out, password=None):
    """Unpacks with 7-Zip; a compressed TAR needs two steps."""
    if ".zst" in archive.name: return windows_tar(archive, out)
    p = [f"-p{password}"] if password else ["-p-"]
    r = subprocess.run([Z, "x", "-y", "-bso0", "-bsp0", archive, f"-o{out}", *p], capture_output=True)
    if r.returncode: raise AssertionError(f"7-Zip: {(r.stderr + r.stdout).decode('cp852', 'replace').strip()[-250:]}")
    inner = list(out.glob("*.tar")) if ".t" in archive.name and not archive.name.endswith(".tar") else []
    if len(inner) == 1:
        r = subprocess.run([Z, "x", "-y", "-bso0", "-bsp0", inner[0], f"-o{out}"], capture_output=True)
        if r.returncode: raise AssertionError(f"7-Zip tar: {r.stderr.decode('cp852', 'replace')[-250:]}")
        inner[0].unlink()
    return tree(out)


def windows_tar(archive, out):
    """7-Zip 23 does not know Zstandard; the tar of Windows and RS.Archive do."""
    out.mkdir(parents=True)
    if archive.name.endswith(".tar.zst"):
        r = subprocess.run([r"C:\Windows\System32\tar.exe", "-xf", archive, "-C", out], capture_output=True)
    else:
        r = subprocess.run([RS, "extract", archive, "-o", out], capture_output=True)
    if r.returncode: raise AssertionError(f"tar: {r.stderr.decode('utf-8', 'replace')[-250:]}")
    return tree(out)


def differ(got, want, who):
    bad = [k for k in {**want, **got} if got.get(k) != want.get(k)]
    if bad: raise AssertionError(f"{who}: {len(bad)} differ: {bad[:4]}")


def check(archive, want, d, password=None):
    differ(seven(archive, d / "7z", password), want, "7-Zip")
    p = ["-p", password] if password else []
    ba("test", archive, *p)
    ba("extract", archive, "-o", d / "own", *p)
    differ(tree(d / "own"), want, "own")


def make(name, *args, password=None, volume=False):
    def run():
        d = work / ("m-" + name.replace(".", "-") + "".join(args).replace("-", "") + ("-pw" if password else ""))
        d.mkdir()
        a = d / name
        ba("create", a, "in", *args, "--verify", *(["-p", password] if password else []))
        check(d / (name + ".001") if volume else a, base, d, password)
        if not volume and (name.endswith(".tar.gz") or name == "a.tar"):
            with tarfile.open(a) as t: differ({m.name: t.extractfile(m).read() for m in t if m.isfile()}, base, "Python")
    return "create " + name + " " + " ".join(args) + (" password" if password else ""), run


def single(ext):
    def run():
        d = work / f"single-{ext}"; d.mkdir()
        for k, f in enumerate(["in/text.txt", "in/noise.bin", "in/empty", "in/one", "in/runs.bin"]):
            a = d / f"f{k}.{ext}"
            ba("create", a, f, "--verify")
            got = list(seven(a, d / f"o{k}").values())
            if got != [base[f]]: raise AssertionError(f"7-Zip: {f} differs")
        ba("create", d / f"two.{ext}", "in/one", "in/empty", ok=False)
    return f"single {ext}", run


def edits(name, password=None):
    def run():
        d = work / ("e-" + name.replace(".", "-") + ("p" if password else "")); d.mkdir()
        p = ["-p", password] if password else []
        a, want = d / name, dict(base)
        s = d / "src"; shutil.copytree(src, s / "in")
        ba("create", a, "in", *p, cwd=s)
        (s / "new").mkdir(); (s / "new" / "n.txt").write_bytes(b"new one"); (s / "new" / "m.bin").write_bytes(rnd.randbytes(300_000))
        ba("add", a, "new", *p, cwd=s)
        want |= {"new/n.txt": b"new one", "new/m.bin": (s / "new/m.bin").read_bytes()}
        ba("add", a, "new", *p, cwd=s, ok=False)
        ba("add", a, "new", "--folder", "in/složka", *p, cwd=s)
        want |= {"in/složka/new/n.txt": b"new one", "in/složka/new/m.bin": want["new/m.bin"]}
        (s / "new" / "n.txt").write_bytes(b"newer")
        ba("add", a, "new", "--overwrite", *p, cwd=s); want["new/n.txt"] = b"newer"
        ba("delete", a, "in/noise.bin", "in/složka/x", *p)
        want = {k: v for k, v in want.items() if k != "in/noise.bin" and not k.startswith("in/složka/x/")}
        ba("rename", a, "in/složka", "jinde/čtení", *p)
        want = {k.replace("in/složka/", "jinde/čtení/"): v for k, v in want.items()}
        ba("rename", a, "in/one", "in/text.txt", *p, ok=False)
        ba("delete", a, "nic", *p, ok=False)
        check(a, want, d, password)
        # Update, freshen and sync with the folder on the disk.
        shutil.rmtree(s / "new"); (s / "new").mkdir(); (s / "new" / "n.txt").write_bytes(b"after"); (s / "new" / "k.txt").write_bytes(b"k")
        later = time.time() + 100
        os.utime(s / "new" / "n.txt", (later, later))
        ba("update", a, "new", "--freshen", *p, cwd=s); want["new/n.txt"] = b"after"
        ba("update", a, "new", *p, cwd=s); want["new/k.txt"] = b"k"
        before = a.read_bytes(); ba("update", a, "new", *p, cwd=s)
        if a.read_bytes() != before: raise AssertionError("an update without changes rewrote the archive")
        ba("update", a, "new", "--sync", *p, cwd=s); del want["new/m.bin"]
        shutil.rmtree(d / "7z"); shutil.rmtree(d / "own")
        check(a, want, d, password)
        names = {e["path"].strip("/") for e in json.loads(ba("list", a, "--json", *p))["entries"] if not e["isDir"]}
        if names != set(want): raise AssertionError(f"the listing differs: {names ^ set(want)}")
        if list(d.glob("*.tmp*")) or list(d.glob(".*")): raise AssertionError("a temporary file was left")
    return "edit " + name + (" password" if password else ""), run


def other_programs():
    """Changing archives of 7-Zip: the packed data stays as it is."""
    d = work / "others"; d.mkdir()
    for ext, switches, password in [("7z", ["-ms=off"], None), ("7z", ["-mhe=on"], "Heslo ž 1"), ("7z", ["-mf=BCJ2"], None), ("zip", ["-mm=BZip2"], None), ("zip", ["-mem=AES256"], "Long word 1"), ("tar", [], None)]:
        a = d / f"x{len(list(d.iterdir()))}.{ext}"
        subprocess.run([Z, "a", "-bso0", "-bsp0", a, "in", *switches, *([f"-p{password}"] if password else [])], cwd=work, check=True)
        p = ["-p", password] if password else []
        want = dict(base)
        ba("delete", a, "in/text.txt", *p); del want["in/text.txt"]
        ba("rename", a, "in/one", "jedna", *p); want["jedna"] = want.pop("in/one")
        o = d / (a.stem + "-out"); o.mkdir()
        check(a, want, o, password)
        if password and ext == "7z":
            r = subprocess.run([Z, "l", "-p-", a], capture_output=True)
            if r.returncode == 0: raise AssertionError("the names are no longer encrypted")


def options():
    d = work / "opt"; d.mkdir()
    ba("create", d / "a.zip", "in")
    ba("extract", d / "a.zip", cwd=d); differ(tree(d / "a"), base, "folder of the archive")
    ba("extract", d / "a.zip", cwd=d, ok=False)
    (d / "a/in/one").write_bytes(b"mine")
    ba("extract", d / "a.zip", "--skip-existing"); assert (d / "a/in/one").read_bytes() == b"mine"
    ba("extract", d / "a.zip", "--keep-both"); assert (d / "a/in/one (2)").read_bytes() == b"x" and (d / "a/in/text (2).txt").exists()
    ba("extract", d / "a.zip", "--overwrite"); assert (d / "a/in/one").read_bytes() == b"x"
    ba("extract", d / "a.zip", "-o", d / "some", "--entry", "in/složka", "--entry", "in/one")
    differ(tree(d / "some"), {k: v for k, v in base.items() if k.startswith("in/složka/") or k == "in/one"}, "chosen entries")
    ba("extract", d / "a.zip", "-o", d / "none", "--entry", "nic", ok=False)
    ba("extract", d / "a.zip", "-o", d / "small", "--max-size", "1", ok=False)
    assert "kůň" in ba("list", d / "a.zip") and "--- [text]" in ba("preview", d / "a.zip", "in/složka/x/deep.txt") and "Binary" in ba("preview", d / "a.zip", "in/noise.bin")
    assert abs((d / "some/in/one").stat().st_mtime - 1_700_000_001.25) < 2
    (d / "a.zip:Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n") if os.name == "nt" else None
    with open(str(d / "a.zip") + ":Zone.Identifier", "wb") as f: f.write(b"[ZoneTransfer]\r\nZoneId=3\r\n")
    ba("extract", d / "a.zip", "-o", d / "web")
    with open(str(d / "web/in/one") + ":Zone.Identifier", "rb") as f: assert b"ZoneId=3" in f.read()
    ba("create", d / "a.zip", "in", ok=False)
    ba("create", d / "b.zip", "in", "--volume-size", "700K"); assert not (d / "b.zip").exists() and (d / "b.zip.002").exists()
    ba("add", d / "b.zip.001", "in/one", ok=False)


jobs = [make(f"a.{e}") for e in ["zip", "7z", "tar", "tar.gz", "tar.zst", "tar.xz", "tar.bz2"]]
jobs += [make(f"a.{e}", "-l", l) for e in ["zip", "7z", "tar.gz", "tar.xz", "tar.bz2", "tar.zst"] for l in ["store", "fast", "maximum"]]
jobs += [make("a.zip", password="Long word 1"), make("a.7z", password="Heslo ž 1"), make("a.7z", "--no-solid"), make("a.7z", "--dictionary", "1M"), make("a.7z", "-j", "1")]
jobs += [make("a.zip", "--volume-size", "700K", volume=True), make("a.7z", "--volume-size", "500K", password="Heslo ž 1", volume=True), make("a.tar.gz", "--volume-size", "700K", volume=True)]
jobs += [single(e) for e in ["gz", "bz2", "xz", "zst"]]
jobs += [edits(f"a.{e}") for e in ["zip", "7z", "tar", "tar.gz", "tar.zst", "tar.xz", "tar.bz2"]] + [edits("a.zip", "Long word 1"), edits("a.7z", "Heslo ž 1")]
jobs += [("archives of 7-Zip", other_programs), ("options", options)]


def one(job):
    try: job[1](); return None
    except Exception as e: return f"{job[0]}: {type(e).__name__} {e}"


start = time.time()
with ThreadPoolExecutor(6) as pool: bad = [r for r in pool.map(one, jobs) if r]
print("\n".join(bad))
print(f"{len(jobs) - len(bad)} of {len(jobs)} right in {time.time() - start:.1f} s")
if not bad: shutil.rmtree(work, ignore_errors=True)
else: print("kept", work)
sys.exit(bool(bad))
