[Language](index.md)
[Разработка](../index-en.md) >
[Build](index-en.md)


# Build

The project is built into a **single executable** (onefile) via PyInstaller.

- For linux: `dist/showtime-<version>.linux.x64.bin`
- For windows: `dist/showtime-<version>.windows.x64.exe`

## Tooling overview

| Tool | Purpose |
|---|---|
| `scripts/build.py` | Single build entry point: native or via wine |
| `scripts/setup-wine.sh` | Sets up a wine prefix for cross-building windows from linux |
| `scripts/build-for-linux.sh` | Legacy wrapper (linux, native) |
| `scripts/build-for-windows.bat` | Legacy wrapper (windows, native) |
| `tests/test_build.py` | Unit tests of the build logic + artifact smoke tests |

## What happens during a build

1. `build.py` determines the target platform (`--target`, defaults to the current OS).
2. Runs PyInstaller `--onefile` with the `src/main.py` entry point:
   - linux → native python from the venv
   - windows on windows → native python
   - windows on linux → wine prefix (see below)
3. The built binary is copied to `dist/` with a versioned name.
   The version comes from `git describe --tags --match=v*` (e.g.
   `0.0.1-alpha-39-g8bfcb2c`); without a tag — `dev`.
4. Plain `dist/showtime(.exe)` remains alongside — the raw PyInstaller
   output from which the versioned copy is made.

PyInstaller picks up dependencies from the environment it runs in:
on linux — from the pipenv venv (`pipenv install --dev`), in wine —
from wine-python (see `scripts/setup-wine.sh`).

## Quick build

```bash
pipenv install --dev          # once
pipenv run python scripts/build.py                # for the current OS
pipenv run python scripts/build.py --target linux
pipenv run python scripts/build.py --target windows
```

The `--no-rename` flag builds without the versioned copy (keeps only
`dist/showtime(.exe)`).

## Building for linux

On a linux machine:

```bash
pipenv run python scripts/build.py --target linux
# or the wrapper
./scripts/build-for-linux.sh
```

Requirements: python 3.14, pipenv, `pipenv install --dev`.

## Building for windows

### Option 1: on a windows machine (recommended for releases)

1. Install python (3.13+; the project is developed on 3.14) and pipenv.
2. Clone the repository, then:

   ```bat
   pipenv install --dev
   pipenv run python scripts\build.py --target windows
   ```

3. The artifact is `dist\showtime-<version>.windows.x64.exe`.

Same path via the wrapper: `scripts\build-for-windows.bat` (cmd).

> On windows python may be 3.13 — the code is compatible (see the note
> about string annotations below).

### Option 2: cross-build from linux via wine

Wine builds run python 3.13 inside a wine prefix. The whole environment
is set up by one script:

```bash
./scripts/setup-wine.sh
```

The script is idempotent (re-runs skip finished steps) and:

1. Creates a dedicated wine prefix `~/.showtime-wine` (the system
   `~/.wine` is not touched).
2. Installs python 3.13.7 (silent install from python.org).
   Python 3.14 does **not** install on wine 9 — wine 9 does not
   implement `KERNEL32.CopyFile2`, the installer crashes.
3. Installs pip. Standard `ensurepip` crashes on wine 9 for the same
   reason (`CopyFile2`), so the script downloads the pip wheel with the
   host python and unpacks it into wine-python's site-packages.
4. Installs pyinstaller.
5. Installs project dependencies: generates requirements from Pipfile
   (`pipenv requirements`) and installs them into wine-python.
