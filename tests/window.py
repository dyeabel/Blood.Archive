"""The real window on the real desktop: dialogs of Windows, passwords, dropped files. It opens several windows for some seconds.

python -I tests/window.py [folder for the pictures]
"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "..", "blood-archive.exe")
WINDOW = os.path.join(HERE, "..", "blood-archive-desktop.exe")
TYPE_ABC = "key 65;key 66;key 67;key 13;wait 900"


def files(folder):
    return {os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/") for d, _, names in os.walk(folder) for n in names}


def told(*command):
    return subprocess.run([CLI, *command], capture_output=True, text=True, encoding="utf8").stdout


# name, archive to start with, steps, what must be so afterwards: (last title, files, folder) -> bool
CASES = [
    ("open", "", "click 180 60;dialog {}\\pack.zip;wait 500", lambda t, f, d: t.startswith("pack.zip")),
    ("password", "", "double 200 310;" + TYPE_ABC, lambda t, f, d: t.startswith("secret.7z")),
    ("wrong password first", "", "double 200 310;key 65;key 13;wait 900;" + TYPE_ABC, lambda t, f, d: t.startswith("secret.7z")),
    ("extract", "{}\\pack.zip", "click 60 60;dialog {}\\empty;wait 900", lambda t, f, d: "empty/numbers.txt" in f and "empty/a file.txt" in f),
    ("create", "", "click 200 246;click 280 60;click 800 655;dialog {}\\new.zip;wait 900", lambda t, f, d: "numbers.txt" in told("list", d + "/new.zip")),
    ("add", "{}\\pack.zip", "click 370 60;dialog {}\\docs\\extra.txt;wait 300;key 13;wait 900", lambda t, f, d: "extra.txt" in told("list", d + "/pack.zip")),
    ("drop", "", "drop {}\\pack.zip;wait 900", lambda t, f, d: t.startswith("pack.zip")),
    # The editor of this test is a script that changes the file at once.
    ("edit and save back", "{}\\pack.zip", "click 200 184;key 115;wait 5000;key 13;wait 1500", lambda t, f, d: "changed" in told("preview", d + "/pack.zip", "a file.txt")),
    ("rename", "", "click 200 215;key 113;key 88;key 13;wait 600", lambda t, f, d: "x.txt" in f),
    ("cancel", "", "click 180 60;dialog cancel;click 200 215", lambda t, f, d: t == "Blood.Archive"),
]


def run(case, root, pictures):
    name, start, steps, good = case
    home = os.path.join(root, name.replace(" ", "-"))
    work = os.path.join(home, "work")
    os.makedirs(os.path.join(home, "data"))
    os.makedirs(os.path.join(work, "docs"))
    if name == "extract": os.makedirs(os.path.join(work, "empty"))
    for n, text in (("a file.txt", "hello"), ("numbers.txt", "".join(f"{i}\n" for i in range(200000))), ("docs/b.txt", "b"), ("docs/extra.txt", "added")):
        open(os.path.join(work, n), "w").write(text)
    subprocess.run([CLI, "create", "pack.zip", "docs/b.txt", "a file.txt", "numbers.txt"], cwd=work, capture_output=True)
    subprocess.run([CLI, "create", "secret.7z", "numbers.txt", "--password", "abc"], cwd=work, capture_output=True)
    exe = shutil.copy(WINDOW, os.path.join(home, "window.exe"))
    editor = os.path.join(home, "editor.cmd")
    open(editor, "w").write("@ping -n 3 127.0.0.1 >nul\n@echo changed>>%1\n")
    json.dump({"updates": False, "folder": work, "editor": editor}, open(os.path.join(home, "data", "settings.json"), "w"))
    out = os.path.join(pictures, name.replace(" ", "-"))
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "window.ps1"),
                        "-Exe", exe, "-Out", out, "-Do", steps.replace("{}", work), "-With", start.replace("{}", work)],
                       capture_output=True, text=True, errors="replace", timeout=90)
    windows = [l.split("|") for l in r.stdout.splitlines() if "|True|BloodUiWindowClass|" in l]
    ok = "closed with 0" in r.stdout and "NO DIALOG" not in r.stdout and windows and good(windows[-1][3], files(work), work)
    return name, bool(ok), r.stdout


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        pictures = sys.argv[1] if len(sys.argv) > 1 else root
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda c: run(c, root, pictures), CASES))
    for name, ok, text in results:
        print("ok  " if ok else "BAD ", name)
        if not ok: print(text)
    bad = sum(not ok for _, ok, _ in results)
    print(f"{len(results) - bad} of {len(results)} right")
    sys.exit(bad > 0)
