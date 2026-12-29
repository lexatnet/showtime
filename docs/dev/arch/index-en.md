[Select Language](index.md)
[Разработка](../index-en.md) >
[Architecture](index-en.md)


# Architecture

The application is built on a **component-and-channel** architecture: the **`Host`** assembles components from the configuration and connects them with signal channels (links) without holding direct references between components.

## System assembly

```mermaid
flowchart TB
    CFG["showtime-config.json"]
    ARGS["command-line arguments"]

    H["Host<br/>(QObject, core-host)"]
    A["QCoreApplication"] 

    CFG -->|parse| CD["Config<br/>ConfigDataSchema"]
    ARGS --> CD

    CD --> H
    A --> H

    H -->|lazy property| COM[Components]
    H -->|lazy property| LNK[Linker]
    H -->|lazy property| HCH[HostChannel]

    COM -->|creates by type| C1["Component A<br/>(e.g. slides_stream)"]
    COM -->|creates by type| C2["Component B<br/>(e.g. ui_main)"]

    LNK -->|per connection| L1["Link(protocol, source, target)"]
    LNK -->|protocol_to_channels_map| CH["LinkChannel<br/>(e.g. SlidesStreamControlChannel)"]

    CH -.->|connect_components| C1
    CH -.->|connect_components| C2
    HCH -.->|signals into link| C1
    HCH -.->|signals into link| C2
```

Key elements:

- **`Host`** — application entry point; holds `Config`, `Components` (component registry), `Linker` (link builder) and the shared `HostChannel`.
- **`Components`** — creates components from `config.components` (type → class via the single `component/registry.py` registry), resolves names.
- **`Linker`** — expands `config.connections` into the cartesian product `protocols × sources × targets` as `Link` objects; for each protocol it creates a link channel (`protocol_to_channels_map`) and connects via `connect_components(source, target)`.
- **`BaseChannel`** — a link channel between two components of one protocol. Declares `signal_decl` (signal name + direction `SOURCE_TO_TARGET` / `TARGET_TO_SOURCE`) and builds symmetric connections automatically in `_connect_peer`.
- **`HostChannel`** — a special service protocol `host`: the host notifies components about readiness (`signal_connected`), components may request exit (`signal_exit`).

## Startup lifecycle

```mermaid
sequenceDiagram
    participant APP as App
    participant H as Host
    participant L as Linker
    participant C as Components
    participant CH as LinkChannel
    participant P as Component
    participant HCH as HostChannel

    APP->>H: Host(config, app)
    APP->>H: run()
    H->>L: linker.linking()
    L->>C: iterate components
    L->>CH: protocolChannelMap[protocol] (parent=host)
    CH->>P: connect_components(source, target)
    Note over CH,P: source.connect_channel(SOURCE),<br/>target.connect_channel(TARGET)
    H->>HCH: host_channel.signal_connected.emit()
    HCH-->>P: on_signal_host_connected
    P-->>P: startup requests (get_state etc.)
```

## Signal directions

For `_control` channels the convention applies: **`source` is the control source, `target` is the controlled object**.

For example, for `slides_stream_control`:

```mermaid
flowchart LR
    UI["UI (source)"] -->|signal_get_state, signal_action| CTRL["link channel slides_stream_control"] -->|same signals| SLS["slides stream (target)"]
    SLS -->|signal_state| CTRL -->|signal_state| UI
```

The opposite case is the `slides_source` protocol: the **target** component (slides stream) requests data from the **source** component (folder on disk). Hence requests (`signal_get_state`, `signal_get_slides`) are declared `TARGET_TO_SOURCE`, and answers (`signal_state`, `signal_slides`) are `SOURCE_TO_TARGET`. See `channel/base.py` (in the repository: `src/app/lib/channel/base.py`) and the directions table in [`docs/usage/configuration/index-en.md`](../../usage/configuration/index-en.md).

## Strict linking (ExceptionUnknownChannel)

Each component's `connect_channel(role, channel)` dispatches the channel by its actual type. A channel of an unsupported protocol is an error: the component raises `ExceptionUnknownChannel` (`channel/base.py`). Previously the `isinstance/elif` chain without `else` silently "connected" such a channel — the link got `CONNECTED` status while no signal was ever delivered.

Hierarchy contract:

