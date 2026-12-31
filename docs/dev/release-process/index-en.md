[Select Language](index.md)
[Разработка](../index-en.md) >
[Release process description](index-en.md)


# Release process

The process is documented so that it can be carried out entirely by hand,
without scripts. The `scripts/release.py` script merely automates steps 1–6;
every script step has a manual command below.

A release is built **on the tag**: the artifact name comes from `git describe`,
so build after the tag exists.

The release build checks the version it builds: `--expect-version <tag>`
stops the build when HEAD is not on that tag (otherwise `git describe` gives
`<tag>-N-g<hash>`), and `scripts/release.py --build` additionally runs the
artifact twice: with `--version` (compared with the tag) and with a minimal
config — the app must reach the line `component release-smoke created`.
The second run catches packaging regressions: a file without the component
packages passes `--version` but dies with `ModuleNotFoundError` on start.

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
output of `git describe --tags --match=v*` without the leading "v": on the tag
`v0.0.2-alpha` the file is `showtime-0.0.2-alpha.linux.x64.bin`. If the
artifact is not version-named — build on the tag or rename it manually.

Check before attaching: `dist/showtime-<version>.linux.x64.bin --version`
prints `Showtime <version>` — the same version as in the file name (no "v").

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

  `build.py` takes wine 11 from `~/wine110` (the `setup-wine.sh` directory)
  and the `~/wine110-prefix` prefix itself, so manual exports are not needed;
  a system wine is used only when it is not older than wine 11 (details:
  [build](../build/index-en.md)).

Artifact: `dist/showtime-<version>.windows.x64.exe`.

## 6. Sign the artifacts (script step: `--sign-artifacts`)

The release is signed with a GPG detached signature over the `SHA256SUMS`
manifest:

```bash
pipenv run python scripts/release.py --tag v0.0.2-alpha --sign-artifacts
```

The step writes `dist/SHA256SUMS` (`<sha256>  <name>` lines, the `sha256sum`
format), signs it with the owner's key into `dist/SHA256SUMS.asc` and verifies
the signature right away. The key is the default secret `gpg` key or the one
named in `SHOWTIME_GPG_KEY` (id or e-mail); without a key the step fails with
a hint.

The signature is published as text: `--publish-release` appends a `Signature`
block with the key fingerprint, the manifest and the armored signature. It is
not an attachment because the GitFlic REST API rejects text files by its type
allowlist (HTTP 415); on GitHub the manifest and the signature are uploaded as
assets too.

Verification on the user's side — in the directory with the downloaded files:

```bash
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum -c SHA256SUMS
```

Compare the `key fingerprint` from the description with
`gpg --fingerprint <key>`; the key itself is published by the owner separately
(for instance in the README or on a keyserver) — otherwise the signature proves
integrity, not authorship.

## 7. Create the release and attach artifacts (script steps: `--create-release`, `--upload-artifacts`)

The release is created through the public GitFlic REST API (`api.gitflic.ru`):
the web UI is needed once, to create a token.

1. Profile → Settings → API tokens → Create; scopes `PROJECT_READ`,
   `PROJECT_WRITE` and `PROJECT_EDIT`. Creating a release is a write
   (`PROJECT_WRITE`: with `PROJECT_EDIT` alone the request returns HTTP 403,
   verified on a live release), while editing the description and attachments
   is an edit (`PROJECT_EDIT`). A full release needs both, so the three-scope
   set is the minimal working one.
2. Put the token into `~/.config/showtime/gitflic-token` (chmod 600) or into
   the `GITFLIC_TOKEN` environment variable; it never enters the repository.
3. The default project is `fract4lex/showtime`; another one is set with
   `GITFLIC_PROJECT=owner/project`.

The manual path without the script stays as before: create a release for the
tag `v0.0.2-alpha` in the web UI and attach the files. Attachment naming
convention:

- for windows — `showtime-<version>.windows.x64.exe`
- for linux — `showtime-<version>.linux.x64.bin`
  (`<version>` is the tag without the leading "v": `v0.0.6-alpha` → `0.0.6-alpha`)
- the `LICENSE` file (GPL-3.0) — together with the binaries.

The release title is `Showtime <version>` without the leading "v": "v" stays
only in the tag name (a git identifier), while the title carries the product
version. Attachment names are taken from `dist/` as is, without renaming:
their version has no "v" either and matches the `--version` output of the
built file.

A release has no draft state: a release created through the API is visible on
the project page immediately. Hence the order — build, verify, create, upload,
write the description.

## 8. Write the release description (script step: `--publish-release`)

There is no separate "publish" action: publishing is writing the description
that lists the attachments with their sizes and `sha256`. The script builds the
description (`git log <previous tag>..<tag>` grouped by Conventional Commits
type plus the file table), sends it to the API and compares what the server
returns with the local text.

