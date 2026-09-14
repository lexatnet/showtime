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
- **`Components`** — creates components from `config.components` (type → class via `Components._map`), resolves names.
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

## ui_main internals

- `MainWindow` owns the window state (display, status, slide metadata — the single source of truth); `MainUIComponent` reads/writes metadata directly through the window, without a duplicated store.
- Tag/rate dialogs, tag suggestions and dialog geometry live in `TagsController` (`tags_controller.py`); pure suggestion logic is the Qt-free `TagsSuggestionsStore` (`tags/suggestions.py`).
- Overlay construction from config — `OverlayFactory`; hotkeys — `ShortcutEngine` with the `ALLOWED_ACTIONS` white-list: a config `action` is resolved via `getattr` only among the allowed window methods; anything outside the list is logged as a warning and skipped.