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
| `scripts/build-for-linux.sh` | Wrapper over `scripts/build.py` (linux, native; arguments are passed through) |
| `scripts/build-for-windows.bat` | Wrapper over `scripts/build.py` (windows, native) |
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
   The same version is baked into the artifact (`src/app/_build_version.py`,
   git-ignored) and is printed by the binary on `--version`:
   `dist/showtime --version` → `Showtime 0.0.1-alpha-39-g8bfcb2c`.
4. Plain `dist/showtime(.exe)` remains alongside — the raw PyInstaller
   output from which the versioned copy is made.

PyInstaller picks up dependencies from the environment it runs in:
on linux — from the pipenv venv (`pipenv install --dev`), in wine —
from wine-python (see `scripts/setup-wine.sh`).

Anything imported at runtime must live in Pipfile `[packages]`, not only in
`[dev-packages]`: the linux build runs from a venv with dev packages and
hides a forgotten runtime dependency, while the windows build installs only
`[packages]` — the module is missing from the artifact and the import fails
with `ModuleNotFoundError` (a missing `pygments` silently broke the
component edit form via the `component_form` import).
`tests/test_runtime_dependencies.py` guards this.

## Quick build

```bash
pipenv install --dev          # once
pipenv run python scripts/build.py                # for the current OS
pipenv run python scripts/build.py --target linux
pipenv run python scripts/build.py --target windows
```

The `--no-rename` flag builds without the versioned copy (keeps only
`dist/showtime(.exe)`).

The `--expect-version <tag>` flag is for release builds: when `git describe`
does not equal the tag (HEAD moved past it), the build fails before PyInstaller
instead of producing an artifact versioned `<tag>-N-g<hash>`.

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

The whole environment is set up by one script:

```bash
./scripts/setup-wine.sh
```

The script is idempotent (re-runs skip finished steps) and by default
(`SHOWTIME_WINE_VERSION=11`) installs **wine 11 without sudo** — its
builtin ucrtbase implements the CRT math missing in wine 9 (see
gotchas, item 7), so aubio and other C-extensions only build on
wine ≥ 11:

