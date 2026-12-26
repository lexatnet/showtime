[Select Language](index.md)
[Руководство пользователя](../index-en.md) >
[Configuration](index-en.md)


- [Компоненты / Components](components/index-en.md) — каталог компонентов и их настройки

# Configuration

The configuration file stores application settings and is based on `JSON`.

You can keep several config files and launch the application with the settings you need.

## Structure

The top level contains two sections:

- `components` — component settings;
- `connections` — descriptions of links between components.

Optional service sections:

- `editor` — schema editor data (block positions, theme);
- `ui` — application interface settings (language).

```json
{
  "components": [],
  "connections": [],
  "ui": { "language": "ru" }
}
```

### Interface language

The `ui.language` section sets the language of the application and schema editor UI:

- `"en"` — English, the **default** (no section or empty field); English strings are built into the code;
- `"ru"` — Russian (translation ships with the application, `locale/ru/...`).

Any other value fails config validation. The language is applied at startup (no live switching — change the config and restart the application).

### Component settings

Each component object has two required fields:

- `type` — component type;
- `name` — unique component name.

Available component types:

- [`slides_source_folder`](components/slides_source/folder/index-en.md) — slide source from a folder on disk;
- [`metadata_json`](components/metadata/json/index-en.md) — slide metadata source from a `json` file;
- [`beats_stream_timeline`](components/beats_stream/timeline/index-en.md) — timeline-based beat stream;
- [`slides_stream`](components/slides_stream/base/index-en.md) — beat-driven slide stream;
- [`audio_stream`](components/audio_stream/index-en.md) — beats from captured audio (BPM, accents, waveform);
- [`ui_main`](components/ui/main/index-en.md) — the application GUI;
- [`monitor_logger`](components/monitor/logger/index-en.md) — monitoring, writes events to the log.

### Connection settings

Each connection object has three required fields:

- `protocols` — list of data-transfer protocols;
- `sources` — list of component names the connections originate from;
- `targets` — list of component names the connections lead into.

```json
{
  "protocols": ["<protocol>", ...],
  "sources": ["<component-name>", ...],
  "targets": ["<component-name>", ...]
}
```

The direction is validated on config load and in the schema editor: a component placed on the wrong side makes the config fail to load, and the error names the entry and the protocol. For `audio_control` the source is always the UI and `audio_stream` is the target:

```
connections[9].protocols.audio_control: 'main-audio-stream' can only be a target of 'audio_control'; move it to targets
```

The schema editor offers only protocols valid for the selected pair and direction.

Available protocols:

| protocol | source → recipient | purpose |
|---|---|---|
| `beats_stream` | beat stream → slide stream, UI, monitor | beat flow |
| `beats_stream_control` | UI → beat stream | control: start/stop, set BPM |
| `beats_stream_timeline_control` | UI → beat stream | timeline control: switch beats and patterns, reset progress |
| `slides_source` | slide stream ← slide source | slide list transfer |
| `slides_stream` | slide stream → UI | slide flow |
| `slides_stream_control` | UI → slide stream | control: next/previous slide |
| `metadata_control` | slide stream, UI → metadata | read/write slide metadata |
| `audio_control` | UI → audio stream | audio capture control: start/stop, source, sensitivity, waveform |
| `audio_clock` | audio stream → beat stream (timeline) | measured audio tempo and phase: detected beat time, BPM, onset strength |
| `host` | application host | service protocol |

### Typical connection scheme

Using the connections from `showtime-config.example.json`:

```mermaid
flowchart LR
    subgraph Sources["Data sources"]
        SS["slides_source_folder<br/>main-slides-source"]
        MD["metadata_json<br/>main-metadata"]
        BT["beats_stream_timeline<br/>main-beats-stream"]
    end

    subgraph Core["Processing"]
        SLS["slides_stream<br/>main-slide-stream"]
    end

    subgraph Consumers["Consumers"]
        UI["ui_main<br/>main-ui"]
        MON["monitor_logger<br/>beat-stream-monitor"]
    end

    SS -->|slides_source| SLS
    BT -->|beats_stream| SLS
    BT -->|beats_stream| UI
    BT -->|beats_stream| MON

    SLS -->|slides_stream| UI
    SLS -->|slides_stream| MON

    UI -->|slides_stream_control| SLS
    UI -->|beats_stream_control| BT
    UI -->|beats_stream_timeline_control| BT

    UI -->|metadata_control: request/reply| MD
    SLS -->|metadata_control: request/reply| MD
```

## Visual schema editing

Components and connections can be configured visually in the [schema editor](../config-editor/index-en.md) (`-e` / `--edit` run mode).