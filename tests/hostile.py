"""Runs the built blood-archive.exe on hostile, damaged and foreign archives.

python -I tests/hostile.py [blood-archive.exe] [rsarchive.exe]
RS.Archive is compared with only when it is there.
"""
import ctypes, gzip, io, os, random, shutil, stat, struct, subprocess, sys, tarfile, tempfile, unittest, warnings, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "blood-archive.exe"
RS = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "RS.Archive/target/release/rsarchive.exe"
SEVEN = Path("C:/Program Files/7-Zip/7z.exe")
BAD_NAMES = [
    "../evil.txt", "a/../../evil.txt", "..\\evil.txt", "/evil.txt", "\\evil.txt", "C:/evil.txt", "C:evil.txt",
    "//?/C:/evil.txt", "good.txt:evil", "NUL", "aux.txt", "sub/COM1.log", "COM\u00b9", "evil.", "evil ", "ev\nil",
    ".. /evil.txt",
]
# Names that Windows cannot store get other characters; the ones that lead out of the folder are refused.
REFUSED = 9
CHANGED = {"good.txt_evil", "_NUL", "_aux.txt", "sub/_COM1.log", "_COM\u00b9", "evil", "ev_il"}


def run(*args, cwd=None):
    r = subprocess.run([str(EXE), *map(str, args)], capture_output=True, timeout=60, cwd=cwd)
    return r.returncode, r.stdout.decode("utf8", "replace"), r.stderr.decode("utf8", "replace")


def tar_bytes(entries, **kw):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", **kw) as t:
        for name, data, *change in entries:
            i = tarfile.TarInfo(name)
            i.size = len(data)
            for key, value in (change[0] if change else {}).items():
                setattr(i, key, value)
            t.addfile(i, io.BytesIO(data))
    return out.getvalue()


