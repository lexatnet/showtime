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
  "bpm_max": 200.0,
  "audio_sync": "off",
  "sync_offset_ms": 0.0
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `beats_stream_timeline`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `bpm`

A floating-point number specifying the beats per minute.

## `follow_bpm`

A compatibility flag: `true` is read as `audio_sync: "tempo"` (same tempo
tracking behaviour); an explicit `audio_sync` wins over the flag. Default:
`false`.

With `follow_bpm: true` an external `set_bpm` (UI tap tempo) is clamped to
`bpm_min..bpm_max`; with `false` an external `set_bpm` is applied without
clamping (as before).

The flag does not link the timeline to the audio: the measured BPM arrives
over a separate `audio_clock` protocol (see
[measured audio beats](#measured-audio-beats-audio_clock)) and needs an
`audio_stream → beats_stream_timeline` link in the config. The `follow_bpm`
field of `audio_stream` is likewise reserved and has no effect.

## `bpm_min`

Lower bound of the allowed BPM: clamps the measured tempo and (with
`follow_bpm: true`) an external `set_bpm`. Default: `60.0`.

## `bpm_max`

Upper bound of the allowed BPM: clamps the measured tempo and (with
`follow_bpm: true`) an external `set_bpm`. Default: `200.0`.

## `audio_sync`

Sync mode against the measured audio beats:

- `off` (default) — beats come from the tick timer, tempo from `bpm`; the
  measured beats are only remembered (the last one is visible in the debug
  log), `NEXT_BEAT`/`PREV_BEAT`/tap tempo work as before;
- `tempo` — the tempo follows the measured BPM, the phase is not aligned:
  a beat whose tempo differs by more than 0.3 BPM re-anchors the tick
  cycle; the beat offset against the music inside a bar is not corrected;
- `phase` — tempo **and** phase: measured beats feed the phase loop, and
  the timeline's own beats are emitted by a single-shot timer on the points
  of its grid. Latency beyond half a period drops the beat (no catching up
  with a burst); beyond 20 ms the beat is emitted as is and the grid goes on.

The measured tempo is clamped to `bpm_min..bpm_max` (protection against
bogus detections). A manual tempo in `phase` (tap tempo) re-bases the loop
period but does not move the phase: the next series of measured beats
restores the measured tempo — "measurement wins over manual" (D7).

Convergence: after a start without music the grid runs at the base `bpm` and
locks onto the music within 4–8 measured beats (correction step up to 12 ms
per beat). After the lock the emission error is in the low milliseconds;
before it the divergence can reach 100–200 ms — that is the transient, not a
defect.

A ready-made config for the mode is `showtime-config.phase.example.json` in the
repository root: `pulse` capture, the `audio_clock` link, `waveform_info` in
the overlay and `react_to` on the slides stream. Slide and metadata paths in it
are placeholders — replace them.

## `sync_offset_ms`

Residual trim of the beat emission moment, ms. Default: `0.0`.

    t_emit = grid point − sync_offset_ms

- beats/slides lag behind the music → increase `sync_offset_ms`;
- beats/slides run ahead of the music → decrease `sync_offset_ms`.

In the editor this is not an input field but three buttons: "Late (+5 ms)",
"Early (−5 ms)" and "Reset 0" — the meaning stays one sign-defined number.
Do not subtract the capture latency here: it is already subtracted on the
`audio_stream` side (`capture_latency_ms`, see
[audio_stream](../../audio_stream/index-en.md)); `sync_offset_ms`
compensates render latency and taste, not the audio path. The phase loop
does NOT absorb this shift: it moves only the emission, while the clock grid
is still computed from the measured beats.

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

This section describes `audio_sync: off` and `tempo`. In `phase` the tick
cycle is not used: the timer is armed single-shot for a `BeatClock` grid
point (see [`audio_sync`](#audio_sync)) and the pattern progress is computed
from the clock, not from a tick counter.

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

What the timeline does with the stream is set by `audio_sync`: in `off` it
is only remembered (the last beat is visible in the debug log), in `tempo`
the clamped tempo is taken from it, in `phase` it drives the phase loop and
defines both tempo and phase.

Manual commands in `phase` are redefined: `NEXT_BEAT` emits a beat
immediately (shifting a periodic grid by one period is meaningless — the
points are the same), `PREV_BEAT` steps the pattern back, `RESET_BEAT`
moves the grid onto the last detected beat and resets the pattern progress.
`NEXT_PATTERN`/`PREV_PATTERN` work as in `off`: they change the pattern and
reset the progress.

## Two BPM values in the UI

The `bpm_info` panel shows two numbers only in `phase`: the configured tempo
and the measured one — e.g. "120.0 / 133.2". The configured one is `bpm` from
the config (or the last tap tempo), the measured one is the phase loop's
estimate from the music beats. In `off` the measured tempo is not applied,
in `tempo` it is the tempo — so there the label stays a single number. The
measured value is throttled: at most once per second and only on a change
above 0.3 BPM — otherwise the label flickers on every beat and adds repaints.

## Loss of lock

When no measured beats arrive for several periods, the lock is lost: the
grid free-runs on the last period, beats keep coming, and when the music
returns it re-locks within ≤8 beats. There is no dedicated UI status yet —
the loss is visible by the frozen measured BPM in the panel and in the debug
log.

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
  "bpm_max": 200.0,
  "audio_sync": "off",
  "sync_offset_ms": 0.0
}
```
