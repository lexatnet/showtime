[Select Language](index.md)
[User guide](../index-en.md) >
[Shareable bundle](index-en.md)


# Shareable bundle

A bundle is a folder you can hand to another person and open as a config.
It contains no absolute paths, so it survives the move to another machine
and never writes outside its own directory.

```
my-bundle/
  config.json      application config + format_version field
  metadata.json    slide tags and ratings (read-only)
  slides/          the pictures of the bundle
```

A ready example lives in `examples/bundle-basic`.

## How to open

```
showtime --bundle /path/to/my-bundle
showtime -c /path/to/my-bundle          # a directory in -c is a bundle too
```

If the bundle contains code, the application asks for consent (see below).
The schema editor (`--edit`) does not open bundles yet: edit `config.json`
inside the bundle directly.

## Format

- `format_version` is a required integer field in `config.json`. Version
  `1` is supported; any other version is a clear error rather than a silent
  ignore.
- `config.json` is a regular showtime config (components, connections,
  `queue`).
- `metadata.json` is required; a missing file is an error at open time.
  Tags and ratings inside refer to slides by paths **relative to the bundle
  root** (`slides/s01.png`), which keeps the file portable.
- Component paths (`slides_source_folder.path`, `metadata_json.path`) are
  relative to the root as well.

## What is rejected

The bundle refuses to open when the config points at:

- an absolute path (`/home/user/photos`) or a `~` path;
- a path outside the bundle root — including `../` and a symlink leading
  out;
- a missing slides directory, `metadata.json` or code file.

The message names the component and the field, so the fix is obvious. A
regular config (not a bundle) keeps supporting absolute paths as before.

## Read-only metadata

By default the bundle writes nothing: ratings and tags are not saved. On a
save attempt the UI shows a "Read-only package" message and the metadata
store refuses the write in the log. The dock layout (`docks`) is not saved
into a bundle either.

## Code in a bundle and consent

Code means files the application executes as programs:

- `hooks` values ending in `.py` (`components[*].hooks`);
- shortcut scripts `main_window.shortcuts[*].script` ending in `.py`;
- the controller module `components[*].controller` — it always needs consent,
  like any other code.

Inline hooks (script text inside the config) run in the expression sandbox
and are not listed as files — they are part of `config.json`.

Rules:

- when a bundle is opened, the application lists the code files with their
  sizes and asks for permission;
- the consent fingerprint covers the contents of `config.json` **and** every
  code file: editing any of them requires a new confirmation on the next
  start;
- declining means restricted mode: the declarative part (queue, playback,
  metadata) works, code files are not loaded;
- an answer is remembered with the "Remember this decision for this
  configuration" checkbox — both yes and no; the store lives in the user
  config directory (`code-consent.json`), not in the bundle, so a bundle
  cannot grant itself permission; revoke with `--consent forget <path|all>`;
- in window mode the "Code execution…" context-menu item shows and changes
  remembered decisions (its actions take effect from the next launch), and
  restricted mode is marked by a "code disabled" suffix in the window title;
- `--allow-code` grants consent without a prompt (non-interactive runs);
- `--no-scripts` forbids everything executable, including inline hooks and
  shortcut scripts; it wins over `--allow-code`;
- with code present, no GUI and no TTY is an explicit error: silently
  running the code or silently disabling it are both unacceptable.

A regular config with code files obeys the same gate. The exception is a
config in the installation directory (next to the application): that is a
trusted location, no prompt is shown.

## What consent does not guarantee

Consent is a permission, not an isolation boundary:

- an allowed file runs inside the application process with full access to
  your files and the network;
- inline expressions are limited by the AST validator, but that is a filter,
  not a sandbox: a `while` loop can hang the interface;
- there is no bundle signature: a remembered decision is bound to the
  contents of the config and code files, not to the bundle origin; once the
  files change, the prompt returns.

Do not open a bundle of unknown origin: the declarative part is safe, the
code in it is an ordinary program.

## Version limits

- A bundle is a folder; zip archives are not supported.
- Remembered decisions live in the user config directory (`code-consent.json`), not in the bundle: a bundle cannot grant itself permission.
- The schema editor does not open bundles.