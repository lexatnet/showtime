[Select Language](index.md)
[User guide](../../index-en.md) >
[Schema editor](index-en.md)


# Configuration schema editor

See the [Russian page](index-ru.md) for the full documentation.

The editor opens with `-e` / `--edit` command line argument:

```
python src/main.py -e -c path/to/showtime-config.json
```

Components are shown as blocks, connections as arrows.

![Editor window: component blocks and connections](../../images/screenshot-editor-scheme.png)

The component edit form (beats stream: fields, patterns table, flow, tempo order):

![Component edit form](../../images/screenshot-editor-form.png)

Mouse wheel zooms to the cursor (0.2x–3x); the `Вписать` (fit) toolbar button scales the view so the whole schema fits the window — it also runs after `Упорядочить` and on config open. Pan the schema with the middle mouse button (or `Alt` + left button); the cursor shows a "hand" while panning. A minimap icon sits in the bottom-right corner; hovering expands it into the full schema thumbnail with a viewport rectangle — click or drag it to navigate, the wheel over it zooms the main view, and it collapses when the cursor leaves. Each block has a `⋯` menu (edit / link / delete), arrows have a context menu (edit protocols / remove link). The toolbar has `Открыть…` (load another config file) and `Сохранить…` (save to the file opened with `-c`, or ask for a path). The window title shows the currently edited file. Saving runs the same validation as application startup. For beats stream components, `patterns`/`flow`/`hooks` are edited with a dedicated table editor; the tap tempo order (`tap_octave`) is edited with a «multiplier | weight» table — multipliers are natural fractions (`1/2`, `3`, not `0.5`), the mandatory `1` level and positive weights are validated, `2/4` and `1/2` count as one level, and a bad row blocks the form from applying. The `tap_band` tuning band stays in the JSON section next to `bpm_min`/`bpm_max`. Other complex sections are edited as JSON. The timeline's audio sync mode is picked in the `Audio sync` combo (`off` / `tempo` / `phase`), and the emission trim is set with three buttons (`Late (+5 ms)` / `Early (−5 ms)` / `Reset 0`) showing the current `sync_offset_ms` next to them (see [`beats_stream_timeline`](../configuration/components/beats_stream/timeline/index-en.md)). Block layout is persisted in the optional top-level `editor.nodes` config section (component name → `{x, y}`); positions are captured while dragging and written on save. The editor window and the component edit dialog also remember their position and size between openings (within a single editor run). See the [Russian page](index-ru.md) for details.

## Hook script editor

For `slides_stream` and slides source components the `hooks` section is edited with a «event → script/path» table. Double-click a row (or the `⋯` button near the table) opens the script dialog:

- **Inline script** — the script text is stored in the config. The editor provides Python syntax highlighting, line numbers and autocompletion limited to the sandbox whitelist: component context functions (`get_slides`, `predict`, `log`, …), local `var_*` variables and keywords. Attribute access (`x.y`) and imports are forbidden and never suggested.
- **Live validation** — the script is checked with a syntax parser and the sandbox AST guard as you type. An error is marked with a red wavy underline and a status message; an invalid script blocks applying both the script dialog and the component form.
- **.py file** — a path to a script file. `Load into editor` shows the file content in the editor with the same validation; the editor never writes the file back. The `…` button picks a file from disk (filter `Python (*.py)`) and switches the mode to «.py file» — the chosen path becomes the event value.

Scripts run in a restricted sandbox (empty `__builtins__`, a context-name whitelist, `var_*` for locals; constructs like `import`, `def`, attribute access are forbidden). A value ending in `.py` is treated as a file path, anything else as inline text.

## Hotkeys

For `ui_main` the `main_window.shortcuts` section is edited with a «key → action» table. The action is picked from the built-in list or set to «(свой скрипт)» — a path to a `.py` file, typed directly into the cell. The `Скрипт с диска…` button picks a script from disk (filter `Python (*.py)`) for the selected row: the path becomes the row's action, switching it to the custom-script mode.

Path fields in the component form (`path` of `slides_source_folder` and `metadata_json`) have a `…` button that opens a directory/file dialog (JSON files with a `JSON (*.json)` filter); the path can still be typed manually, and the form does not check that it exists.

For `audio_stream` the capture source is a combo box (`Synthetic click (test)` / `System audio (PulseAudio)`), and the capture device is filled from the PulseAudio source list with `Обновить` (Refresh) and `Проверить` (Test) buttons (a ~2 s test capture: signal / silence / error). See [`audio_stream`](../configuration/components/audio_stream/index-en.md) for details.

## Theme

The editor theme is set in the config file, `editor.theme` section:

```json
{
  "components": ["…"],
  "connections": ["…"],
  "editor": { "theme": "light" }
}
```

- `"dark"` — dark theme, the **default** (no `theme` key or empty section);
- `"light"` — light theme;
- any other value fails config validation.

The theme is applied when the editor opens (no runtime switching — change the config and restart the editor). Styling is static QSS generated from design tokens (see `docs/dev/design/README.md`); both themes ship with the application.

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

## Layout and dock panels

The `Панели` (Panels) menu opens two dock panels for the selected `ui_main` component:

- `Раскладка` (Layout) — edits the overlay layout (`main_window.overlay`). Two views: a zone tree (VBox/HBox/Grid with widget leaves) and a visual field with labelled zone rectangles.

![Layout panel, tree view](../../images/screenshot-editor-layout-tree.png)

![Layout panel, field view](../../images/screenshot-editor-layout-field.png)

The zone context menu splits a zone (horizontal / vertical / 2×2 table), inserts sibling sections, renames a zone (widget references follow), deletes a subtree, edits node properties (direction, alignment, stretch), cut/pastes subtrees, adds widget types (each type at most one place, `spacer` excepted) and places the display into a zone. Widgets move by drag-and-drop between zones; hover highlighting is synchronized between the tree and the field. `Применить` (Apply) writes the layout into the component JSON; Save writes the file.

- `Dock-панели` (Dock panels) — edits the `main_window.docks` section: create/delete panels (unique id), title, dock area, start size, floating, `tab_with` (cycles blocked), and the widget tabs of a panel (each type at most in one panel or overlay section; a panel must keep at least one tab). `dock_state` (window geometry saved on close) takes priority over `panels` when restoring the layout.

![Dock panels editor](../../images/screenshot-editor-dock-panel.png)

The `Новый` (New) toolbar button resets the editor to an empty schema (with a confirmation if the current schema has components). The save path is cleared — the file is created on the first `Сохранить…` (Save), which asks for a path.

### Runtime layout editing

The main window context menu → `Редактировать оверлей…` (Edit overlay) enters an editing mode: zones get selection frames and the zone context menu offers the same operations as the editor's Layout panel, plus `Применить` (Apply) and `Отмена` (Cancel). Apply changes the in-memory layout of the running window; the config file is written via the editor's `Сохранить…` (Save) — the `Применить к приложению` toolbar button applies the editor model to the live window.
