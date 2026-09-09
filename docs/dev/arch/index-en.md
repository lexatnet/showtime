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

- **`Host`** — application entry point; holds `Config`, `Components` (component registry), `Linker` (link builder), the shared `HostChannel` and a `QTimer`.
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

The opposite case is the `slides_source` protocol: the **target** component (slides stream) requests data from the **source** component (folder on disk). Hence requests (`signal_get_state`, `signal_get_slides`) are declared `TARGET_TO_SOURCE`, and answers (`signal_state`, `signal_slides`) are `SOURCE_TO_TARGET`. See [`channel/base.py`](../../../src/app/lib/channel/base.py) and the directions table in [`docs/usage/configuration/index-en.md`](../../usage/configuration/index-en.md).