def zip_bytes(entries, method=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as z:
        for name, data, *mode in entries:
            i = zipfile.ZipInfo("x")
            i.filename = name  # ZipInfo() would clean the name
            i.compress_type = method
            if mode:
                i.create_system, i.external_attr = 3, mode[0] << 16
            z.writestr(i, data)
    return out.getvalue()


def number(v):
    for more in range(8):
        if v < 1 << 7 * (more + 1):
            return bytes([0xFF00 >> more & 0xFF | v >> 8 * more]) + (v & (1 << 8 * more) - 1).to_bytes(more, "little")
    return b"\xff" + v.to_bytes(8, "little")


def sevenz_wrap(body, header):
    start = struct.pack("<QQI", len(body), len(header), zlib.crc32(header))
    return b"7z\xbc\xaf\x27\x1c\0\4" + struct.pack("<I", zlib.crc32(start)) + start + body + header


def sevenz_bytes(entries):
    """A 7z that stores its files one after another; a mode makes a link of Unix."""
    full = [e for e in entries if e[1]]
    order = full + [e for e in entries if not e[1]]
    body = b"".join(e[1] for e in full)
    h = b"\1"
    if full:
        h += b"\4\6\0\1\x09" + number(len(body)) + b"\0\7\x0b\1\0\1\1\0\x0c" + number(len(body)) + b"\0\x08\x0d" + number(len(full))
        h += b"\x09" + b"".join(number(len(e[1])) for e in full[:-1])
        h += b"\x0a\1" + b"".join(struct.pack("<I", zlib.crc32(e[1])) for e in full) + b"\0\0"
    h += b"\5" + number(len(order))
    flags = lambda bits: bytes(sum(b << 7 - i for i, b in enumerate(bits[k : k + 8])) for k in range(0, len(bits), 8))
    prop = lambda kind, data: bytes([kind]) + number(len(data)) + data
    empty = [not e[1] for e in order]
    if any(empty):
        h += prop(14, flags(empty)) + prop(15, flags([not e[0].endswith("/") for e in order if not e[1]]))
    h += prop(17, b"\0" + b"".join(e[0].encode("utf-16le") + b"\0\0" for e in order))
    h += prop(21, b"\1\0" + b"".join(struct.pack("<I", 0x8000 | e[2] << 16 if len(e) > 2 else 0x20) for e in order))
    return sevenz_wrap(body, h + b"\0\0")


def seven_zip(folder, names, *options):
    """What 7-Zip makes of the files."""
    for name, data in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    subprocess.run([str(SEVEN), "a", "-bso0", "-bsp0", *options, str(folder / "s.7z"), "."], cwd=folder, check=True)
    return (folder / "s.7z").read_bytes()


def rar3_bytes(name, data):
    """A RAR of version 2.9 with one stored file."""
    def header(b):
        return struct.pack("<H", zlib.crc32(b) & 0xFFFF) + b
    file = struct.pack("<BHHIIBIIBBHI", 0x74, 0x8000, 32 + len(name), len(data), len(data), 2, zlib.crc32(data), 0x5A000000, 29, 0x30, len(name), 0x20)
    return b"Rar!\x1a\x07\0" + header(struct.pack("<BHH6x", 0x73, 0, 13)) + header(file + name.encode()) + data + header(struct.pack("<BHH", 0x7B, 0x4000, 7))


@contextmanager
def open_alone(path):
    """Holds a file as most programs do: others may read it, but not rename or delete it."""
    fd = ctypes.windll.kernel32.CreateFileW
    fd.restype = ctypes.c_void_p
    handle = fd(str(path), 0x80000000, 1, None, 3, 0, None)
    assert handle != ctypes.c_void_p(-1).value
    try:
        yield
    finally:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="blood-archive-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.dest = self.dir / "box" / "dest"

    def extract(self, data, *args, dest=None):
        (self.dir / "x.bin").write_bytes(data)
        code, _, err = run("extract", self.dir / "x.bin", "-o", dest or self.dest, *args)
        self.assertIn(code, (0, 1), err)
        self.assertNotIn("blood trap", err)
        # Nothing but the archive and the target folder, and no temporary files.
        self.assertEqual({p.name for p in self.dir.iterdir()} - {"outside", "box"}, {"x.bin"})
        self.assertLessEqual({p.name for p in (self.dir / "box").glob("*")}, {"dest"})
        self.assertEqual([p for p in self.dest.rglob("*blood-tmp*")], [])
        return code, err

    def test_bad_names_do_not_block_the_other_files(self):
        entries = [("good.txt", b"good")] + [(n, b"evil") for n in BAD_NAMES] + [("sub/last.txt", b"last")]
        for data in (zip_bytes(entries), sevenz_bytes(entries), tar_bytes(entries), tar_bytes(entries, format=tarfile.GNU_FORMAT)):
            code, err = self.extract(data, "--overwrite")
            self.assertEqual(code, 1)
            self.assertEqual(err.count("skipped "), REFUSED + 1, err)  # and "evil " after "evil."
            self.assertEqual(snapshot(self.dest), {"good.txt": b"good", "sub/last.txt": b"last", **{n: b"evil" for n in CHANGED}})
            self.assertFalse(Path("C:/evil.txt").exists())

    def test_links_are_not_followed_or_made(self):
        link = {"type": tarfile.SYMTYPE, "linkname": "../../outside"}
        hard = {"type": tarfile.LNKTYPE, "linkname": "../../x.bin"}
        for data in (
            tar_bytes([("l", b"", link), ("l/evil", b"evil"), ("h", b"", hard), ("ok", b"ok")]),
            zip_bytes([("l", b"../../outside", stat.S_IFLNK | 0o777), ("l/evil", b"evil"), ("ok", b"ok")]),
            sevenz_bytes([("l", b"../../outside", stat.S_IFLNK | 0o777), ("l/evil", b"evil"), ("ok", b"ok")]),
        ):
            code, _ = self.extract(data, "--overwrite")
            self.assertEqual(code, 1)
            self.assertEqual(snapshot(self.dest), {"l/evil": b"evil", "ok": b"ok"})
            self.assertFalse(os.path.islink(self.dest / "l"))

    def test_junction_in_the_target_is_not_entered(self):
        outside = self.dir / "outside"
        outside.mkdir()
        self.dest.mkdir(parents=True)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.dest / "j"), str(outside)], check=True, capture_output=True)
        for data in (zip_bytes([("j/evil", b"evil"), ("ok", b"ok")]), sevenz_bytes([("j/evil", b"evil"), ("ok", b"ok")]), tar_bytes([("j/evil", b"evil"), ("ok", b"ok")])):
            code, err = self.extract(data, "--overwrite")
            self.assertEqual((code, list(outside.iterdir())), (1, []), err)
            self.assertEqual((self.dest / "ok").read_bytes(), b"ok")
        os.rmdir(self.dest / "j")

    def test_existing_files_stay_without_overwrite(self):
        for data in (zip_bytes([("a", b"new"), ("b", b"new")]), sevenz_bytes([("a", b"new"), ("b", b"new")]), tar_bytes([("a", b"new"), ("b", b"new")])):
            self.dest.mkdir(parents=True, exist_ok=True)
            (self.dest / "a").write_bytes(b"old")
            (self.dest / "b").unlink(missing_ok=True)
            self.assertEqual(self.extract(data)[0], 1)
            self.assertEqual(snapshot(self.dest), {"a": b"old"})
            self.assertEqual(self.extract(data, "--skip-existing")[0], 0)
            self.assertEqual(snapshot(self.dest), {"a": b"old", "b": b"new"})
            self.assertEqual(self.extract(data, "--overwrite")[0], 0)
            self.assertEqual(snapshot(self.dest), {"a": b"new", "b": b"new"})

    def test_same_name_twice(self):
        entries = [("Žába.txt", b"first"), ("žÁBA.TXT", b"second")]
        for data in (zip_bytes(entries), sevenz_bytes(entries), tar_bytes(entries)):
            self.assertEqual(self.extract(data, "--overwrite")[0], 1)
            self.assertEqual(list(snapshot(self.dest).values()), [b"first"])

    def test_file_in_the_place_of_a_folder(self):
        for data in (zip_bytes([("a", b"1"), ("a/b", b"2"), ("c", b"3")]), sevenz_bytes([("a", b"1"), ("a/b", b"2"), ("c", b"3")]), tar_bytes([("a", b"1"), ("a/b", b"2"), ("c", b"3")])):
            self.assertEqual(self.extract(data, "--overwrite")[0], 1)
            self.assertEqual(snapshot(self.dest), {"a": b"1", "c": b"3"})

    def test_bombs_stop_at_the_limit(self):
        for data in (zip_bytes([("ok", b"ok"), ("bomb", bytes(5_000_000))]), sevenz_bytes([("ok", b"ok"), ("bomb", bytes(5_000_000))]), tar_bytes([("ok", b"ok"), ("bomb", bytes(5_000_000))])):
            code, err = self.extract(data, "--max-size", "1")
            self.assertEqual(code, 1, err)
            self.assertNotIn("bomb", snapshot(self.dest))
            self.assertEqual(self.extract(data, "--max-size", "6", "--overwrite")[0], 0)
            (self.dest / "bomb").unlink()

    def test_zip_that_lies_about_a_size(self):
        data = bytearray(zip_bytes([("a", bytes(100_000))]))
        for at in (22, data.rindex(b"PK\x01\x02") + 24):
            struct.pack_into("<I", data, at, 10)
        self.assertEqual(self.extract(bytes(data))[0], 1)
        self.assertEqual(snapshot(self.dest), {})

    def test_unsupported_content_is_named(self):
        locked = bytearray(zip_bytes([("a", b"a")]))
        for at in (6, locked.rindex(b"PK\x01\x02") + 8):
            locked[at] |= 1
        self.assertIn("a password is needed", self.extract(bytes(locked))[1])
        files = [("a", b"a" * 99)]
        self.assertIn("a password is needed", self.extract(seven_zip(self.dir / "outside", files, "-pabc"))[1])
        for kind in (tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE):
            self.assertEqual(self.extract(tar_bytes([("dev", b"", {"type": kind})]))[0], 1)
        self.assertEqual(snapshot(self.dest), {})

    def test_not_an_archive(self):
        for data in (b"", b"PK", b"PK\x03\x04", b"PK\x05\x06", b"hello" * 500, bytes(511), b"\xff" * 5000, b"7z\xbc\xaf\x27\x1c\0\4", b"7z\xbc\xaf\x27\x1c" + bytes(99)):
            self.assertEqual(self.extract(data)[0], 1, data[:8])
        self.assertEqual(snapshot(self.dest), {})
        self.assertEqual(self.extract(zip_bytes([]))[0], 0)
        self.assertEqual(self.extract(tar_bytes([]))[0], 0)
        self.assertEqual(self.extract(sevenz_bytes([]))[0], 0)

    def test_long_and_deep_paths(self):
        name = "/".join(["folder-%03d" % i for i in range(60)]) + "/file.txt"
        for data in (zip_bytes([(name, b"deep")]), sevenz_bytes([(name, b"deep")]), tar_bytes([(name, b"deep")])):
            code, err = self.extract(data, "--overwrite")
            self.assertEqual(code, 0, err)
            with open("\\\\?\\" + str(self.dest / name).replace("/", "\\"), "rb") as f:
                self.assertEqual(f.read(), b"deep")

    def test_list_hides_control_characters(self):
        for data in (zip_bytes([("a\x1b[2Jb", b"")]), sevenz_bytes([("a\x1b[2Jb", b"")]), tar_bytes([("a\x1b[2Jb", b"")])):
            (self.dir / "x.bin").write_bytes(data)
            code, out, _ = run("list", self.dir / "x.bin")
            self.assertEqual((code, out.split()[-1]), (0, "a?[2Jb"))

    def test_damaged_archives_never_crash(self):
        rng = random.Random(int(os.environ.get("SEED", 1)))
        files = [("a.txt", b"text " * 400), ("b/r.bin", rng.randbytes(3000)), ("b/" + "n" * 150, b"x")]
        good = dict((n, d) for n, d, *_ in files)
        jobs = []
        packed = seven_zip(self.dir / "fuzz", files)
        shutil.rmtree(self.dir / "fuzz")
        for kind, data in (("zip", zip_bytes(files)), ("tar", tar_bytes(files)), ("7z", packed), ("7z-header", sevenz_bytes(files))):
            for i in range(300):
                if kind == "7z-header":
                    # With the right checksums, so that the damage gets as far as it can.
                    size, = struct.unpack_from("<Q", data, 12)
                    header = bytearray(data[32 + size :])
                    for _ in range(rng.choice((1, 1, 2, 5))):
                        header[rng.randrange(min(len(header), 90))] = rng.choice((rng.randrange(256), 0, 1, 255, 128))
                    jobs.append((kind, i, sevenz_wrap(data[32 : 32 + size], bytes(header[: rng.choice((None, None, rng.randrange(len(header))))]))))
                    continue
                bad = bytearray(data)
                if i % 3 == 0:
                    bad = bad[: rng.randrange(len(bad))]
                else:
                    for _ in range(rng.choice((1, 1, 4, 30))):
                        # Mostly in the headers, where the decisions are made.
                        at = rng.randrange(len(bad)) if i % 2 else max(0, len(bad) - 1 - rng.randrange(400)) if kind != "tar" else rng.randrange(512)
                        bad[at] = rng.randrange(256)
                jobs.append((kind, i, bytes(bad)))

        def one(job):
            kind, i, bad = job
            home = self.dir / f"{kind}{i}"
            home.mkdir()
            (home / "x.bin").write_bytes(bad)
            code, _, err = run("extract", home / "x.bin", "-o", home / "box" / "dest", "--max-size", "50")
            got = snapshot(home / "box" / "dest")
            wrong = [n for n, d in got.items() if kind in ("zip", "7z") and n in good and good[n] != d]
            stray = [p.name for p in home.iterdir() if p.name not in ("x.bin", "box")] + [p.name for p in (home / "box").glob("*") if p.name != "dest"]
            temp = [n for n in got if "blood-tmp" in n]
            return job[:2], code, err, wrong, stray, temp

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(one, jobs))
        bad = [r for r in results if r[1] not in (0, 1) or "trap" in r[2] or r[3] or r[4] or r[5]]
        self.assertEqual(bad, [])
        self.assertGreater(sum(r[1] == 1 for r in results), 700)

    def tree(self):
        src = self.dir / "src"
        (src / "sub" / "empty").mkdir(parents=True)
        (src / "a.txt").write_bytes(b"a\r\n")
        (src / "sub" / "žluťoučký kůň.txt").write_bytes("příliš".encode())
        (src / "sub" / "nothing").write_bytes(b"")
        (src / "sub" / ("n" * 180)).write_bytes(random.Random(2).randbytes(2_500_000))
        os.utime(src / "a.txt", (1_600_000_000, 1_600_000_000))
        return src

    def test_other_programs_read_our_archives(self):
        src = self.tree()
        for ext in ("zip", "7z", "tar"):
            archive = self.dir / f"ours.{ext}"
            code, _, err = run("create", archive, src)
            self.assertEqual(code, 0, err)
            for tool, args in ((SEVEN, ["x", archive, f"-o{self.dir / ('7' + ext)}", "-y"]), (RS, ["extract", archive, "-o", self.dir / ("r" + ext)]))[: 1 + RS.exists()]:
                r = subprocess.run([str(tool), *map(str, args)], capture_output=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for out in ("7" + ext, "r" + ext)[: 1 + RS.exists()]:
                self.assertEqual(snapshot(self.dir / out / "src"), snapshot(src))
                self.assertTrue((self.dir / out / "src/sub/empty").is_dir())
                self.assertEqual(int((self.dir / out / "src/a.txt").stat().st_mtime), 1_600_000_000, out)

    def test_we_read_archives_of_other_programs(self):
        src = self.tree()
        for ext in ("zip", "7z", "tar"):
            for name, cmd in (("seven", [SEVEN, "a", self.dir / f"seven.{ext}", src]), ("rs", [RS, "create", self.dir / f"rs.{ext}", src]))[: 1 + RS.exists()]:
                r = subprocess.run(list(map(str, cmd)), capture_output=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                out = self.dir / (name + "-" + ext)
                code, _, err = run("extract", self.dir / f"{name}.{ext}", "-o", out)
                self.assertEqual(code, 0, err)
                self.assertEqual(snapshot(out / "src"), snapshot(src))
                self.assertTrue((out / "src/sub/empty").is_dir())
                self.assertEqual(int((out / "src/a.txt").stat().st_mtime), 1_600_000_000, out.name)

    def test_every_method_of_7_zip(self):
        program = Path("C:/Windows/System32/notepad.exe").read_bytes()
        files = [("a.txt", b"some text " * 9000), ("p.exe", program), ("noise", random.Random(3).randbytes(200_000)), ("nothing", b""), ("one", b"1")]
        for i, options in enumerate((
            [], ["-mx=1"], ["-mx=9"], ["-mx=0"], ["-ms=off"], ["-m0=LZMA"], ["-m0=LZMA:lc=8:lp=0:pb=0"], ["-m0=LZMA:lc=0:lp=4:pb=4"], ["-m0=Deflate"],
            ["-mf=Delta:4"], ["-mf=ARM64"], ["-mf=BCJ"], ["-mf=BCJ2"], ["-mf=off", "-m0=LZMA2:d=64k"], ["-mhc=off"],
        )):
            folder = self.dir / "outside" / str(i)
            code, err = self.extract(seven_zip(folder, files, *options), "--overwrite")
            self.assertEqual(code, 0, (options, err))
            self.assertEqual(snapshot(self.dest), dict(files), options)

    def test_zip_oddities(self):
        entry = zip_bytes([("a", b"text " * 1000)])
        self.assertEqual(self.extract(b"#!/bin/sh\n" * 50 + entry)[0], 0)
        self.assertEqual(self.extract(zip_bytes([("b", b"text " * 1000)], zipfile.ZIP_LZMA))[0], 0)
        old = zip_bytes([("?", b"old name")]).replace(b"?", b"\x81")
        self.assertEqual(self.extract(old)[0], 0)
        self.assertEqual(snapshot(self.dest), {"a": b"text " * 1000, "b": b"text " * 1000, "\u00fc": b"old name"})

    def test_create_is_safe(self):
        src = self.tree()
        for ext in ("zip", "7z", "tar"):
            archive = src / f"self.{ext}"
            self.assertEqual(run("create", archive, src)[0], 0)
            first = archive.read_bytes()
            self.assertEqual(run("create", archive, src)[0], 1)
            self.assertEqual(archive.read_bytes(), first)
            self.assertEqual(run("create", archive, src, "--overwrite")[0], 0)
            self.assertNotIn(f"self.{ext}", run("list", archive)[1].split("\n", 1)[1])
            before = archive.read_bytes()
            self.assertEqual(run("create", archive, src, self.dir / "missing", "--overwrite")[0], 1)
            self.assertEqual(run("create", archive, src / "a.txt", src / "a.txt", "--overwrite")[0], 1)
            self.assertEqual(archive.read_bytes(), before)
            archive.unlink()
        self.assertEqual([p for p in src.rglob("*blood-tmp*")], [])

    def test_changing_keeps_what_is_there(self):
        # A program in front of a ZIP would be lost.
        archive = self.dir / "x.bin"
        for front in (b"MZ" + bytes(5000), b"#!/bin/sh\n"):
            data = front + zip_bytes([("a", b"a"), ("b", b"b")])
            archive.write_bytes(data)
            code, _, err = run("delete", archive, "a")
            self.assertEqual((code, archive.read_bytes()), (1, data), err)
        # `tar -r` puts the new version of a file behind the old one.
        archive.write_bytes(tar_bytes([("f", b"old"), ("g", b"g"), ("f", b"newer")]))
        code, _, err = run("rename", archive, "g", "h")
        self.assertEqual(code, 0, err)
        with tarfile.open(archive) as t:
            self.assertEqual([(m.name, t.extractfile(m).read()) for m in t], [("f", b"old"), ("h", b"g"), ("f", b"newer")])

    def test_parts_are_replaced_as_a_whole_or_not_at_all(self):
        archive = self.dir / "s.zip"
        for name in "ab":
            (self.dir / name).write_bytes(random.Random(name).randbytes(5000))
        self.assertEqual(run("create", archive, self.dir / "a", "--volume-size", "2K")[0], 0)
        old = snapshot(self.dir)
        # Another program reads the second part, and lets nobody rename it.
        with open_alone(self.dir / "s.zip.002"):
            self.assertEqual(run("create", archive, self.dir / "b", "--volume-size", "2K", "--overwrite")[0], 1)
        self.assertEqual(snapshot(self.dir), old)
        self.assertEqual(run("create", archive, self.dir / "b", "--volume-size", "2K", "--overwrite")[0], 0)
        self.assertEqual(run("test", self.dir / "s.zip.001")[0], 0)
        self.assertEqual(set(snapshot(self.dir)), set(old))

    def test_the_last_version_of_a_file_counts(self):
        entries = [("f.txt", b"old"), ("g", b"g"), ("f.txt", b"newer")]
        many = [("m/%d" % i, b"x" * 9) for i in range(300)]  # so that the versions are in the hands of several threads
        tar = tar_bytes(entries + many + entries[:1])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            archives = (tar, gzip.compress(tar), zip_bytes(entries + many + entries[:1]), sevenz_bytes(entries + many + entries[:1]))
        for data in archives:
            shutil.rmtree(self.dest, True)
            for option, name in (("--overwrite", "f.txt"), ("--overwrite", "f.txt"), ("--keep-both", "f (2).txt")):
                (self.dir / "x.bin").write_bytes(data)
                code, out, err = run("extract", self.dir / "x.bin", "-o", self.dest, "--entry", "f.txt", "--entry", "g", option)
                self.assertEqual((code, (self.dest / name).read_bytes()), (0, b"old"), err)
                self.assertIn("2 files (4 B), passed over 2 older versions", out)
            self.assertFalse((self.dest / "f (3).txt").exists())
            self.assertEqual(self.extract(data, "--overwrite")[0], 0)
            self.assertEqual((self.dest / "f.txt").read_bytes(), b"old")

    def test_a_file_that_was_packed_twice_stays(self):
        # `tar cf x.tar f f` of GNU stores the second one as a link to the first.
        for ending in ("", "gz"):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w:" + ending) as t:
                i = tarfile.TarInfo("f")
                i.size = 3
                t.addfile(i, io.BytesIO(b"abc"))
                i = tarfile.TarInfo("f")
                i.type, i.linkname = tarfile.LNKTYPE, "f"
                t.addfile(i)
            code, err = self.extract(out.getvalue(), "--overwrite")
            self.assertEqual((code, snapshot(self.dest)), (0, {"f": b"abc"}), err)

    def test_read_only_parts_are_replaced(self):
        archive = self.dir / "s.zip"
        (self.dir / "a").write_bytes(random.Random(1).randbytes(5000))
        self.assertEqual(run("create", archive, self.dir / "a", "--volume-size", "2K")[0], 0)
        names = set(snapshot(self.dir))
        for p in self.dir.glob("s.zip.*"):
            p.chmod(stat.S_IREAD)
        code, _, err = run("create", archive, self.dir / "a", "--volume-size", "2K", "--overwrite")
        self.assertEqual((code, set(snapshot(self.dir))), (0, names), err)

    def test_a_link_does_not_get_a_later_version(self):
        archive = self.dir / "x.bin"
        for ending in ("", "gz"):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w:" + ending) as t:
                for name, data, link in (("f", b"old", None), ("h", b"", "f"), ("f", b"newer", None)):
                    i = tarfile.TarInfo(name)
                    i.size = len(data)
                    if link:
                        i.type, i.linkname = tarfile.LNKTYPE, link
                    t.addfile(i, io.BytesIO(data))
            code, err = self.extract(out.getvalue(), "--overwrite")
            self.assertEqual((code, snapshot(self.dest)), (1, {"f": b"newer"}), err)
            self.assertIn("skipped h", err)

    def test_what_is_right_behind_the_program_counts(self):
        program = EXE.read_bytes()
        inner = zip_bytes([("inner", b"in a zip")])
        # Stored, so that one archive can be seen inside the other.
        rar = rar3_bytes("x.zip", inner)
        for data, want in (
            (program + rar, {"x.zip": inner}),
            (program + sevenz_bytes([("a", b"abc")]), {"a": b"abc"}),
            (program + zip_bytes([("x.rar", rar)]), {"x.rar": rar}),
            (program + zip_bytes([("a", b"abc")]), {"a": b"abc"}),
        ):
            shutil.rmtree(self.dest, True)
            code, err = self.extract(data)
            self.assertEqual((code, snapshot(self.dest)), (0, want), err)
            # The program would be lost.
            (self.dir / "new").write_bytes(b"new")
            self.assertEqual(run("update", self.dir / "x.bin", self.dir / "new")[0], 1)
            self.assertEqual((self.dir / "x.bin").read_bytes(), data)
            (self.dir / "new").unlink()

    def test_marks_in_a_program_are_no_archive(self):
        rar, seven = rar3_bytes("a", b"abc"), sevenz_bytes([("a", b"abc")])
        marks = b"Rar!\x1a\x07\x01\x00", b"Rar!\x1a\x07\x00", b"7z\xbc\xaf\x27\x1c", rar[:12], seven[:31]
        for mark in marks:
            for data in (b"MZ" + mark, b"MZ" + mark + bytes(600), b"MZ" + mark * 9 + b"\xff" * 40):
                code, err = self.extract(data)
                self.assertEqual(code, 1)
                self.assertIn("this is not an archive", err)
            shutil.rmtree(self.dest, True)
            code, err = self.extract(b"MZ" + mark + bytes(70) + rar)
            self.assertEqual((code, snapshot(self.dest)), (0, {"a": b"abc"}), err)
        # Only something that starts like a program is searched.
        self.assertEqual(self.extract(b"??" + bytes(600) + rar)[0], 1)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
