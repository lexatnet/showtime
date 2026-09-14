[Select Language](index.md)
[User guide](../../index-en.md) >
[Schema editor](index-en.md)


# Configuration schema editor

See the [Russian page](index-ru.md) for the full documentation.

The editor opens with `-e` / `--edit` command line argument:

```
python src/main.py -e -c path/to/showtime-config.json
```

Components are shown as blocks, connections as arrows. Mouse wheel zooms to the cursor (0.2x–3x); the `Вписать` (fit) toolbar button scales the view so the whole schema fits the window — it also runs after `Упорядочить` and on config open. Pan the schema with the middle mouse button (or `Alt` + left button); the cursor shows a "hand" while panning. A minimap icon sits in the bottom-right corner; hovering expands it into the full schema thumbnail with a viewport rectangle — click or drag it to navigate, the wheel over it zooms the main view, and it collapses when the cursor leaves. Each block has a `⋯` menu (edit / link / delete), arrows have a context menu (edit protocols / remove link). The toolbar has `Открыть…` (load another config file) and `Сохранить…` (save to the file opened with `-c`, or ask for a path). The window title shows the currently edited file. Saving runs the same validation as application startup. For beats stream components, `patterns`/`flow`/`hooks` are edited with a dedicated table editor; other complex sections are edited as JSON. Block layout is persisted in the optional top-level `editor.nodes` config section (component name → `{x, y}`); positions are captured while dragging and written on save. The editor window and the component edit dialog also remember their position and size between openings (within a single editor run). See the [Russian page](index-ru.md) for details.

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
