"""Damaged images, installers and RARs must give an error or some files, but never crash, hang or take much memory.

usage: hostile_images.py <blood-archive.exe> <folder of fixtures: *.xz, *.rar, *.7z> [seconds]
"""
import concurrent.futures, lzma, os, pathlib, random, shutil, struct, subprocess, sys, tempfile, time, zlib

fixtures = pathlib.Path(sys.argv[2])
seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 45
root = pathlib.Path(tempfile.mkdtemp(prefix="ba-hostile-images-"))
exe = str(shutil.copy(sys.argv[1], root / "blood.exe"))
samples = {f.stem: lzma.decompress(f.read_bytes()) for f in fixtures.glob("*.xz")}
samples |= {f.name: f.read_bytes() for e in ("*.rar", "*.7z") for f in fixtures.glob(e) if f.stat().st_size < 3_000_000}


def number(b, at):
    v = k = 0
    while at < len(b):
        c = b[at]
        v |= (c & 127) << k
        at += 1
        k += 7
        if c < 128: break
    return v, at


def headers(b):
    """Yields start and end of the header of each block of a RAR, and where its data ends."""
    at, new = (8, True) if b[6:7] == b"\x01" else (7, False)
    for _ in range(50):
        if at + 11 > len(b): return
        if new:
            size, p = number(b, at + 4)
            end = p + size
            kind, p = number(b, p)
            flags, p = number(b, p)
            if flags & 1: _, p = number(b, p)
            data = number(b, p)[0] if flags & 2 else 0
        else:
            flags, end = struct.unpack_from("<HH", b, at + 3)
            data = struct.unpack_from("<I", b, at + 7)[0] if flags & 0x8000 or b[at + 2] in (0x74, 0x7a) else 0
            if end < 7: return
            end += at
        yield at, end, end + data
        at = end + data


def mend(b):
    """Makes the checksums of the headers right again, so that the damage gets behind them."""
    new = b[6:7] == b"\x01"
    for at, end, _ in headers(b):
        if new: struct.pack_into("<I", b, at, zlib.crc32(b[at + 4:end]))
        else: struct.pack_into("<H", b, at, zlib.crc32(b[at + 2:end]) & 0xffff)
end = time.time() + seconds
bad = []


def worker(k):
    r = random.Random(k)
    n = 0
    names = sorted(samples)
    while time.time() < end:
        name = r.choice(names)
        b = bytearray(samples[name])
        used = [i for i in range(0, len(b), 512) if any(b[i:i + 512])]
        for _ in range(r.choice([1, 1, 2, 5, 20])):
            at = r.choice(used) + r.randrange(512)
            if at < len(b):
                b[at] = r.choice([0, 1, 255, 127, 128, r.randrange(256)])
        if name.endswith(".rar"):
            b = bytearray(samples[name])
            blocks = list(headers(b))
            for _ in range(r.choice([1, 1, 2, 4])):
                at, stop, last = r.choice(blocks)
                # The first bytes of the data choose how the rest is packed.
                where = r.choice([(at, stop), (stop, last), (stop, min(last, stop + 6))])
                if where[0] < min(where[1], len(b)): b[r.randrange(where[0], min(where[1], len(b)))] = r.choice([0, 1, 255, 127, 128, r.randrange(256), r.randrange(256)])
            if r.random() < 0.8: mend(b)
        if r.random() < 0.15:
            b = b[: r.randrange(len(b))]
        f = root / f"{k}-{name}"
        f.write_bytes(b)
        to = root / f"{k}-out"
        try:
            p = subprocess.run([exe, "extract", str(f), "-o", str(to), "--force", "--password", "unrar" if "crypted" in name else "password"], capture_output=True, timeout=20)
            if p.returncode not in (0, 1, 2):
                keep = pathlib.Path(tempfile.gettempdir()) / f"ba-crash-{k}-{n}-{name}"
                keep.write_bytes(b)
                bad.append((str(keep), p.returncode, p.stderr[-300:]))
        except subprocess.TimeoutExpired:
            keep = pathlib.Path(tempfile.gettempdir()) / f"ba-hang-{k}-{n}-{name}"
            keep.write_bytes(b)
            bad.append((str(keep), "hang", b""))
        shutil.rmtree(to, ignore_errors=True)
        n += 1
    return n


with concurrent.futures.ThreadPoolExecutor(6) as pool:
    total = sum(pool.map(worker, range(6)))
shutil.rmtree(root, ignore_errors=True)
print(f"{total} damaged files, {len(bad)} crashes or hangs")
for x in bad[:10]:
    print(x)
sys.exit(bool(bad))