- `BaseComponent.connect_channel` handles only `HostChannel` and returns a `bool` (whether the channel was handled);
- a subclass dispatches **its own** channels first and calls `super()` only for unmatched ones;
- `else: raise ExceptionUnknownChannel` is placed in classes whose channel set is not extended by subclasses.

## Script sandbox (ast_guard)

User scripts (slides-stream hooks, shortcuts) are compiled through `app/lib/expressions/ast_guard.py`: an **AST node white-list** applied before `compile()`.

Forbidden:

- attribute access (`x.y`, `().__class__` — the main escape route from an eval sandbox);
- `import` / `from ... import`, f-strings, `try`/`with`/`yield`;
- calls to `eval`, `exec`, `compile`, `globals`, `getattr`, `__import__` by name;
- any names outside the execution context (own variables must use the `var_` prefix).

A script is validated in the `Script`/`Expression` constructor — dangerous code fails at config load, not inside a Qt slot at runtime.

## Message envelope and channel metrics

Every message on a channel carries a `MessageEnvelope`
(`app/lib/dto/connection/envelope.py`): the payload plus process-wide monotonic
timestamps (`time.monotonic_ns()` — `QElapsedTimer` has its own anchor per
object, so readings from different anchors cannot be compared).

- `t_created_ns` — when the event was born; set by the component that knows the
  moment (hook, decode, beat computation).
- `t_sent_ns` — when it was sent; set by the single funnel
  `BaseComponent.send`, not by the caller (otherwise some channels would stay
  untagged).
- `t_due_ns` — the deadline at the receiver; carried by timing protocols only,
  absent in control/status channels.

The envelope travels on link channels only. On the "link → component channel"
edge a trampoline (`BaseChannel._make_delivery`) unwraps it, so component slots
receive exactly the same payload as before (the `signal.connect(self.on_...)`
signatures did not change). Signals without a payload (`signal_get_state`,
`signal_get_slides`, `signal_exit`, `signal_connected`) are declared
`SignalDecl(..., payload=False)`: they carry no envelope — there is nothing to
timestamp.

The `SignalDecl.payload_type` field declares the payload type (`float`,
`Status`, `Beat`…). Qt does not check it, since the signal is declared
`Signal(object)`; the contract test (`tests/test_channels_decl.py`) verifies
that every payload signal declares a type and that the delivery trampoline
hands that exact type to the receiver on a full source → link → target wiring.

Metrics (`app/lib/channel/metrics.py`) are collected per (protocol, signal) and
are diagnostics, not a behavioural contract:

| metric | formula | shows |
|---|---|---|
| age | `t_sent − t_created` | how long the source thought before sending |
| queue | `t_slot − t_sent` | waiting in a queue (cross-thread delivery only) |
| handler | `t_done − t_slot` | handler duration (direct delivery only) |
| sent / received | counters | `sent_without_receipt` reveals emits from the TARGET side |
| due / late | `t_slot − t_due` | late policy of timing events: how many deliveries carried a deadline, how many missed it and by how much |

Lateness is measured at the link boundary from the envelope `t_due_ns`
(`due_count`, `late`, `late_p95_ms`, `late_max_ms` columns): `beats_stream`
drops delayed beats, `slides_stream` shows the slide immediately and keeps the
delay as a number only. Two consumers live past the deadline — slides get it in
the envelope and in the payload (`SlidesStreamPredictionData`), the timeline
gets it from the `BeatClock` grid.

Inside a single thread Qt delivers a signal to a slot directly — there is no
queue, and `queue` is zero there; a real queue exists only on the
worker → GUI hop. For queued delivery `handler` is not measured: `emit`
returns immediately.

Export — the `dump_channel_metrics` action (shortcut in the config): the CSV
goes to the system temporary directory and the path is logged at info level.
Histograms have fixed buckets, percentiles are approximated by the bucket upper
bound, and no value lists are kept so that the metrics do not become a leak on
the hot path.

## Threading model

For a long time the whole application lived in a single Qt thread; the
points that move work off the UI thread appeared starting with async
slide loading and are built around the reusable utility
`app/lib/util/async_task.py`.

- **`AsyncTask`** — moves a single call onto the `QThreadPool` (global
  pool). The result or exception is delivered to the GUI thread via a
  queued signal (`_TaskSignals.done/failed`), regardless of where the
  subscriber lives. The channel architecture is not affected.
