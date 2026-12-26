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
  },
  "follow_bpm": false,
  "bpm_min": 60.0,
  "bpm_max": 200.0
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `beats_stream_timeline`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `bpm`

A floating-point number specifying the beats per minute.

## `follow_bpm`

A boolean flag. When enabled (`true`), an external `set_bpm` (UI tap tempo)
is clamped to `bpm_min..bpm_max` (protection against noisy values). Default:
`false` — external `set_bpm` behaves as before, without clamping.

The flag does not link the timeline to the audio: the measured BPM arrives
over a separate `audio_clock` protocol (see
[measured audio beats](#measured-audio-beats-audio_clock)) and does not
change the tempo by itself — the tempo comes from `bpm`. The `follow_bpm`
field of `audio_stream` is likewise reserved and has no effect.

## `bpm_min`

Lower bound of the allowed BPM when `follow_bpm: true`. Default: `60.0`.

## `bpm_max`

Upper bound of the allowed BPM when `follow_bpm: true`. Default: `200.0`.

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

The cyclic flow of the example (on reaching the end it starts over):

```mermaid
flowchart LR
    A1["my-1<br/>1 0 0 0"] --> B1["my-2<br/>1 0 0"] --> A2["my-1<br/>1 0 0 0"] --> B2["my-2<br/>1 0 0"] --> B3["my-2<br/>1 0 0"] -->|wrap| A1
```

Accents inside a pattern are normalized by the number of distinct values
(`depth`): the `my-2` pattern of three values `[1, 0, 0]` gives its beats
the accents `1`, `1/2`, `1/2` — these fractions become
`beat.pattern_accent`.



## `hooks`

A section with script settings that allow interfering with the component's operation at various stages of its lifecycle.

### `on_next_beat`

Reserved (not implemented yet).

### `on_next_pattern`

Reserved (not implemented yet).

### `on_end`

Reserved (not implemented yet).

## Beat timing (time-based tick)

Beats are anchored to monotonic time, not to the timer's fire count:
QTimer does not compensate for drift (the real period = interval +
processing latency), so the number of ticks executed on each firing is
computed from `QElapsedTimer` (the `TickScheduler`):

- processing lag is caught up — the beat grid does not drift;
- a gap larger than 4 intervals (process stall, debugger pause) triggers
  a one-tick resynchronisation without a backlog avalanche;
- `start()` and a BPM change re-anchor the time grid;
- the timer runs in `PreciseTimer` mode (less jitter).

```mermaid
sequenceDiagram
    participant T as QTimer (interval=100ms)
    participant S as TickScheduler
    participant TL as Timeline

    T->>S: tick() → advance(elapsed_ms)
    S-->>TL: how many ticks are due (0..N)
    TL->>TL: execute ticks; Beat on grid crossing
    Note over S: 350ms lag at a 100ms interval = 3 ticks;<br/>600ms gap = resynchronisation (1 tick)
```

## Measured audio beats (`audio_clock`)

The timeline is the target of the one-way `audio_clock` protocol: the source
is `audio_stream`, the payload is the time of the detected beat (monotonic
nanoseconds, capture latency already subtracted), the measured BPM and the
onset strength.

```json
{
  "protocols": ["audio_clock"],
  "sources": ["main-audio-stream"],
  "targets": ["main-beats-stream"]
}
```

Today the timeline only receives this stream and remembers the last beat
(debug log); the tempo still comes from `bpm` and beats are emitted by the
tick timer. The protocol changes neither tempo nor phase by itself.

## Connection diagram

```mermaid
flowchart LR
    BT["beats_stream_timeline"]
    AS["audio_stream"]

    BT -->|beats_stream: beats| SLS["slides_stream"]
    BT -->|beats_stream: beats| UI["ui_main"]
    BT -->|beats_stream: beats| MON["monitor_logger"]

    AS -->|audio_clock: measured beats| BT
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
  },
  "follow_bpm": false,
  "bpm_min": 60.0,
  "bpm_max": 200.0
}
```
