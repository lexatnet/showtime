[Select Language](index.md)
[User guide](../../index-en.md) >
[Schema editor](index-en.md)


# Configuration schema editor

See the [Russian page](index-ru.md) for the full documentation.

The editor opens with `-e` / `--edit` command line argument:

```
python src/main.py -e -c path/to/showtime-config.json
```

Components are shown as blocks, connections as arrows. Each block has a `⋯` menu (edit / link / delete), arrows have a context menu (edit protocols / remove link). The toolbar has `Открыть…` (load another config file) and `Сохранить…` (save to the file opened with `-c`, or ask for a path). The window title shows the currently edited file. Saving runs the same validation as application startup. For beats stream components, `patterns`/`flow`/`hooks` are edited with a dedicated table editor; other complex sections are edited as JSON. Block layout is persisted in the optional top-level `editor.nodes` config section (component name → `{x, y}`); positions are captured while dragging and written on save. See the [Russian page](index-ru.md) for details.