- **`TickScheduler`** (`beats_stream/timeline/tick_scheduler.py`) — a
  pure-Python scheduler without Qt: QTimer ticks at the `tick_delta`
  interval, while the number of ticks to execute is computed from
  monotonic `QElapsedTimer` milliseconds (`advance(now_ms)`). Processing
  lag is caught up in batches of up to 4 intervals; a larger gap triggers
  a one-tick resynchronisation without a beat avalanche.

```mermaid
flowchart LR
    subgraph GUI["GUI thread"]
        T["QTimer (PreciseTimer)"] -->|"timeout → tick()"| SCH["TickScheduler.advance(elapsed_ms)"]
        SCH -->|"0..N ticks"| TL["Timeline.tick() → Beat"]
        TL -->|send signal_beat| CH

        subgraph DISP["ui_main Display"]
            DC["SlidePixmapCache.get(path)"]
            HIT{in cache?}
            SHOW["_display_pixmap(pixmap)"]
            DC --> HIT
            HIT -->|yes| SHOW
        end
    end

    subgraph POOL["QThreadPool (workers)"]
        W1["AsyncTask: QImage(path)"]
        W2["AsyncTask: get_files() + Slide(...)"]
    end

    CH["beats_stream channel"] --> SLS["slides_stream"]
    SLS -->|signal_slide| DC
    SLS -.->|signal_prediction: candidates| PREP["SlidePixmapCache.prepare()"]

    HIT -->|no| W1
    W1 -->|"queued signal: QImage"| DC
    PREP --> W1

    SLS -->|get_slides| SRC["slides_source_folder"]
    SRC --- W2
    W2 -->|"queued signal: slide list"| SLS
```

Rules:

- QPixmap is created **only** in the GUI thread (`QPixmap.fromImage` in
  `SlidePixmapCache._store`); `QImage` is allowed inside a worker.
- Everything coming from a worker is delivered via a queued signal —
  subscribers are unaware of threads.
- Stale answers are dropped with a generation counter (see
  `SlidePixmapCache`, `FolderSlidesSourceComponent`): while slide A was
  loading, a request for B cancels A's callback.

## Slide showing: from beat to pixels

```mermaid
sequenceDiagram
    participant TL as Timeline (GUI)
    participant SS as slides_stream
    participant UI as ui_main / Display
    participant PC as SlidePixmapCache
    participant WP as QThreadPool

    TL->>SS: signal_beat
    SS->>UI: signal_slide (current slide)
    SS->>UI: signal_prediction (candidates)
    UI->>PC: get(path, on_ready)
    alt hit
        PC-->>UI: pixmap → shown immediately
    else miss
        PC->>WP: AsyncTask(QImage(path))
        WP-->>PC: queued: QImage
        PC->>PC: QPixmap.fromImage (GUI), LRU-store
        PC-->>UI: on_ready(pixmap) → shown
    end
    UI->>PC: prepare(candidates) — background pre-decode
```

## Frame renderer: raster, GL disabled

The display frame is drawn by a raster `QGraphicsView` viewport. A GL
viewport (`setViewport(QOpenGLWidget())`) and a separate GL layer were
rejected by live-session measurements (Wayland, 5120x1354 window, 120 BPM
timeline, GUI-thread pause measurement; 8 s per variant):

| variant                                  | pause p95 | pauses >100 ms |
|------------------------------------------|-----------|----------------|
| raster `fit_blur_bg` (default)           | 24 ms     | 1–3            |
| raster + `DeviceCoordinateCache`         | 29 ms     | 1              |
| GL viewport                              | 122 ms    | 15–17          |
| GL viewport without overlay opacity FX   | 122 ms    | 16             |
| GL viewport, `fit` mode without blur     | 100 ms    | 10             |
| standalone `QOpenGLWidget` with texture  | 45 ms     | 4              |

Reason: `QGraphicsView` + `QOpenGLWidget` does not move scene painting to
the GPU — Qt renders the scene into an FBO with the raster engine and
uploads a 5120x1354 frame as a texture every frame. The cost depends on
neither the blur background nor the overlay `QGraphicsOpacityEffect`, so
removing the effect does not help. Even a "pure" GL widget with an
already-uploaded 4K texture on this machine (Intel UHD 630, Mesa 26.0,
GL 4.6 — a hardware context, not llvmpipe) shows a 45 ms p95, worse than
raster.

