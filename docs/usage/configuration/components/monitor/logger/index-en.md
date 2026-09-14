[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[monitor](../index-en.md) >
[`monitor_logger` component](index-en.md)


# `monitor_logger` component

Represents a monitoring component: subscribes to the signals of connected components and writes them to the application log.

The component has no configuration parameters. It is wired in the `connections` section as a data receiver (`target`), e.g. via the `beats_stream` protocol:

```json
{
  "type": "monitor_logger",
  "name": "beat-stream-monitor"
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `monitor_logger`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## Connection diagram

The monitor is wired as a data receiver (`target`) for all streaming protocols:

```mermaid
flowchart LR
    BT["beats_stream_timeline"] -->|beats_stream| MON["monitor_logger"]
    SSS["slides_source_folder"] -->|slides_source| MON
    SLS["slides_stream"] -->|slides_stream| MON
```

## Configuration example:

```json
{
  "type": "monitor_logger",
  "name": "beat-stream-monitor"
}
```
