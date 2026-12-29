"""Archives of other programs, in every method this program should read, must come out unchanged.
usage: formats.py [blood-archive.exe]"""
import bz2, gzip, io, lzma, os, random, shutil, subprocess, sys, tarfile, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXE = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "blood-archive.exe").resolve()
Z = next((p for p in [r"C:\Program Files\7-Zip\7z.exe", shutil.which("7z") or ""] if p and os.path.exists(p)), None)
PW = "Příliš žluťoučký 1"
work = Path(tempfile.mkdtemp(prefix="ba-formats-"))
exe = work / "ba.exe"
shutil.copy(EXE, exe)
rnd = random.Random(5)

data = work / "in"
(data / "sub").mkdir(parents=True)
words = [bytes(rnd.choices(b"abcdefghijklmnopqrstuvwxyz", k=rnd.randint(2, 9))) for _ in range(3000)]
(data / "text.txt").write_bytes(b" ".join(rnd.choice(words) for _ in range(300_000)))
(data / "noise.bin").write_bytes(rnd.randbytes(700_000))
(data / "zeros.bin").write_bytes(bytes(3_000_000))
(data / "runs.bin").write_bytes(b"".join(bytes([rnd.randrange(4)]) * rnd.choice([1, 2, 3, 4, 5, 254, 255, 256, 259, 260, 700]) for _ in range(9000)))
(data / "empty").write_bytes(b"")
(data / "one").write_bytes(b"x")
(data / "sub" / "prog.exe").write_bytes(exe.read_bytes()[:900_000])
(data / "sub" / "wave.raw").write_bytes(b"".join(((i * 37) % 3000 + rnd.randrange(8)).to_bytes(2, "little") for i in range(200_000)))
files = {p.relative_to(work).as_posix(): p.read_bytes() for p in data.rglob("*") if p.is_file()}

cases = []  # name, archive, password, expected files


def zipped(name, *switches, kind="zip", password=None):
    if not Z: return
    out = work / f"{name}.{kind}"
    cmd = [Z, "a", f"-t{kind}", "-bso0", "-bsp0", str(out), "in", *switches] + ([f"-p{password}"] if password else [])
    subprocess.run(cmd, cwd=work, check=True)
    cases.append((name, work / (out.name + (".001" if any(s.startswith("-v") for s in switches) else "")), password, files))


for m in ["Copy", "Deflate", "Deflate64", "BZip2", "LZMA"]:
    zipped(f"zip-{m}", f"-mm={m}")
    zipped(f"zip-{m}-aes", f"-mm={m}", "-mem=AES256", password="Long word 1")
zipped("zip-aes128", "-mem=AES128", password="Long word 1")
zipped("zip-aes192", "-mem=AES192", password="Long word 1")
zipped("zip-old", "-mem=ZipCrypto", password="simple")
zipped("zip-parts", "-v300k")
for m in ["Copy", "Deflate", "Deflate64", "BZip2", "LZMA", "LZMA2"]:
    zipped(f"7z-{m}", f"-m0={m}", kind="7z")
zipped("7z-aes", kind="7z", password=PW)
zipped("7z-aes-names", "-mhe=on", kind="7z", password=PW)
zipped("7z-aes-copy", "-m0=Copy", kind="7z", password=PW)
zipped("7z-delta", "-m0=Delta:2", "-m1=LZMA2", kind="7z")
zipped("7z-bcj2", "-m0=BCJ2", "-m1=LZMA:d23", "-m2=LZMA:d19", "-m3=LZMA:d19", "-mb0:1", "-mb0s1:2", "-mb0s2:3", kind="7z")
zipped("7z-bcj2-aes", "-m0=BCJ2", "-m1=LZMA:d23", "-m2=LZMA:d19", "-m3=LZMA:d19", "-mb0:1", "-mb0s1:2", "-mb0s2:3", kind="7z", password=PW)
zipped("7z-parts", "-v300k", kind="7z")

plain = work / "t.tar"
for fmt, name in [(tarfile.GNU_FORMAT, "gnu"), (tarfile.PAX_FORMAT, "pax"), (tarfile.USTAR_FORMAT, "ustar")]:
    with tarfile.open(work / f"{name}.tar", "w", format=fmt) as t:
        t.add(data, "in")
        if name != "ustar":
            long = tarfile.TarInfo("in/" + "long " * 40 + "ř.txt"); long.size = 3
            t.addfile(long, io.BytesIO(b"abc"))
            hard = tarfile.TarInfo("in/hard.txt"); hard.type = tarfile.LNKTYPE; hard.linkname = "in/one"
            t.addfile(hard)
    more = dict(files)
    if name != "ustar": more |= {"in/" + "long " * 40 + "ř.txt": b"abc", "in/hard.txt": b"x"}
    cases.append((f"tar-{name}", work / f"{name}.tar", None, more))
tar = (work / "pax.tar").read_bytes()
half = len(tar) // 2
(work / "a.tar.gz").write_bytes(gzip.compress(tar))
(work / "b.tgz").write_bytes(gzip.compress(tar[:half]) + gzip.compress(tar[half:]) + bytes(100))
(work / "c.tar.bz2").write_bytes(bz2.compress(tar))
(work / "d.tbz2").write_bytes(bz2.compress(tar[:half], 1) + bz2.compress(tar[half:]))
for check, n in [(lzma.CHECK_CRC64, "crc64"), (lzma.CHECK_CRC32, "crc32"), (lzma.CHECK_SHA256, "sha256"), (lzma.CHECK_NONE, "none")]:
    (work / f"{n}.tar.xz").write_bytes(lzma.compress(tar, check=check))