Implementation consequences:

- Do not enable `QGraphicsView.setViewport(QOpenGLWidget())` in the live
  application; raster is the only path.
- Rebuilding the scene (`scene.clear()` + new items) costs 0.2 ms per slide
  change, so reusing `QGraphicsPixmapItem` brings no gain.
- The main remaining cost of a slide change is preparing the blurred
  background (~23 ms median at 5120x1354) on the GUI thread; it can only be
  removed by moving the blur computation off the GUI thread (a candidate,
  not implemented).

## ui_main internals

- `MainWindow` owns the window state (display, status, slide metadata — the single source of truth); `MainUIComponent` reads/writes metadata directly through the window, without a duplicated store.
- Tag/rate dialogs, tag suggestions and dialog geometry live in `TagsController` (`tags_controller.py`); pure suggestion logic is the Qt-free `TagsSuggestionsStore` (`tags/suggestions.py`).
- Dock panels (the "Panels"/"Windows" menus, `dock_state` layout, presets, macro operations) are served by `DockLayoutController` (`dock_layout_controller.py`); the window holds it and delegates public actions, while the config DTO and the panel dict stay on the window.
- Overlay construction from config — `OverlayFactory`; hotkeys — `ShortcutEngine` with the `ALLOWED_ACTIONS` white-list: a config `action` is resolved via `getattr` only among the allowed window methods; anything outside the list is logged as a warning and skipped.
## Design system and themes

Details — [`docs/dev/design/README.md`](../design/README.md). Architecturally:

```mermaid
flowchart LR
    TJ["tokens.json<br/>(source of truth)"] -->|scripts/gen_qss.py| Q["showtime.qss (dark)<br/>showtime-light.qss (light)"]
    Q --> TH["theme.load_theme(app, theme)"]
    TH -->|"Fusion + QPalette + static QSS (once at startup)"| APP["QApplication"]
    TH -->|set_theme| TK["tokens.py: color(path)"]
    TK --> P["paint code (node, edge, minimap,<br/>script_editor, overlays)"]
```

- All styling is a single static QSS per application (no per-widget or
  per-frame `setStyleSheet`: a recolour would mean re-parse + full repaint).
  Dynamic runtime overlay colours go through `QPalette`.
- Theme choice — `editor.theme` in the config (`dark` default | `light`),
  applied at editor startup; there is no runtime switching.
- Colours from code — only via `app/ui/tokens.py`; hardcoded `QColor` in
  widgets is forbidden. Paint code reads tokens while drawing, so it
  recolours when the active theme changes.
- Both QSS files are bundled into the PyInstaller binary (`--add-data`,
  `scripts/build.py`).

## Hook script editor (config editor)

Hook scripts (slides stream, slide sources) are edited visually — see
[`docs/usage/config-editor/index-en.md`](../../usage/config-editor/index-en.md).
Architecturally (`app/lib/component/ui/config_editor/`):

- `script_editor.py` — `ScriptEditorWidget`: QPlainTextEdit with line numbers,
  pygments highlighting (`QSyntaxHighlighter`, one `lex()` pass per block),
  completion (`QCompleter` over the sandbox white-lists) and live validation
  (300 ms debounce → `ast.parse` + `validate_script_ast`; an error becomes a
  red wavy `ExtraSelection` on the line).
- `script_completion.py` / `script_validation.py` — Qt-free cores (tested
  without Qt): word prefix + candidate filtering; syntax + AST guard.
- `script_edit_dialog.py` — dialog for a single hook value: inline script or
  a `.py` path (suffix-based detection — the same rule as in
  `Script.__init__`); an invalid inline script blocks accept and is not
  returned from `collect()`.
- `script_context_names.py` — white-list of context names per component type
  (a test compares them against the real `_build_static_context` keys — a
  guard against drift).
- `hooks_editor.py` — «event → script» table; `has_script_error()` blocks the
  component dialog accept when an inline script is invalid.

## audio_stream: the second beat source

The `audio_stream` component (`app/lib/component/audio_stream/`) is the second
source for the `BEATS_STREAM` protocol: beats are taken from audio (capture +
aubio analysis), consumers (slides stream, UI) stay unchanged.
