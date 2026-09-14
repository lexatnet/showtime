[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[beats_stream](../index-en.md) >
[`beats_stream_timeline` component](index-en.md)


# `beats_stream_timeline` component

Represents a component providing a beat stream according to the given configuration.
The configuration describes the beat stream as a sequence of patterns, which in turn consist of beats.

```json
{
  "type": "beats_stream_timeline",
  "name": "<component-name>",
  "bpm": <bpm>,
  "ticks_in_beat": <ticks_in_beat>,
  "patterns": {
    "<pattern-name>": [<accent>]
  },
  "flow": ["<pattern-name>"],
  "hooks": {
    "on_next_beat": "",
    "on_next_pattern": "",
    "on_end": ""
  }
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `beats_stream_timeline`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `bpm`

A floating-point number specifying the beats per minute.

## `ticks_in_beat`

An integer specifying the number of timer ticks in one beat. The larger the value, the smoother the beat progress is tracked.

Default: `10`. Minimum value: `1`.

## `patterns`

A section that is an object whose keys are pattern names and whose values are lists of beat definitions in the pattern.


### `<pattern-name>`

A pattern consists of beats.
The main parameter of a beat, apart from its position in time, is its strength or accent. The accent is given by an integer. Only the number of distinct accent values within the pattern matters. Each accent value corresponds to a fraction position `1/depth`, `2/depth`, ... `depth/depth`, where `depth` is the number of distinct accent values in the pattern.


4/4 without an accent, all beats given with an equal accent:
```json
{
  "patterns": {
    "my-1": [0, 0, 0, 0]
  }
}
```

3/4 with an accent on the first beat:
```json
{
  "patterns": {
    "my-2": [1, 0, 0]
  }
}
```

Validation constraints: the pattern structure cannot be empty, accent values cannot be negative (0 is a "quiet" beat, a valid value). An invalid pattern is rejected at config load — before the timer starts.

## `flow`

The flow consists of patterns.

The flow is a list of pattern names (`<pattern-name>`) declared in the pattern definition section.

When defining the `flow` structure you are not required to use all declared patterns. Patterns may repeat in the flow structure.

When the end of the flow structure is reached it automatically continues from the beginning — the end and the beginning are closed onto each other.

```json
{
  "patterns": {
    "my-1": [1, 0, 0, 0],
    "my-2": [1, 0, 0],
    "my-3": [0, 1, 0]
  },
  "flow": ["my-1", "my-2", "my-1", "my-2", "my-2"]
}
```



## `hooks`

A section with script settings that allow interfering with the component's operation at various stages of its lifecycle.

### `on_next_beat`

Reserved (not implemented yet).

### `on_next_pattern`

Reserved (not implemented yet).

### `on_end`

Reserved (not implemented yet).

## Connection diagram

```mermaid
flowchart LR
    BT["beats_stream_timeline"]

    BT -->|beats_stream: beats| SLS["slides_stream"]
    BT -->|beats_stream: beats| UI["ui_main"]
    BT -->|beats_stream: beats| MON["monitor_logger"]

    UI -->|beats_stream_control| BT
    UI -->|beats_stream_timeline_control| BT
```


## Configuration example:

```json
{
  "type": "beats_stream_timeline",
  "name": "my-timeline",
  "bpm": 120,
  "ticks_in_beat": 10,
  "patterns": {
    "my-pattern-1": [1, 0, 0, 0],
    "my-pattern-2": [1, 0, 0]
  },
  "flow": ["my-pattern-1", "my-pattern-1", "my-pattern-1", "my-pattern-2"],
  "hooks": {
    "on_next_beat": "",
    "on_next_pattern": "",
    "on_end": ""
  }
}
```
