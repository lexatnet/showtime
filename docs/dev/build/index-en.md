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

### Wine build environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SHOWTIME_WINE_PREFIX` | `~/.showtime-wine` | wine prefix path |
| `SHOWTIME_WINE_PYTHON_VERSION` | `3.13.7` | windows python version |
| `SHOWTIME_WINE_BUILD_DIR` | `~/.showtime-wine-build` | pyinstaller log and helper build script directory |

### Known wine quirks (gotchas)

These issues were discovered and worked around on wine 9.0 (Ubuntu).
On other wine versions the behaviour may differ.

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

## Release

Artifact naming convention (see the
[release process](../release-propcess/index.md)):

- `showtime-<tag>.windows.x64.exe`
- `showtime-<tag>.linux.x64.bin`

`build.py` names the artifact after `git describe`; for the name to
match the release tag, build on the tag (or use `--no-rename` and
rename manually).

* [Русский](index-ru.md)