6. Installs ICU DLLs (`icuuc.dll`, `icuin.dll`, `icu.dll`): wine < 11
   does not ship them, and Qt6Core.dll from PySide6 fails to load
   without them. The DLLs come from the
   [FaithLife-Community/icu](https://github.com/FaithLife-Community/icu/releases)
   release and are placed into the prefix's `system32`.

After setup, build with:

```bash
pipenv run python scripts/build.py --target windows
```

To check the prefix separately:

```bash
./scripts/setup-wine.sh   # a re-run prints the status of every step
```

#### Option 2a: wine 11 without sudo (for C-extension dependencies)

Since audio_stream (aubio) the system wine 9 is not enough: its builtin
`ucrtbase.dll` has stubs for some CRT functions. Importing a native
extension (aubio) crashes pyinstaller children with
`unimplemented function ucrtbase.dll.crealf`. The fix is wine ≥ 11
(implements the missing CRT math). Ubuntu 24.04 apt only has wine 9;
wine 11 installs from winehq **without sudo**:

```bash
mkdir -p ~/wine110 && cd ~/wine110
# winehq .deb: base URL — dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/
curl -sSL -O "https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-devel-amd64_11.17~noble-1_amd64.deb"
curl -sSL -O "https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-devel_11.17~noble-1_amd64.deb"
dpkg -x wine-devel-amd64_11.17*.deb .
dpkg -x wine-devel_11.17*.deb .
# binary: ~/wine110/opt/opt/wine-devel/bin/wine
```

NOTE: the `Filename:` in the winehq Packages index is relative to
`dists/<suite>/` — do NOT prepend `binary-amd64/` (you get NoSuchKey).
`~` in URLs is encoded as `%7E`.

Then a separate prefix for wine 11 (the old `~/.showtime-wine` stays
for wine 9):

```bash
export WINEPREFIX=~/wine110-prefix
export WINE=~/wine110/opt/opt/wine-devel/bin/wine
mkdir -p $WINEPREFIX && $WINE wineboot --init
```

Gotcha of the new "wow64" mode of wine 11 (a prefix without the 32-bit
half): `wineboot` creates `system32` but NOT `syswow64`, and starting
any PE looks for `syswow64\ntdll.dll` → `c0000135`. Workaround:

```bash
mkdir -p $WINEPREFIX/drive_c/windows/syswow64
cp $WINEPREFIX/drive_c/windows/system32/ntdll.dll \
   $WINEPREFIX/drive_c/windows/syswow64/ntdll.dll
```

Python 3.13 is installed **not with the MSI installer** (it is a 32-bit
PE and does not start in the new-wow64 mode: `ShellExecuteEx failed`)
but with the **embeddable zip**:

```bash
curl -sSL -o /tmp/py313embed.zip \
  "https://www.python.org/ftp/python/3.13.7/python-3.13.7-embed-amd64.zip"
unzip /tmp/py313embed.zip -d $WINEPREFIX/drive_c/Python313
# enable site-packages: uncomment 'import site' in python313._pth
sed -i 's/#import site/import site/' \
  $WINEPREFIX/drive_c/Python313/python313._pth
# pip:
curl -sSL -o $WINEPREFIX/drive_c/Python313/get-pip.py \
  https://bootstrap.pypa.io/get-pip.py
$WINE Z:\\...\\Python313\\python.exe get-pip.py
```

Dependencies: `pipenv requirements` (drop Linux-only packages —
`jeepney` etc., otherwise pip fails) → `python -m pip install -r`.

Prefix sanity check before building:

```bash
$WINE Z:\\...\\Python313\\python.exe -c "import aubio; print('ok')"
```

Then build:

```bash
export SHOWTIME_WINE_PREFIX=~/wine110-prefix
export PATH="$HOME/wine110/opt/opt/wine-devel/bin:$PATH"   # wine 11 first in PATH
pipenv run python scripts/build.py --target windows
```

`build.py` picks wine via `shutil.which("wine")` — PATH decides which
wine is used.

### Wine build environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SHOWTIME_WINE_PREFIX` | `~/.showtime-wine` | wine prefix path |
| `SHOWTIME_WINE_PYTHON_VERSION` | `3.13.7` | windows python version |
| `SHOWTIME_WINE_BUILD_DIR` | `~/.showtime-wine-build` | pyinstaller log and helper build script directory |

### Known wine quirks (gotchas)

These issues were discovered and worked around on wine 9.0 (Ubuntu) and
wine 11.17 (winehq .deb without sudo). On other wine versions the
behaviour may differ.

1. **`init_sys_streams: Invalid handle` when starting pyinstaller.**
   If pyinstaller.exe is started directly from a linux shell (especially
   with a pipe/redirect), the embedded python crashes while initializing
   the standard streams. Workaround in `build.py`: pyinstaller runs as
   a subprocess of wine-python itself, with its stdout/stderr redirected
   to a file by wine-python:
   `~/.showtime-wine-build/pyinstaller.log`.
2. **`ensurepip` crashes** (`CopyFile2`) — pip is installed by unpacking the wheel.
3. **Python 3.14 installer crashes** — 3.13 is used instead.
4. **Qt6Core.dll fails to load without ICU DLLs** — see setup-wine.sh step 6.
5. **Running the built .exe from a terminal** — the same stdout gotchas:
   to see exe output under wine, redirect it to a file (via wine-python
   subprocess), not a shell pipe. There is no such problem in a real
   windows console.
6. **The code must work on python 3.13.** Annotations with
   `TYPE_CHECKING` imports must be string annotations
   (`host: "Host"`, not `host: Host`) — on 3.14 annotations are lazy
   (PEP 649) and a non-string annotation passes, but on 3.13 it raises
   `NameError` at runtime inside the built exe.
7. **`unimplemented function ucrtbase.dll.crealf`** (wine 9, when
   importing native C-extensions — aubio etc.): the wine 9 builtin
   ucrtbase has stubs for part of the CRT. Fix: wine ≥ 11 (see option
   2a above). Do NOT force native ucrtbase via
   `WINEDLLOVERRIDES=ucrtbase=n` — wine's builtin libraries (sechost,
   ws2_32) require the builtin ucrtbase and everything breaks.
