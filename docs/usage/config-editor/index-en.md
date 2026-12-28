[Select Language](index.md)
[User guide](../../index-en.md) >
[Schema editor](index-en.md)


# Configuration schema editor

The editor lets you configure the application's component schema visually:
components are shown as blocks, connections between them as arrows. The result
is saved into the same JSON config file the application uses on a normal start.

## Launch

```
python src/main.py -e
python src/main.py -e -c path/to/showtime-config.json
```

- `-e`, `--edit` — open the editor instead of starting the application;
- `-c` — path to the config file (default: `<application-folder>/showtime-config.json`).

## Which config is edited

The editor works with a single JSON file — the same one used on a normal
application start:

- with `-c <path>` exactly that file is edited;
- without `-c` — `showtime-config.json` next to the application.

To see which file is open and switch to another one: the `Открыть…` (Open)
toolbar button loads a configuration from the chosen file, and the window
title shows the current file name.

When a config file is given, its content is loaded into the editor. Validation
errors do not abort the launch: the editor opens with an empty schema and a
warning goes to the log.

## Interface

![Editor window: component blocks and connections](../../images/screenshot-editor-scheme.png)

Each component is shown as a block with its name, type and a colour stripe for
the component type. Blocks can be dragged with the mouse.

The `⋯` button in the top-right corner of a block opens the component menu:

- `Редактировать…` (Edit) — the component edit form (see below);
- `Связать с…` (Link with) — connection mode: the next click on another
  component's block opens the protocol selection dialog;
- `Удалить` (Delete) — delete the component and all its connections (with
  confirmation).

Connections are drawn as arrows. Hovering highlights an arrow. Right-clicking
an arrow opens the connection menu:

- `Изменить протоколы…` (Edit protocols) — connection protocol dialog (or
  double-click the arrow);
- `Удалить связь` (Remove connection) — remove the connection between a pair
  of components.

## Zooming

- mouse wheel — zoom in/out the schema (zoom to the cursor position, range
  0.2x–3x);
- the `Вписать` (Fit) toolbar button — zooms so the whole schema fits the
  window; it also runs after `Упорядочить` (Arrange) and when a configuration
  is opened.

## Panning

- middle mouse button (hold and drag) — move the visible schema area;
- `Alt` + left mouse button — the same (handy without a middle button);
- the cursor takes the "hand" shape while panning.

## Minimap

A minimap icon sits in the bottom-right corner. Hovering expands it into a
thumbnail of the whole schema with a frame around the current viewport:

- click or drag on the thumbnail moves the viewport to the corresponding place
  in the schema;
- the wheel over the thumbnail zooms the main schema;
- when the cursor leaves (and the drag ends) the minimap collapses back into
  the icon;
- the thumbnail updates automatically while blocks are dragged, scrolled or
  zoomed.

## How the editor works with the configuration

```mermaid
flowchart TD
    OPEN["Open…<br/>(or -c <file>)"] --> LOAD["load(): JSON →<br/>ConfigDataSchema (strict)"]
    LOAD -->|"validation error"| EMPTY["Empty schema<br/>+ warning in the log"]
    LOAD -->|ok| SCENE["Schema: blocks + arrows"]
    DRAG["Block dragging"] --> POS["editor.nodes:<br/>name → {x, y}"]
    SCENE --> DRAG
    SCENE --> FORM["Edit…<br/>(component form)"]
    SCENE --> LINK["Link with…<br/>(protocol dialog)"]
    FORM --> VAL["Schema validation"]
    LINK --> VAL
    VAL -->|"errors"| BLOCK["Save blocked,<br/>problem list shown"]
    VAL -->|ok| SAVE["Save…<br/>JSON → file"]
```

## Component edit form

![Component edit form](../../images/screenshot-editor-form.png)

The form contains:

- `Имя` (Name) — the unique component name; renaming updates the references in
  connections automatically;
- `Тип` (Type) — read-only (change the type by deleting the component and
  adding a new one);
- simple fields per component type (e.g. `path` and `slides_extensions` of a
  slides source, `bpm` and `ticks_in_beat` of the beats stream). Path fields
  (`path` of `slides_source_folder` and `metadata_json`) have a `…` button —
  pick a directory or file from disk (JSON files with a `JSON (*.json)`
  filter); the path can also be typed manually, and the form does not check
  that it exists;
- for `audio_stream` the capture source is a combo box
  (`Synthetic click (test)` / `System audio (PulseAudio)`), and the capture
  device is filled from the PulseAudio source list with `Обновить` (Refresh)
  and `Проверить` (Test) buttons (a ~2 s test capture: signal / silence /
  error). See [`audio_stream`](../configuration/components/audio_stream/index-en.md)
  for details;
