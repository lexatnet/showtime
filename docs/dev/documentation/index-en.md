[Select Language](index.md)
[Разработка](../index-en.md) >
[Documentation structure and naming conventions](index-en.md)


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
file with a language suffix. The first lines of every language file are the
service navigation (see below), then the `# ...` heading.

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
  (e.g. `[Checks and tests](../howto/check/index-en.md)`).
- The `index.md` switcher links to `index-ru.md` / `index-en.md` in the same directory.
- A section index (`howto/index-ru.md` and so on) lists that section's pages,
  linking to their language variants.

## Breadcrumbs (upward navigation)

Every nested page (`index-ru.md` / `index-en.md`, except the root
`docs/index-*.md` and files in `_tpl/`) must have **breadcrumbs** — a chain of
links to all parent levels, from the root down to the current section.

Breadcrumbs go right after the language switcher, starting on the second
line. In the source text **each nesting level is on its own line**; every line
except the last ends with the ` > ` separator, and the last element (the page
itself) has no trailing separator. There are no blank lines between crumb
lines, so markdown renders all levels joined into a single navigation line. Each link points to the `index-<lang>.md` of its
directory (crumb language matches the page language).

Example (`docs/dev/howto/check/index-ru.md`):

```
[Select Language](index.md)
[Разработка](../../index-ru.md) >
[How-to](../index-ru.md) >
[Проверки проекта](index-ru.md)

# Проверки проекта
...
```

Rendered, this reads: «Разработка > How-to > Проверки проекта».

Rules:

- The number of crumb elements equals the directory depth. A page at
  `docs/dev/build/` level has two elements (`Разработка` > `Сборка (Build)`).
- A crumb title is taken from the H1 of that directory's `index-ru.md` /
  `index-en.md`; for service directories without an H1 (e.g.
  `usage/configuration/components/`) — the established section name.
- First-level pages (`docs/usage/index-ru.md`, `docs/dev/index-ru.md`) carry a
  single crumb — a link to the root (`Главная` / `Home`).
- When adding a new section, add breadcrumbs to its pages too. A simple check:
  every page must be navigable to the root without the browser's back button.

## Moving / renaming pages

- When moving a page from a flat `*.md` into a directory structure, use
  `git mv` to preserve history.
- The `docs/usage/configuration/components/*` and `docs/dev/*` trees are laid out
  the same way: one directory per component/topic with `index*.md` files.