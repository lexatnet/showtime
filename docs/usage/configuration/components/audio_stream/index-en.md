[Select Language](index.md)
[User guide](../../../index-en.md) >
[Configuration](../../index-en.md) >
[Components](../index-en.md) >
[The `audio_stream` component](index-en.md)


# The `audio_stream` component

A beat-stream source driven by **captured audio**: the component listens to
an audio stream (the system output mix or a mic/line input), detects beats
and accents, and publishes them through the shared `beats_stream` protocol —
consumers (slide stream, waveform, BPM panel) work with it exactly like
with the timeline and need no extra configuration.

The component also publishes the measured BPM (for `follow_bpm` of
`beats_stream_timeline`) and the signal envelope (for the `waveform_info`
widget).

```json
{
  "type": "audio_stream",
  "name": "<component-name>",
  "source": "pulse",
  "device": null,
  "sample_rate": 44100,
  "sensitivity": 1.0,
  "beats_per_pattern": 4,
  "synth_bpm": 120.0,
  "follow_bpm": false
}
```

## `type`

The component type. Common field for all components; for this component
type: `audio_stream`.

## `name`

Unique component name, used in the connections section.

## `source`

String, capture source selection. Available values:

- `pulse` — real capture via PulseAudio (`parec`). On Linux this connects
  to the **system output mix** (monitor port): everything the system plays
  is analyzed. Requires the `pulseaudio-utils` package.
- `synth` — built-in synthetic click track (`synth_bpm`); a source for
  tests and wiring checks without real audio, CI-friendly.

Default: `synth`.

There is no Windows source yet (WASAPI loopback is pending) — on Windows
only `synth` works.

## `device`

String or `null` — capture device for `source: "pulse"`.

- `null` (default) — capture the output mix of the default sink (monitor
  port), i.e. "whatever the system plays".
- a device name — a specific PulseAudio source: another sink's monitor, a
  microphone, or a line input.

In the configuration editor the field is filled from the PulseAudio source
list automatically (the `Обновить` (Refresh) button re-reads the list;
«По умолчанию» (default) means `null`). Monitors and microphones/line
inputs are shown separately; if `pactl` is unavailable the name can be
typed manually. The `Проверить` (Test) button runs a short (~2 s) test
capture of the chosen device and reports the result: signal, silence, or
a device error.

List available devices with:

```bash
pactl list short sources
```

Names like `<sink-name>.monitor` capture an output mix; the rest are
microphones/line inputs. Usually you want a monitor: a microphone records
the room, not the output mix. Put the chosen name into `device`:

```json
{ "source": "pulse", "device": "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor" }
```

Device names are machine-specific: a config with an explicit `device` is
not portable between machines without editing (`null` is the safe
"default" choice).

With a missing/failing device the capture produces no data — no beats are
detected; the `waveform_info` oscilloscope shows a flat (silent) wave.
If the configured name is not found among PulseAudio sources, a warning
with the list of available monitors is logged at startup; a silent
monitor (nothing playing in the system) is silent too — play something
and run `Проверить` (Test) again.

## `sample_rate`

Integer — capture sample rate, Hz. Allowed 8000..192000. Default: `44100`.
Normally there is no need to change it: the value is passed both to `parec`
and to the analyzer, so signal and tempo stay consistent.

## `sensitivity`

Float — beat-detection sensitivity multiplier. Allowed 0.1..4.0.
Default: `1.0`.

- quiet signal, missed beats — increase it (e.g. `1.5`);
- noisy signal, spurious beats — decrease it (e.g. `0.7`).

Applied on the next capture start (a source change via the control channel
restarts the capture).

## `beats_per_pattern`

Integer — how many consecutive beats form one pattern (cycle) of the
`audio_stream` component. Allowed 1..32. Default: `4`. It affects the beat
part (`pattern_part`) consumers see: with `4` the beats go as 1/4, 2/4,
3/4, 4/4.

## `synth_bpm`

Float — the tempo of the synthetic click track for `source: "synth"`.
Allowed 10..400. Default: `120.0`. Not used with real capture (`pulse`).

## `follow_bpm`

Reserved: the component always publishes the measured BPM (see the
integration below). The flag itself has no effect in the component's config;
tempo and phase tracking are done on the **consumer** side — by the
`audio_sync` mode of `beats_stream_timeline` (`tempo` or `phase`; the legacy
`follow_bpm` flag there is read as `tempo`, see
[timeline](../beats_stream/timeline/index-en.md)).

## Wiring in the configuration

The component is a **source** for two protocols and a **target** for one:

