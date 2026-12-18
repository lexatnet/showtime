[Select Language](index.md)
[Разработка](../index-en.md) >
[Release process description](index-en.md)


# Release process

The process is documented so that it can be carried out entirely by hand,
without scripts. The `scripts/release.py` script merely automates steps 1–6;
every script step has a manual command below.

A release is built **on the tag**: the artifact name comes from `git describe`,
so build after the tag exists.

The release build checks which version it is building: `--expect-version <tag>`
stops the build when HEAD is not on that tag (otherwise `git describe` yields
`<tag>-N-g<hash>`), and `scripts/release.py --build` additionally runs the
built artifact with `--version` and compares the output with the tag.

## 1. Preparation

- Make sure the working tree is clean: `git status`.
- Update the main branch: `git pull origin <main-branch>`.
- Run the tests: `pipenv run pytest -m "not build"`.
- Pick a tag following [semantic versioning](https://semver.org/):
  `v<MAJOR>.<MINOR>.<PATCH>[-alpha|-beta.N]`, e.g. `v0.0.2-alpha`.

## 2. Create the tag (script step: `--create-tag`)

```bash
git tag -a v0.0.2-alpha -m "Release v0.0.2-alpha"
```

## 3. Push the tag to the repository (script step: `--push-tag`)

```bash
git push origin v0.0.2-alpha
```

## 4. Build the linux version (script step: `--build`)

On a linux machine (details: [build](../build/index-en.md)):

```bash
pipenv run python scripts/build.py --target linux --expect-version v0.0.2-alpha
# or the wrapper (arguments are passed through)
./scripts/build-for-linux.sh --expect-version v0.0.2-alpha
```

Artifact: `dist/showtime-<version>.linux.x64.bin`, where `<version>` is the
output of `git describe --tags --match=v*` (on a tag it equals the tag, e.g.
`v0.0.2-alpha`). If the artifact is not version-named — build on the tag or
rename it manually to `showtime-<tag>.linux.x64.bin`.

Check before attaching: `dist/showtime-<tag>.linux.x64.bin --version`
prints `Showtime <version>` — the same version as in the file name.

## 5. Build the windows version (script step: `--build`)

Either option (details: [build](../build/index-en.md)):

- on a windows machine:

  ```bat
  pipenv run python scripts\build.py --target windows --expect-version v0.0.2-alpha
  ```

- on linux — cross-build via wine (requires `./scripts/setup-wine.sh`):

  ```bash
  pipenv run python scripts/build.py --target windows --expect-version v0.0.2-alpha
  ```

Artifact: `dist/showtime-<tag>.windows.x64.exe`.

## 6. Create the release and attach artifacts (script steps: `--create-release`, `--upload-artifacts`)

Manually — via the hosting web UI (gitflic):

1. Create a new release for the tag `v0.0.2-alpha` with a description of the
   changes (changelog: notable changes since the previous tag —
   `git log v<previous-tag>..v0.0.2-alpha --oneline`).
2. Attach the executables. Attachment naming convention:
   - for windows — `showtime-<tag>.windows.x64.exe`
   - for linux — `showtime-<tag>.linux.x64.bin`

## 7. Publish the release (script step: `--publish-release`)

Publish the release (in the web UI: turn the draft into a published release).
The release must become visible under the permanent link of the tag.

## Automation: scripts/release.py

The script performs steps 2–7 behind flags and does nothing without an
explicit flag:

```bash
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
pipenv run python scripts/release.py --tag v0.0.2-alpha --build
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-release --upload-artifacts --publish-release
```

- `--create-tag` — create an annotated tag (step 2);
- `--push-tag` — push the tag to `origin` (step 3);
- `--build` — build both platforms with a version check (steps 4–5): requires
  HEAD to be on the tag; passes `--expect-version <tag>` to `scripts/build.py`
  and, after the build, compares the artifact's `--version` output with the tag;
- `--create-release` — draft a release description from git log
  and open the release-creation page (step 6; on a hosting without an API
  the release is created manually);
- `--upload-artifacts` — list artifacts to attach manually and verify their
  names against the convention (step 6);
- `--publish-release` — remind the final publication checks (step 7).

Every step is idempotent and safe to re-run; the script does not perform
web-UI-privileged actions without confirmation.