1. Downloads the winehq `.deb` (no sudo) and unpacks it with `dpkg -x`
   into `~/wine110`; the binary `~/wine110/opt/opt/wine-devel/bin/wine`
   is put first in PATH — wineboot/wine/wineserver/winepath are used
   from it. The version is verified (protection against mixing a wine
   binary with another version's prefix, gotchas, item 11).
2. Creates a dedicated wine prefix `~/wine110-prefix` (the system
   `~/.wine` is not touched) and applies the new-wow64 fix: copies
   `ntdll.dll` from `system32` to `syswow64` (gotchas, item 9).
3. Installs python 3.13.7 with the **embeddable zip** into
   `C:\Python313` — the MSI installer does not start on new-wow64
   wine 11 (gotchas, item 10); enables `import site` in
   `python313._pth`. Python 3.14 is not used — it does not install
   under wine.
4. Installs pip via `get-pip.py`.
5. Installs pyinstaller (`python -m pip install`; `Scripts\*.exe` is a
   zip-shim that ShellExecuteEx under wine cannot run — gotchas,
   item 8) and the project dependencies (requirements are generated
   from Pipfile via `pipenv requirements`).
6. ICU DLLs (`icuuc.dll`, `icuin.dll`, `icu.dll`) are not needed:
   wine 11 ships them itself (on wine 9 the script installs them from
   the [FaithLife-Community/icu](https://github.com/FaithLife-Community/icu/releases)
   release).

After setup, a single command is enough:

```bash
pipenv run python scripts/build.py --target windows
```

`build.py` takes wine 11 from `SHOWTIME_WINE110_DIR` (`~/wine110`) and the
`~/wine110-prefix` prefix itself; a system wine from PATH is used only when
its major version is not below 11 (otherwise it fails with a hint about
`ucrtbase.crealf`). `SHOWTIME_WINE_PREFIX` overrides the prefix,
`SHOWTIME_WINE_VERSION=9` restores the old system-wine path.

For the system wine 9 (the old path, no aubio): `sudo apt install wine`,
then `SHOWTIME_WINE_VERSION=9 ./scripts/setup-wine.sh` — prefix
`~/.showtime-wine`, python via the MSI installer, pip by unpacking the
wheel (`ensurepip` crashes: `KERNEL32.CopyFile2` is not implemented),
ICU DLLs installed separately.

To check the prefix separately:

```bash
./scripts/setup-wine.sh   # a re-run prints the status of every step
```

### Wine build environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SHOWTIME_WINE_VERSION` | `11` | wine version: `11` (winehq .deb without sudo) or `9` (system) |
| `SHOWTIME_WINE_PREFIX` | `11`: `~/wine110-prefix`, `9`: `~/.showtime-wine` | wine prefix path |
| `SHOWTIME_WINE_PYTHON_VERSION` | `3.13.7` | windows python version |
| `SHOWTIME_WINE110_DIR` | `~/wine110` | unpacked wine 11 directory |
| `SHOWTIME_WINE_WINEHQ_VERSION` | `11.17~noble-1` | winehq package version (`~` is encoded as `%7E` in URLs) |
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
   ucrtbase has stubs for part of the CRT. Fix: wine ≥ 11 (setup-wine.sh
   installs it by default). Do NOT force native ucrtbase via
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
   `syswow64/` (see setup-wine.sh (wine 11)).
10. **MSI installers (python, others) do not start on new-wow64 wine 11**
    (`ShellExecuteEx failed`) — the installer is a 32-bit PE. Fix: for
    python — embeddable zip + get-pip (see setup-wine.sh (wine 11)); for others —
    find a zip distribution or install under wine 9.
11. **Which wine gets used** — with `SHOWTIME_WINE_VERSION=11` (the default)
    `build.py` takes wine 11 straight from `SHOWTIME_WINE110_DIR`
    (`~/wine110`) with the `~/wine110-prefix` prefix, no PATH setup needed;
    a system wine from PATH is used only when it is not older than 11.
    Mixing a prefix of one wine with the binary of another is a source of
    `init_sys_streams` and other mysterious crashes.
12. **Data files read by code relative to `__file__`** (e.g.
    `app/ui/tokens.py` reads `docs/dev/design/tokens.json`): a onefile
    exe has no such paths — the code must resolve them via
    `sys._MEIPASS` (as a candidate, not a crash: see `tokens.py`,
    `i18n.py`, `theme.py`), and `build.py` must put the file into the
    bundle via `--add-data ...;docs/dev/design`. Add every such file to
    BOTH branches of `pyinstaller_command` (linux and wine).
13. **Modules imported lazily or via a dynamic importlib do not get
    into the bundle automatically.** PyInstaller only sees the top-level
    imports of the entry point. `soundcard` (WASAPI loopback capture in
    audio_stream) is imported inside a function, and its backend
    (`mediafoundation`/`pulseaudio`) via importlib: without explicit
    `--hidden-import soundcard soundcard.mediafoundation
    soundcard.pulseaudio aubio` the exe dies with `ModuleNotFoundError`
    when a real capture source is selected. Add hiddenimports to BOTH
    branches of `pyinstaller_command` AND to the `build-win.py` template.
14. **Wine-prefix dependencies are installed once at setup time.**
    setup-wine.sh installs into `C:\\Python313` whatever the Pipfile had
    at setup moment; a new Pipfile dependency does NOT reach an existing
    prefix — the hiddenimport logs `ERROR: Hidden import '...' not found`
    (non-fatal, but the module is missing from the bundle). Workaround:
    install manually with `WINEPREFIX=~/wine110-prefix wine
    C:\\Python313\\python.exe -m pip install <pkg>` and rebuild; a fresh
    prefix picks it up on its own.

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
WINEPREFIX=~/wine110-prefix ~/wine110/opt/opt/wine-devel/bin/wine \
    dist/showtime-<version>.windows.x64.exe \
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
| `unimplemented function ucrtbase.dll.crealf` (when building/importing aubio) | wine 9 builtin ucrtbase has CRT stubs | wine ≥ 11 (setup-wine.sh, wine 11); do not force native ucrtbase |
| `ShellExecuteEx failed: General failure` on `Scripts\*.exe` | pip-script zip-shim, no association | call `python.exe -m <Module>` (`build.py` already does) |
| `failed to load ...syswow64\ntdll.dll` (wine 11, new prefix) | new-wow64: wineboot does not create syswow64 | copy `ntdll.dll` from `system32` into `syswow64` (setup-wine.sh, wine 11) |
| MSI installer does not start (wine 11, new-wow64) | the installer is a 32-bit PE | python — embeddable zip + get-pip; others — install under wine 9 |
| aubio import fails only in the built exe | check that aubio native code got into the PKG | parse the CArchive: `b`-type entries `aubio\_aubio*.pyd` + `aubio_ledfx.libs\*.dll` |
| `ModuleNotFoundError: No module named 'app.lib.component.<type>'` when the built file starts | component classes are resolved by strings from the registry, pyinstaller sees no static imports | the build command needs `--collect-submodules app.lib.component` and `--paths src`; the `app` package itself is visible to the build only with `PYTHONPATH=src` (`build.py` sets both) |

## Release

Artifact naming convention (see the
[release process](../release-process/index.md)):

- `showtime-<version>.windows.x64.exe`
- `showtime-<version>.linux.x64.bin`

`<version>` is the tag without the leading "v" (`v0.0.6-alpha` → `0.0.6-alpha`).

`build.py` names the artifact after `git describe`; for the name to
match the release tag, build on the tag (or use `--no-rename` and
rename manually).

* [Русский](index-ru.md)