```json
{
  "connections": [
    {
      "protocols": ["beats_stream"],
      "sources": ["main-audio-stream"],
      "targets": ["main-slide-stream", "beat-stream-monitor"]
    },
    {
      "protocols": ["audio_clock"],
      "sources": ["main-audio-stream"],
      "targets": ["main-beats-stream"]
    },
    {
      "protocols": ["audio_control"],
      "sources": ["main-ui"],
      "targets": ["main-audio-stream"]
    }
  ]
}
```

- `beats_stream` — beats for consumers (slide stream etc.); one-to-many
  links are allowed. Every beat carries `t_ns` — the monotonic time of the
  hit in the audio stream (capture latency already subtracted).
- `audio_clock` — measured beats for the timeline: beat time, BPM and onset
  strength. The recipient is `beats_stream_timeline` (the target of this
  protocol); the UI does not receive the measurement. The link may be absent
  from the config — then nothing consumes the stream.
- `audio_control` — control (start/stop, source change, sensitivity,
  enabling the envelope) and component responses (state, measured BPM,
  envelope for `waveform_info`). The source is `ui_main`.

A full example of the "audio → beats → slides + monitoring" wiring:

```json
{
  "components": [
    { "type": "audio_stream", "name": "main-audio-stream", "source": "pulse" },
    { "type": "slides_stream", "name": "main-slide-stream", "hooks": {} },
    { "type": "monitor_logger", "name": "beat-stream-monitor" },
    { "type": "ui_main", "name": "main-ui" }
  ],
  "connections": [
    {
      "protocols": ["beats_stream"],
      "sources": ["main-audio-stream"],
      "targets": ["main-slide-stream", "beat-stream-monitor"]
    },
    {
      "protocols": ["audio_control"],
      "sources": ["main-ui"],
      "targets": ["main-audio-stream"]
    }
  ]
}
```

### Measured beats for the timeline (`audio_clock`)

The timeline (`beats_stream_timeline`) receives the measurement over a
separate one-way `audio_clock` protocol: the audio component is the source,
the timeline is the target. The payload is the time of the detected beat in
monotonic nanoseconds, the measured BPM and the onset strength. The stamp
comes from a sliding "sample ↔ time" model rather than from the moment the
detector reported the beat, and the capture latency (`capture_latency_ms`)
is already subtracted from it.

```json
{
  "protocols": ["audio_clock"],
  "sources": ["main-audio-stream"],
  "targets": ["main-beats-stream"]
}
```

What the timeline does with the stream is set by its `audio_sync`: in `off`
it only remembers the last beat (visible in the debug log) and keeps the
tempo from `bpm` as before; in `tempo` it takes the clamped tempo from the
measurement; in `phase` it feeds the phase loop and emits its own beats on
its grid — then both tempo and phase are tracked. `NEXT_BEAT`/`PREV_BEAT`
and tap tempo work as before in `off`/`tempo`; in `phase` their meaning is
redefined (see timeline).

### Oscilloscope

To see in the UI what is being captured and whether beats are detected,
add the `waveform_info` widget to `ui_main` (see
[ui/main](../ui/main/index-en.md)): a live wave of the signal, a narrow
detected-beat track on top, a timeline-generated beat track below, a red
line on overload.

The envelope arrives at the UI together with the detected beat of the same
chunk: the beat marker is placed at the same wave point as the signal value,
so no time-based synchronisation is needed. The alignment accuracy is one
chunk (~12 ms at 44.1 kHz/512); the analyser's decision latency is not
compensated.

Detected beats are emitted to `beats_stream` with `origin: "audio"`; the
`waveform_info` widget never puts them on the lower track again — that track
shows only timeline beats (`origin: "timeline"`), which arrive
asynchronously over the same channel. Without a timeline in the config the
lower track stays empty — expected, not a capture defect.

## Runtime control

Over the `audio_control` channel the UI can:

- **start/stop** — start and stop the capture; no beats are emitted until
  started;
- **set_source** — switch `synth`/`pulse` on the fly (capture restarts);
- **set_sensitivity** — change sensitivity (applied from the next capture
  start);
- enable the envelope stream: the UI does this automatically at startup if
  the `ui_main` config contains the `waveform_info` widget.

## Troubleshooting

- **No beats, empty wave** — the capture is not started or the device
  produces no data. Check `pactl list short sources` (Linux) that the
  monitor source exists and is active (is anything playing?), try
  `device: null`.
- **Too many / chaotic beats** — decrease `sensitivity`.
- **Missed beats** — increase `sensitivity`; make sure the music tempo is
  reasonably steady (aubio converges on a stable rhythm).
- **Check without sound** — switch `source` to `synth`: if beats and the
  oscilloscope work with synth, the problem is in the capture
  (device/`parec`), not in the component wiring.
