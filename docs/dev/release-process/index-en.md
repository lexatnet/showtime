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

The release is created through the public GitFlic REST API (`api.gitflic.ru`):
the web UI is needed once, to create a token.

1. Profile → Settings → API tokens → Create; scopes `PROJECT_READ` and
   `PROJECT_WRITE`.
2. Put the token into `~/.config/showtime/gitflic-token` (chmod 600) or into
   the `GITFLIC_TOKEN` environment variable; it never enters the repository.
3. The default project is `fract4lex/showtime`; another one is set with
   `GITFLIC_PROJECT=owner/project`.

The manual path without the script stays as before: create a release for the
tag `v0.0.2-alpha` in the web UI and attach the files. Attachment naming
convention:

- for windows — `showtime-<tag>.windows.x64.exe`
- for linux — `showtime-<tag>.linux.x64.bin`
- the `LICENSE` file (GPL-3.0) — together with the binaries.

The release title is `Showtime <version>` without the leading "v": "v" stays
only in the tag name (a git identifier), while the title carries the product
version. Attachment names are taken from `dist/` as is, without renaming:
their version has no "v" either and matches the `--version` output of the
built file.

A release has no draft state: a release created through the API is visible on
the project page immediately. Hence the order — build, verify, create, upload,
write the description.

## 7. Write the release description (script step: `--publish-release`)

There is no separate "publish" action: publishing is writing the description
that lists the attachments with their sizes and `sha256`. The script builds the
description (`git log <previous tag>..<tag>` plus the file table), sends it to
the API and compares what the server returns with the local text.

## Automation: scripts/release.py

The script performs steps 2–7 behind flags and does nothing without an
explicit flag:

```bash
# read-only: check the token and list the current releases
pipenv run python scripts/release.py --tag v0.0.2-alpha --list-releases

pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
pipenv run python scripts/release.py --tag v0.0.2-alpha --build
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-release --upload-artifacts --publish-release
```

- `--create-tag` — create an annotated tag (step 2);
- `--push-tag` — push the tag to `origin` (step 3);
- `--build` — build both platforms with a version check (steps 4–5): requires
  HEAD to be on the tag; passes `--expect-version <tag>` to `scripts/build.py`
  and, after the build, compares the artifact's `--version` output with the tag;
- `--list-releases` — read-only: the project's releases;
- `--create-release` — create the release for the tag through the API together
  with the source archive (step 6); if the release for the tag already exists,
  the step does nothing;
- `--upload-artifacts` — attach the artifacts and `LICENSE` (step 6).
  A same-named attachment is deleted first, so a re-run replaces the file
  instead of duplicating it. After the upload the size and `sha256` from the
  API response are compared — this verifies the result, not the status code.
  A file rejected by the type allowlist gets HTTP 415: for `LICENSE` this is a
  warning (upload it through the web UI), for artifacts it is an error;
- `--publish-release` — write the description with the attachment table (step 7);
- `--dry-run` — print the request plan without calling the API.

Network steps go through `scripts/gitflic_api.py`, a thin REST API client on
urllib with no external dependencies. Only the transport touches the network,
so the client is tested without calling the service (`tests/test_release.py`).
The service limit is 500 requests per hour; a full release fits in about ten.

Every step is idempotent and safe to re-run.