The description is built as **HTML**, not markdown: the description field is a
GitFlic rich-text editor that stores the markup itself and collapses line
breaks in plain text. This was verified on previous releases: one markdown
description is wrapped in ```` ```plaintext ```` (hence shown as code), another
has its hashes escaped. The resulting HTML is written next to the artifacts
(`dist/release-<tag>.html`), so it can be reviewed before sending.

## Automation: scripts/release.py

The script performs steps 2–8 behind flags and does nothing without an
explicit flag:

```bash
# read-only: check the token and list the current releases
pipenv run python scripts/release.py --tag v0.0.2-alpha --list-releases

pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
pipenv run python scripts/release.py --tag v0.0.2-alpha --build
pipenv run python scripts/release.py --tag v0.0.2-alpha --sign-artifacts
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-release --upload-artifacts --publish-release
```

- `--create-tag` — create an annotated tag (step 2);
- `--push-tag` — push the tag to `origin` (step 3);
- `--build` — build both platforms with a version check (steps 4–5): requires
  HEAD to be on the tag; passes `--expect-version <tag>` to `scripts/build.py`
  and, after the build, compares the artifact's `--version` output with the tag
  and runs the artifact with a minimal config (line `component release-smoke
  created`); the cross artifact is not run — host builds only;
- `--list-releases` — read-only: the project's releases;
- `--create-release` — create the release for the tag through the API together
  with the source archive (step 7); if the release for the tag already exists,
  the step does nothing;
- `--upload-artifacts` — attach the artifacts and `LICENSE` (step 7).
  A same-named attachment is deleted first, so a re-run replaces the file
  instead of duplicating it. After the upload the size and `sha256` from the
  API response are compared — this verifies the result, not the status code.
  A file rejected by the type allowlist gets HTTP 415: for `LICENSE` this is a
  warning (upload it through the web UI), for artifacts it is an error;
- `--archive-rejected` — pack executables (windows `.exe`) into a zip before
  the upload: the REST API rejects them as is and accepts the archive;
- `--remove-attachment <name>` — delete a release attachment by name (a file
  uploaded by mistake, replacing a manually uploaded one);
- `--publish-github` — publish the release mirror on GitHub (see below);
- `--sign-artifacts` — sign the `SHA256SUMS` manifest with a GPG detached
  signature (step 6); the signature goes into the release description (see
  "Sign the artifacts");
- `--publish-release` — write the description with the attachment table and
  the `Signature` block (step 8);
- `--dry-run` — print the request plan without calling the API.

Service limitation: a Windows executable cannot be attached through the REST
API. The server detects the attachment type by content (`application/x-dosexec`
or `application/x-msdownload`) and answers HTTP 415 — renaming the file and
overriding `Content-Type` do not help, this was verified. The web UI form
accepts the same files, so `--upload-artifacts` uploads the linux artifact,
prints the `.exe` and `LICENSE` as a separate list and exits with code 1: they
are attached manually on the release page. The `--publish-release` description
table is built from the local files, so it is correct after the manual step.

When the manual step is unacceptable (a pipeline release, for instance), there
is `--archive-rejected`: the windows artifact is packed into
`showtime-<version>.windows.x64.zip` before the upload, and the API accepts
such a container. The price is an extra unpacking step for the user and a
non-uniform release series, so the mode is off by default.

Network steps go through `scripts/gitflic_api.py`, a thin REST API client on
urllib with no external dependencies. Only the transport touches the network,
so the client is tested without calling the service (`tests/test_release.py`).
The service limit is 500 requests per hour; a full release fits in about ten.

Every step is idempotent and safe to re-run.

## GitHub mirror

GitFlic is the primary release channel; GitHub receives the same files and the
same description.

1. The tag is pushed to the `github` remote separately (the owner changes
   history and remotes): `git push github v0.0.2-alpha`.
2. The token is a fine-grained personal access token with the Contents: read
   and write permission. In the GitHub UI:
   1. profile picture → **Settings** → **Developer settings** (bottom of the
      left sidebar) → **Personal access tokens** → **Fine-grained tokens** →
      **Generate new token**;
   2. **Resource owner** — the repository owner, **Repository access** →
      **Only select repositories** → `showtime`;
   3. **Permissions** → **Repository permissions** → **Contents**:
      **Read and write** (`Metadata: Read-only` is added automatically);
   4. **Generate token** and copy the value — it is shown only once.

   The fields can be pre-filled with a link (the repository still has to be
   selected):

   ```text
   https://github.com/settings/personal-access-tokens/new?name=showtime-release&target_name=lexatnet&expires_in=90&contents=write
   ```

   Put the token into `~/.config/showtime/github-token` (chmod 600) or into the
   `GITHUB_TOKEN` variable.
3. The mirror is published with the `--publish-github` step.

Differences from GitFlic: there is no attachment type restriction, so the
`.exe` uploads automatically and no manual step is needed. The step is
idempotent: a release for the tag is reused (its description is updated), and
assets with a matching size and `digest` are not re-uploaded. The default
repository is `lexatnet/showtime`, overridden by the `GITHUB_REPO` variable.