8. **`ShellExecuteEx failed: General failure` when running
   `Scripts\pyinstaller.exe` (or any pip-script)** — it is a zip-shim
   (exe wrapper of a pip script), `ShellExecuteEx` under wine has no
   association for it. Fix: call `python.exe -m PyInstaller` (see
   `build.py`), not `Scripts\*.exe`. Same for pip and other pip scripts.
9. **Wine 11 new-wow64: `syswow64\ntdll.dll` not found (c0000135)** —
   `wineboot --init` creates a prefix with `system32` only. Workaround:
   copy `ntdll.dll` from `system32` into a manually created
   `syswow64/` (see option 2a).
10. **MSI installers (python, others) do not start on new-wow64 wine 11**
    (`ShellExecuteEx failed`) — the installer is a 32-bit PE. Fix: for
    python — embeddable zip + get-pip (see option 2a); for others —
    find a zip distribution or install under wine 9.
11. **Which wine gets used** — `build.py` picks wine via
    `shutil.which("wine")`: the first in PATH. For wine 11 put
    `$HOME/wine110/opt/opt/wine-devel/bin` first in PATH and point
    `SHOWTIME_WINE_PREFIX` to the matching prefix. Mixing a prefix of
    one wine with the binary of another is a source of
    `init_sys_streams` and other mysterious crashes.

## Build smoke tests

Fast checks of the `build.py` logic run in the default suite:

```bash
pipenv run pytest tests/test_build.py -m "not build"
```

Artifact smoke tests are marked `build` and run explicitly:

```bash
pipenv run python scripts/build.py                 # build the artifact
pipenv run pytest tests/test_build.py -m build
```

They cover:
- the artifact's `--help` exits with code 0;
- a broken config → non-zero exit code + a validation error message
  (`components.type: Must be one of ...`).

The tests locate the freshest `dist/showtime-*.x64.(bin|exe)` themselves;
without an artifact they are skipped. The windows artifact is verified
only on a windows host; on linux you can check it manually via wine:

```bash
WINEPREFIX=~/.showtime-wine wine dist/showtime-<version>.windows.x64.exe \
    --config path/to/config.json
```

(When run from a terminal with a pipe you may hit `Invalid handle`; a
real windows console does not have this issue.)

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `wine: Unimplemented function KERNEL32.dll.CopyFile2` | wine 9 lacks CopyFile2 | use python 3.13 (`SHOWTIME_WINE_PYTHON_VERSION`), pip via wheel |
| `Fatal Python error: init_sys_streams: Invalid handle` | pyinstaller/exe started through a shell pipe | build via `build.py` (it already works around it), redirect exe output to a file |
| `DLL load failed while importing QtCore` | ICU DLLs missing | run `./scripts/setup-wine.sh` (ICU step) |
| exe immediately crashes with `NameError: name 'Host' is not defined` | non-string annotation with TYPE_CHECKING | make the annotation a string (`"Host"`) |
| `Build complete!` but no artifact | build ran in the wrong directory | run from the project root; `dist/` is created by PyInstaller |
| `unimplemented function ucrtbase.dll.crealf` (when building/importing aubio) | wine 9 builtin ucrtbase has CRT stubs | wine ≥ 11 (option 2a); do not force native ucrtbase |
| `ShellExecuteEx failed: General failure` on `Scripts\*.exe` | pip-script zip-shim, no association | call `python.exe -m <Module>` (`build.py` already does) |
| `failed to load ...syswow64\ntdll.dll` (wine 11, new prefix) | new-wow64: wineboot does not create syswow64 | copy `ntdll.dll` from `system32` into `syswow64` (option 2a) |
| MSI installer does not start (wine 11, new-wow64) | the installer is a 32-bit PE | python — embeddable zip + get-pip; others — install under wine 9 |
| aubio import fails only in the built exe | check that aubio native code got into the PKG | parse the CArchive: `b`-type entries `aubio\_aubio*.pyd` + `aubio_ledfx.libs\*.dll` |

## Release

Artifact naming convention (see the
[release process](../release-propcess/index.md)):

- `showtime-<tag>.windows.x64.exe`
- `showtime-<tag>.linux.x64.bin`

`build.py` names the artifact after `git describe`; for the name to
match the release tag, build on the tag (or use `--no-rename` and
rename manually).

* [Русский](index-ru.md)