- for the beats stream (`beats_stream_timeline`) the audio sync mode is picked
  in the `Audio sync` combo (`off` / `tempo` / `phase`), and the emission trim
  is set with three buttons (`Late (+5 ms)` / `Early (−5 ms)` / `Reset 0`)
  showing the current value next to them: a single sign-defined number
  `sync_offset_ms`. See
  [`beats_stream_timeline`](../configuration/components/beats_stream/timeline/index-en.md)
  for details;
- for the beats stream (`beats_stream_timeline`) the `patterns`, `flow` and
  `hooks` sections are edited with a dedicated table: the patterns table
  (name + structure — a list of non-negative numbers separated by spaces,
  `0` is a valid silent beat) and an ordered flow list (add/remove/move ↑↓).
  Structure errors (a non-number, a negative value, a flow entry pointing to a
  missing pattern) block applying the form;
- for the beats stream (`beats_stream_timeline`) the tap tempo order is edited
  with the `Tempo order` table (`tap_octave`): a natural-fraction multiplier
  (`1/2`, `3`; the decimal `0.5` is rejected) and its weight. The `Add` /
  `Delete` buttons add and remove rows; the `1` multiplier is mandatory,
  weights are positive, `2/4` and `1/2` are one level (on save the keys are
  reduced and sorted by value). A bad row blocks applying the form. The
  `tap_band` tuning band stays in the JSON section next to `bpm_min` /
  `bpm_max` — field meanings are described in
  [`beats_stream_timeline`](../configuration/components/beats_stream/timeline/index-en.md#tap_octave);
- `Сложные секции (JSON)` (Complex sections, JSON) — the remaining component
  sections are edited as JSON text. Invalid JSON blocks applying the form.

## Hook script editor

For `slides_stream` and slides source components the `hooks` section is edited
with a «event → script/path» table. Double-click a row (or the `⋯` button near
the table) opens the script dialog:

- **Inline script** — the script text is stored in the config. The editor
  provides Python syntax highlighting, line numbers and autocompletion limited
  to the sandbox whitelist: component context functions (`get_slides`,
  `predict`, `log`, …), local `var_*` variables and keywords. Attribute access
  (`x.y`) and imports are forbidden and never suggested.
- **Live validation** — the script is checked with a syntax parser and the
  sandbox AST guard as you type. An error is marked with a red wavy underline
  and a status message; an invalid script blocks applying both the script
  dialog and the component form.
- **.py file** — a path to a script file. `Load into editor` shows the file
  content in the editor with the same validation; the editor never writes the
  file back. The `…` button picks a file from disk (filter `Python (*.py)`)
  and switches the mode to «.py file» — the chosen path becomes the event
  value.

Scripts run in a restricted sandbox (empty `__builtins__`, a context-name
whitelist, `var_*` for locals; constructs like `import`, `def`, attribute access
are forbidden). A value ending in `.py` is treated as a file path, anything
else as inline text.

## Hotkeys

For `ui_main` the `main_window.shortcuts` section is edited with a «key →
action» table. The action is picked from the built-in list or set to
«(свой скрипт)» — a path to a `.py` file, typed directly into the cell. The
`Скрипт с диска…` button picks a script from disk (filter `Python (*.py)`) for
the selected row: the path becomes the row's action, switching it to the
custom-script mode.

## Creating and deleting

The `Новый` (New) toolbar button resets the editor to an empty schema (with a
confirmation if the current schema has components). The save path is cleared —
the file is created on the first `Сохранить…` (Save), which asks for a path,
and the window title stops showing a file name.

The `Добавить компонент` (Add component) toolbar button adds a component: the
type and name are chosen, the remaining fields get default values.

The `Сохранить…` (Save) button writes the configuration. Before saving, the
schema goes through the same validation as on a normal application start; on
errors saving is blocked and a problem list is shown.

- when started with `-c <file>` saving goes straight into that file;
- otherwise a file selection dialog opens.

## Connection protocol dialog

Protocols are chosen with checkboxes from the list of available ones (see
[Configuration](../configuration/index-en.md#connection-settings)). Editing
the protocols of an existing connection affects the whole `connections` record
shared by several component pairs. An empty protocol selection while editing a
connection is equivalent to deleting it.

## Layout panel (main-ui overlay)

The `Панели` (Panels) menu → `Раскладка` (Layout) opens a dock panel for
editing the overlay layout of the selected `ui_main` component.

![Layout panel, tree view](../../images/screenshot-editor-layout-tree.png)

The panel is built from the `main_window.overlay` section, takes part in dock
layout saving (`editor.dock_state`) and has two views (switcher at the bottom):

- `Дерево` (Tree) — the zone hierarchy (VBox/HBox/Grid) with widget leaves
  (the widget type is in the second column);
- `Поле` (Field) — a visual plan of the overlay: zones are outlined with
  labelled frames, and the proportions repeat the real render.

![Layout panel, field view](../../images/screenshot-editor-layout-field.png)

Edits are applied to the model immediately; the `Применить` (Apply) button
writes the layout into the component JSON (Save writes the file). To discard
the edits, close the editor without saving.

### Operations on a zone (zone context menu in the tree or on the field)

- `Разделить горизонтально` / `Разделить вертикально` / `Разделить как таблицу`
  (Split horizontally / vertically / as a table) — the zone gets child zones
  (2×2 for a table); existing widgets stay in the first section;
- `Добавить секцию до` / `Добавить секцию после` (Add section before / after)
  — insert a sibling zone into the VBox/HBox list;
- `Переименовать…` (Rename) — the name is changed for all widgets of the zone;
  a conflict with an existing name is blocked;
- `Удалить со всеми дочерними` (Delete with all children) — with confirmation
  if the subtree contains widgets;
- `Свойства…` (Properties) — name, direction (vbox/hbox/grid), alignment,
  stretch_factor;
- `Вырезать` / `Вставить` (Cut / Paste) — move a subtree with zones and
  widgets (name collisions get a suffix);
- `Добавить виджет` (Add widget) — free widget types; each type is placed in
  at most one place (a duplicate is blocked), `spacer` is the exception;
- `Добавить дисплей` / `Убрать дисплей` (Add display / Remove display) — the
  slide display becomes a regular layout zone (a single instance).

Widgets are moved by dragging from the tree onto a zone (in the tree or on the
field). Hover highlighting is synchronized: a zone on the field highlights the
tree node and vice versa.

## Dock panels panel

![Dock panels editor](../../images/screenshot-editor-dock-panel.png)

The `Панели` (Panels) menu → `Dock-панели` (Dock panels) opens an editor for
the `main_window.docks` section (dock panels around the display; the section
structure is described in
[Configuration → ui/main](../configuration/components/ui/main/index-en.md#docks)):

- `Создать панель…` (Create panel) — a unique `id`; `Удалить панель` (Delete
  panel) releases its widgets (`tab_with` references to the deleted panel are
  reset);
- the selected panel's form: `Заголовок` (Title), dock area
  (LEFT/RIGHT/TOP/BOTTOM), the area's start size, «Плавающая» (Floating),
  starting as a dock tab of another panel (`tab_with`, cycles are blocked);
- `Вкладки` (Tabs) — the panel's widget types; each type in at most one panel
  or overlay section; the last tab cannot be removed and a panel without tabs
  cannot be applied;
- `Применить` (Apply) — writes docks into the component JSON.

The application window's panel positions and sizes (`dock_state`) are the
source of truth for geometry: when `dock_state` is set it takes priority over
`panels`, which define the panel set and the starting layout until the first
save.

## Runtime layout editing

The main window context menu → `Редактировать оверлей…` (Edit overlay) enters
an editing mode: zones get selection frames and the usual display interactions
are disabled. The same zone operations as in the editor's Layout panel are
available (zone context menu), plus `Применить` (Apply) and `Отмена` (Cancel)
menu items. Applying changes the in-memory layout of the running application;
the file is written via the editor's `Сохранить…` (Save) (the
`Применить к приложению` toolbar button applies the editor model to the live
window).

## Known limitations

- Editing the protocols of a connection shared by several pairs changes the
  protocols of all pairs of that record;
- complex sections are edited as JSON without structure hints (except the
  beats stream's `patterns`/`flow`/`hooks` and `tap_octave` — they have
  dedicated tables).

## Theme

The editor theme is set in the config file, `editor.theme` section:

```json
{
  "components": ["…"],
  "connections": ["…"],
  "editor": {
    "nodes": { "…": { "x": 0.0, "y": 0.0 } },
    "theme": "light"
  }
}
```

- `"dark"` — dark theme, the **default** (no `theme` key or empty section);
- `"light"` — light theme;
- any other value fails config validation.

The theme is applied when the editor opens (no runtime switching — change the
config and restart the editor). Styling is static QSS generated from design
tokens (see `docs/dev/design/README.md`); both themes ship with the
application.

## Saving block layout

The mutual arrangement of blocks is saved into the config file in the
`editor.nodes` section: component name → `{x, y}` (block coordinates on the
schema). The position is captured while dragging a block and written on config
save; the layout is restored the next time the editor opens. Blocks without a
saved position are placed automatically in columns.

The editor window and the component edit dialog also remember their position
and size between openings (within a single editor run).

The `Упорядочить` (Arrange) toolbar button places the blocks automatically:
layers by connection direction (sources on the left, consumers to the right),
components without connections in a column on the right. The resulting layout
is saved with the configuration and can be corrected manually by dragging.

The `editor` section is service data: the application does not read it on a
normal start, and components work as before without it. Positions of deleted
components are removed from the section automatically.

```json
{
  "components": ["…"],
  "connections": ["…"],
  "editor": {
    "nodes": {
      "main-ui": { "x": 500.0, "y": 333.0 }
    }
  }
}
```