(work / "e.txz").write_bytes(lzma.compress(tar[:half], preset=0) + bytes(8) + lzma.compress(tar[half:]))
for p in ["a.tar.gz", "b.tgz", "c.tar.bz2", "d.tbz2", "crc64.tar.xz", "crc32.tar.xz", "sha256.tar.xz", "none.tar.xz", "e.txz"]:
    cases.append((p, work / p, None, more_pax := files | {"in/" + "long " * 40 + "ř.txt": b"abc", "in/hard.txt": b"x"}))
if shutil.which("zstd"):
    subprocess.run(["zstd", "-q", str(work / "pax.tar"), "-o", str(work / "z.tar.zst")], check=True)
    in_zst = more_pax
else:
    # The tar of Windows can write it as well.
    subprocess.run([r"C:\Windows\System32\tar.exe", "--zstd", "-cf", str(work / "z.tar.zst"), "-C", str(work), "in"], check=True)
    in_zst = files
cases.append(("tar.zst", work / "z.tar.zst", None, in_zst))
text = files["in/text.txt"]
(work / "text.txt.gz").write_bytes(gzip.compress(text))
(work / "text.bz2").write_bytes(bz2.compress(text))
(work / "text.txt.xz").write_bytes(lzma.compress(text))
for n, inner in [("text.txt.gz", "text.txt"), ("text.bz2", "text"), ("text.txt.xz", "text.txt")]: cases.append((n, work / n, None, {inner: text}))

# Made by RAR 7.30 from what is in in.zip, as there is no free program that writes RAR.
samples = HERE / "samples"
with zipfile.ZipFile(samples / "in.zip") as z: in_rar = {n: z.read(n) for n in z.namelist()}
for p in sorted(samples.glob("*.rar")):
    if ".part" not in p.name or ".part1." in p.name: cases.append((p.name, p, "secret" if "password" in p.name else None, in_rar))

# The same behind a program. Ours is a hard one: it has the marks of all formats in its code.
program = exe.read_bytes()
def behind(name, archive, password, want, between=b""):
    (work / name).write_bytes(program + between + archive.read_bytes())
    cases.append((name, work / name, password, want))
for n in ["best", "solid", "password-names", "recovery"]:
    behind(f"rar-{n}.exe", samples / f"rar5-{n}.rar", "secret" if "password" in n else None, in_rar)
behind("parts.part1.exe", samples / "rar5-parts.part1.rar", None, in_rar)
for k in "23": shutil.copy(samples / f"rar5-parts.part{k}.rar", work / f"parts.part{k}.rar")
cases.append(("rar-from-part-2", work / "parts.part2.rar", None, in_rar))
# The older way to name the parts.
behind("older.exe", samples / "rar5-parts.part1.rar", None, in_rar)
for k, end in ("2", "r00"), ("3", "r01"): shutil.copy(samples / f"rar5-parts.part{k}.rar", work / f"older.{end}")
cases.append(("rar-from-r01", work / "older.r01", None, in_rar))
if Z:
    behind("7z-config.exe", work / "7z-LZMA2.7z", None, files, ";!@Install@!UTF-8!\nTitle=\"ř\"\n;!@InstallEnd@!".encode())
    behind("7z-names.exe", work / "7z-aes-names.7z", PW, files)
    for module in ["7z.sfx", "7zCon.sfx"]:
        if not (Path(Z).parent / module).exists(): continue
        subprocess.run([Z, "a", f"-sfx{module}", "-bso0", "-bsp0", str(work / f"{module}.exe"), "in"], cwd=work, check=True)
        cases.append((module, work / f"{module}.exe", None, files))


def run(case):
    name, archive, password, want = case
    out = work / "out" / name
    extra = ["-p", password] if password else []
    r = subprocess.run([exe, "extract", archive, "-o", out, *extra], capture_output=True)
    got = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()} if out.exists() else {}
    if r.returncode or got != want:
        wrong = [k for k in want if got.get(k) != want[k]][:3]
        return f"{name}: exit {r.returncode}, {r.stderr.decode('utf-8', 'replace').strip()[-160:]}, wrong {wrong}, more {[k for k in got if k not in want][:3]}"
    if password:
        r = subprocess.run([exe, "extract", archive, "-o", out / "bad", "-p", "no"], capture_output=True)
        if r.returncode == 0: return f"{name}: a wrong password was accepted"
    listing = subprocess.run([exe, "list", archive, *extra], capture_output=True)
    if listing.returncode: return f"{name}: list failed: {listing.stderr.decode('utf-8', 'replace')[-160:]}"
    return None


with ThreadPoolExecutor(6) as pool: bad = [r for r in pool.map(run, cases) if r]
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(bad))
print(f"{len(cases) - len(bad)} of {len(cases)} archives right")
shutil.rmtree(work, ignore_errors=True)
sys.exit(1 if bad else 0)
