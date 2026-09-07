[Select Language](index.md)

# Documentation structure and naming conventions

The project documentation lives in the [`docs/`](../../index-en.md) directory and
is organized into sections by audience:

- `docs/usage/` — user-facing documentation (configuration, hotkeys, arguments);
- `docs/dev/` — developer-facing documentation (this page);
- `docs/_tpl/` — page templates.

## File naming rules

Each section is a **directory** containing a set of files:

- `index.md` — a language switcher only (links to `index-ru.md` / `index-en.md`);
- `index-ru.md` — the content in Russian;
- `index-en.md` — the content in English.

`index.md` never holds the actual content: real documentation always lives in a
file with a language suffix. The first line of every language file is the reverse
switcher `[Select Language](index.md)`.

Example section layout:

```
docs/dev/howto/
├── index.md                 # language switcher
├── index-ru.md              # section page list (links to ../index-ru.md)
├── index-en.md
├── run/
│   ├── index.md             # [Русский](...) / [English](...)
│   ├── index-ru.md          # "Run" content
│   └── index-en.md
├── check/
│   ├── index.md
│   ├── index-ru.md          # "Checks and tests"
│   └── index-en.md
└── update-pyhton-version/
    ├── index.md
    ├── index-ru.md
    └── index-en.md
```

## Link rules

- Links inside `docs/` are relative and point at `index-ru.md` / `index-en.md`
  (e.g. `[Checks and tests](../../howto/check/index-en.md)`).
- The `index.md` switcher links to `index-ru.md` / `index-en.md` in the same directory.
- A section index (`howto/index-ru.md` and so on) lists that section's pages,
  linking to their language variants.

## Moving / renaming pages

- When moving a page from a flat `*.md` into a directory structure, use
  `git mv` to preserve history.
- The `docs/usage/configuration/components/*` and `docs/dev/*` trees are laid out
  the same way: one directory per component/topic with `index*.md` files.