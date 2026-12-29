<p align="center"><img src=".github/assets/banner.png" alt="Blood.Archive: opens ZIP, 7z, RAR, ISO and more. Written in Blood, from window to LZMA."></p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-c4142e" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/Blood-0.0.26-c4142e" alt="Blood 0.0.26">
  <img src="https://img.shields.io/badge/size-2.6%20and%204.0%20MB-c4142e" alt="Two programs of 2.6 and 4.0 MB">
  <img src="https://img.shields.io/badge/license-MIT-c4142e" alt="MIT license">
</p>

<p align="center"><b>What happens when you write a whole archive manager in a language that is only at version 0.0.26?</b></p>

[Blood](https://github.com/anomalyco/blood) is a very young language. It had no library for 7z, RAR, ISO, CAB, MSI or WIM, and its ZIP library kept whole archives in memory. So this project wrote them: about 13,000 lines of formats and codecs, a window in Blood's own user interface, and a command line. The two programs need nothing else beside them.

It is a rewrite of [RS.Archive](https://github.com/dyeabel/RS.Archive), which does the same in Rust. That makes the two easy to compare, and the comparison is half the fun.

<p align="center"><img src=".github/assets/window.png" width="86%" alt="An open 7z archive with the details of the selected file"></p>

## What it can do

| | ZIP | 7z | TAR | TAR.GZ, .ZST, .XZ, .BZ2 | RAR | ISO, UDF, CAB, MSI, WIM |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Open and extract** | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Create** | ✓ | ✓ | ✓ | ✓ | with WinRAR | |
| **Add, update, rename, delete** | ✓ | ✓ | ✓ | ✓ | | |
| **Passwords** | ✓ | ✓, names too | | | ✓ | |

- **The disk and the archives in one window.** Walk through folders, open an archive like a folder, and go on into the archive inside it.
- **Programs that unpack themselves.** An `.exe` with a ZIP, 7z or RAR in it can be read without starting it: choose **Open as Archive** in its menu, or press Ctrl+Enter. It cannot be changed.
- **Edit in place.** Open a file from an archive in your editor. When you save it, it can go back into the archive.
- **Many at once.** Extract a pile of archives in one go, each into its own folder.
- **Explorer.** Nine commands in the right-click menu. They are off until you turn them on in the installer or in Settings, and turning them off removes them again.
- **Leaves no mess.** Files are written under a temporary name first. A damaged archive or a cancelled job leaves no half files behind. An archive in parts is replaced as a whole or not at all; if the power fails in between, the old parts are still there as `….001.old`.
- **Careful with strangers.** Names that lead out of the folder are refused, links are not followed, and an archive that unpacks to far too much is stopped.

| | |
|:---:|:---:|
| <img src=".github/assets/create.png" alt="Creating a 7z archive with a password"> | <img src=".github/assets/several.png" alt="Extracting several archives, one of which needs a password"> |
| Creating a 7z with a password and hidden names | Several archives in one go |
| <img src=".github/assets/work.png" alt="Extracting, with the progress at the bottom"> | <img src=".github/assets/main-light.png" alt="The same window in light colours"> |
| Work goes on at the bottom while you look around | Dark or light |

## Is it fast?

<p align="center"><img src=".github/assets/speed.png" alt="Bar charts of time and peak memory of Blood.Archive, RS.Archive and 7-Zip"></p>

<details>
<summary><b>All numbers, also the ones where it loses</b></summary>

<br>

Seconds / peak memory in MB, on a Ryzen 5 7600 with 12 threads. Extraction is the better of two runs, creation one run.

| | Blood.Archive | RS.Archive | 7-Zip |
|---|---:|---:|---:|
| Create ZIP, 5,000 small files | **0.27** / 20 | 0.35 / 19 | 0.42 / 76 |
| Extract ZIP, 5,000 small files | **0.78** / 12 | 0.92 / 35 | 1.97 / 9 |
| Create 7z, 5,000 small files | **2.05** / 303 | 8.98 / 104 | 6.85 / 202 |
| Extract 7z, 5,000 small files | 2.25 / 41 | 2.28 / 125 | **1.89** / 65 |
| Create ZIP, one 300 MB file | **0.96** / 47 | 3.36 / 10 | 11.85 / 21 |
| Extract ZIP, one 300 MB file | 0.33 / 6 | **0.28** / 9 | 0.56 / 9 |
| Create 7z, one 300 MB file | **5.36** / 576 | 8.29 / 1,284 | 5.80 / 1,281 |
| Extract 7z, one 300 MB file | 0.73 / 38 | 0.27 / 521 | **0.26** / 453 |

- The 7z of the small files has 5.7 MB here, 5.4 MB from RS.Archive and 6.2 MB from 7-Zip. That of the large file has 166.8, 166.0 and 165.9 MB.
- RS.Archive waits until a new archive is safely on the disk and Blood.Archive does not, which helps it when creating.
- A large 7z is unpacked by one thread here and by several in the others. That is slower, but takes a tenth of the memory.
- Creating a 7z takes more memory with every thread.

`python -I tests/speed.py` measures it again on your computer.

</details>

### The trick with the memory

The first version read the whole archive into memory, unpacked it there, and needed 685 MB for a ZIP with one file of 300 MB. Now the same job takes **6 MB**. Nothing about the language changed: Deflate never looks back further than 32 KB, so that is all that has to stay in memory.

```mermaid
flowchart LR
    A[(Archive)] -->|64 KB at a time| B[Decrypt]
    B --> C[Decode]
    C <-->|looks back| W[Last 32 KB]
    C --> D[Check]
    D -->|straight to the disk| E[(File)]
```

Creating works the other way round: a file is cut into pieces that all threads pack at once. Every piece knows the 32 KB before it, so the cuts cost next to nothing.

## Try it

From the [latest release](https://github.com/dyeabel/Blood.Archive/releases/latest), take

- **`…-setup.exe`** to install it for yourself, without administrator rights, or
- **`…-portable.zip`** to unpack it anywhere. Nothing gets installed.

The programs are not signed, so Windows may warn before the first start.

Or build it yourself:

1. Unpack `blood-0.0.26-windows-x86_64.zip` from [Blood's releases](https://github.com/anomalyco/blood/releases/tag/v0.0.26) so that `.tools/blood/bin/blood.exe` exists.
2. Put Clang 23 into `.tools/llvm`, so that `.tools/llvm/bin` holds `clang.exe` and `lld-link.exe`. The Windows SDK is needed as well.
3. In Git Bash:

```sh
. ./env.sh
blood build arccli.main -o blood-archive.exe
blood build arcwin.main -o blood-archive-desktop.exe
```

The first build of the window fetches Blood's user interface from its repository.

```sh
blood-archive create backup.7z folder --password secret --verify
blood-archive list backup.7z --password secret
blood-archive update photos.zip D:/Photos
blood-archive extract disc.iso -o disc
```

`--help` explains every command. When an archive has several versions of a file, the last one is extracted. The exit code is 0 when everything was done, 1 when something failed or was skipped, and 2 for wrong usage.

With a folder `data` next to it, the program is portable and keeps its settings there. Otherwise they are in `%LOCALAPPDATA%\Blood.Archive`. Unless you turn it off in Settings, the window looks for a new version in this repository when it starts.

## How do you know it works?

Home-made codecs deserve some distrust, so they are checked against programs that have done this for decades.

| Check | |
|---|---|
| Archives by other programs, in every supported method, nine of them by WinRAR 7.30, and programs that unpack themselves | 64 of 64 come out unchanged |
| Archives made here, read by 7-Zip, Python and others | 48 of 48 |
| Filters of 7z and XZ | 27 of 27 |
| Images, installers and RAR samples against RS.Archive | 23 of 23 the same |
| Damaged at random | 9,905 files, no crash and no hang |
| The real window, driven by messages | 10 of 10 jobs |

**Not proven yet:** some rare kinds of RAR for want of samples (PPMd and filters of RAR 3, the ARM filter of RAR 5, the method of RAR 7 for huge dictionaries), dragging files out of the window, the menu in Explorer in daily use, and an update over the network.

```sh
bash tests/both.sh             # builds both programs and runs the unit tests
python -I tests/formats.py     # needs 7-Zip
python -I tests/hostile.py     # hostile and damaged archives, needs 7-Zip
python -I tests/writing.py     # needs 7-Zip, and RS.Archive built in the folder next to this one
python -I tests/window.py      # opens real windows for half a minute
```

The other files in `tests` say at the top what they need.

> [!WARNING]
> Blood changes without looking back and calls its own Windows support experimental. A newer version may not build this code. For everyday work, [RS.Archive](https://github.com/dyeabel/RS.Archive) is the safer choice.

## A look inside

```
app/      the library: formats, codecs, extraction, creation, changes
cli/      the command line
window/   the window
  model, act             what is shown and what a click changes
  view, forms, look      the drawing
  main, work             the loop, and the threads that do the work
  system, explorer       Windows: dialogs, the Recycle Bin, the menu of Explorer
tests/    checks against 7-Zip, Python and RS.Archive
```

The library never touches Windows by itself: it asks for what it needs through services, and `model` and `act` know nothing about files or drawing. That is why whole jobs with clicks and keys can be tested without a window.

## Credits and licence

Made by dyeabel, after [RS.Archive](https://github.com/dyeabel/RS.Archive), which grew out of [RustyRAR](https://github.com/Sujalx77/Rustyrar) by Sujalx7. Released under the [MIT License](LICENSE).

PPMd follows the design of Dmitry Shkarin. The RAR decoder follows the UnRAR source, whose licence asks for this paragraph:

> UnRAR source code may be used in any software to handle RAR archives without limitations free of charge, but cannot be used to develop RAR (WinRAR) compatible archiver and to re-create RAR compression algorithm, which is proprietary. Distribution of modified UnRAR source code in separate form or as a part of other software is permitted, provided that full text of this paragraph, starting from "UnRAR source code" words, is included in license, or in documentation if license is not available, and in source code comments of resulting package.
