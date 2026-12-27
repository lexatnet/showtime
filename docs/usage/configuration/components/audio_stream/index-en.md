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
  "latency_msec": 10,
  "capture_latency_ms": null,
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

## `latency_msec`

Integer — the delivery quantum of the capture stream (`--latency-msec` of
`parec`), ms. Allowed 1..1000. Default: `30`.

This is **not** the device latency but the batch size: the quantum defines
how unevenly chunks arrive (measured arrival jitter std 3.3 ms at `10`,
10.5 at `30`, 31.4 at `100`). For phase sync set `10`: the arrival jitter
goes straight into the beat timestamp. The value is part of the measured
capture latency, so a calibration profile is valid only for the buffer mode
it was taken in.

## `capture_latency_ms`

Number or `null` — the constant "audio in the mix → our chunk" (`T_cap`),
ms: graph buffer, resampler, our read queue. It is subtracted from the time
of every detected beat (and therefore from every timeline decision made on
it).

- `null` (default) — the value comes from the calibration overlay next to the
  config; without a calibration, or with a profile taken on another device,
  the per-source default applies: `synth` 0, `pulse` 30, `wasapi` 20;
- a number — the value refined by click loopback (see "Capture latency
  calibration"). An explicit number in the config **wins** over the overlay:
  what is visible in the file is what works.

Why a separate field: the timeline grid follows the beat timestamps, so a
systematic timestamp shift is absorbed by the loop — everything looks
"synchronised" while the picture lags by a buffer. `capture_latency_ms` is
the only place where that shift is removed by measurement.
`sync_offset_ms` of the timeline is a different screw (taste and render
delay) and must not be mixed with it.

The optional `calibration` block only records where the value came from and
computes nothing:

```json
{
  "source": "pulse",
  "latency_msec": 10,
  "capture_latency_ms": 34.8,
  "calibration": {
    "device": "alsa_output.usb-headset.analog-stereo.monitor",
    "measured_at": "2026-12-26T13:42:58",
    "roundtrip_ms": 34.8,
    "spread_ms": 2.3,
    "source": "overlay"
  }
}
```

`calibration.source`: `manual` — a person typed the number, `auto` — a
platform measurement, `overlay` — a calibration profile.

## Capture latency calibration

The device and resampler latency is invisible from inside the process: on
PipeWire through the pulse layer `buffer_latency_usec`/`source_latency_usec`
are zero, and `pw-top` only shows the nominal quantum. The only source of
the number is clicks played into the same output and captured the same way
as in production:

```bash
showtime -c showtime-config.json --calibrate
```

The CLI action opens no window and changes nothing in the config:

1. takes `source`, `device`, `sample_rate` and `latency_msec` from
   `audio_stream`;
2. plays 8 clicks 500 ms apart into the current output (audible — do it
   while paused/silent) and reads the `parec` monitor with the same
   `latency_msec`;
3. prints the table "click / submit / arrival / round trip", the median, σ
   and the rejected outliers (bound is median ± 3·MAD; the first click after
   the player starts is usually a warm-up one);
4. on confirmation writes the profile to `<config-stem>.calibration.json`
   next to the config.

```json
{
  "version": 1,
  "profiles": [
    {
      "device_id": "alsa_output.usb-headset.analog-stereo.monitor",
      "source": "pulse",
      "capture_latency_ms": 34.8,
      "latency_msec": 30,
      "roundtrip_ms": 34.8,
      "spread_ms": 2.3,
      "method": "loopback",
      "measured_at": "2026-12-26T13:42:58"
    }
  ]
}
```

Measurement formula:

    T_cap = median(round trip) − T_out

`round trip` includes not only capture but also the output buffer (`T_out`):
samples handed over → sample in the mix. On Windows/WASAPI and classic
PulseAudio the API reports both (about 1 ms); on PipeWire through the pulse
layer the API reports nothing, so `T_out` is taken as 0 and the result keeps
an error up to the graph quantum (measured ~20 ms at `latency_msec` 10).
Hence the honest per-platform accuracy:

| platform | `T_cap` | what we know |
|---|---|---|
| Windows/WASAPI | `IAudioCaptureClient` + `IAudioClock` (QPC) | ~1 ms, automatic |
| classic PulseAudio | `pa_stream_get_latency` | 1–2 ms, automatic |
| PipeWire via the pulse layer | API returns 0 | loopback number, error up to a quantum |
| macOS CoreAudio | `AudioTimeStamp.mHostTime` | ~1 ms (not a target now) |

"Automatic" in this table is a property of the platform, not of the current
implementation: our capture is `parec`/`soundcard` without a stream of its own,
so the API values are not taken (see "Automatic latency measurement").

What calibration does **not** measure:

- `T_dac` (DAC/amplifier/headphones) — not measurable digitally; the audience
  hears the music with the same delay, so it is not part of the correction;
- bluetooth: the latency drifts by tens of ms and cannot be repeated — phase
  mode is barely usable there, do not apply the number;
- the slide render delay — that is the `sync_offset_ms` visual trim of the
  timeline, not the audio path.

Why not "just subtract 30 ms": 30 is a guess for pulse. Measured on one
device, `T_cap` together with the output buffer came out 19.6 ms at
`latency_msec` 10 and 34.8 ms at 30 — it depends on the device and on the
buffer mode. The profile therefore stores `latency_msec` and `device_id`:

- the profile applies only when the current device matches `device_id`
  (`null` with `source: "pulse"` resolves to
  `<default-sink>.monitor`); otherwise the value is not taken silently and
  the log says "measured on another device";
- changed the output (Jabra → HDMI) — recalibrate or delete the overlay
  file: the per-source default remains;
- the config directory is read-only (portable, Program Files) — the profile
  goes to the user app-data dir, the actual path is printed by the CLI and
  logged;
- writing is atomic (temp + rename), a repeated calibration replaces only its
  own device entry.

## Calibrating from the UI

The same measurement is available in the running app: right-click →
"Calibrate capture latency…", or the `show_calibration_dialog` action (assign a
key in the `ui_main` config; no default key). The dialog computes nothing itself — it shows the state, runs the
same measurement and writes the same overlay file:

![Capture latency calibration dialog](../../../../images/screenshot-calibration-dialog.png)

1. **State** — the effective `capture_latency_ms` and its source: "from the
   config", "from the calibration file" (with the date and spread), "default by
   source type", or "the calibration was measured on another device" (the value
   is not applied then, and the warning names the device it was measured on).
2. **Measure** — 8 clicks 500 ms apart into the current output; the sound is
   audible, so calibrate while paused. Capture goes the same way as in the show
   (`latency_msec` from the component). The run happens in the background: the
   window stays responsive and the table fills in when done.
3. **Click table** — "submitted / arrival / round trip" for each hit plus the
   summary: median, spread, `T_out` and `T_cap` (outliers are dropped by
   median ± 3·MAD — a warm-up click stays visible in the table but does not
   move the median).
4. **Apply** — writes the profile to `<config-stem>.calibration.json`, exactly
   like the CLI, and applies the value to the running `audio_stream`
   immediately: the next recognised beat is computed with the new correction,
   no restart needed. The user config is not modified.
5. **Reset to default** — removes the profile of THIS device from the overlay
   (other entries and the config file are untouched) and returns to the default
   by source type. When no entries are left, the overlay file is deleted.
6. **Late (+5 ms) / Early (−5 ms)** — nudges the accepted value by 5 ms (e.g.
   when the sound path floats). This is a correction of the sound path — the
   visual `sync_offset_ms` trim of the timeline lives separately and never
   replaces the measurement by eye (D13).

The accuracy line under the state says honestly what the platform provides: on
PipeWire's pulse layer the output buffer is included (error up to one graph
quantum), on WASAPI/classic PulseAudio it is about 1 ms.

## Automatic latency measurement

The question "let the app take the latency from the system" is not about a
setting: it is about owning an object that carries a system timestamp. Showtime
owns none on any platform:

| platform | what the platform provides | how our capture works |
|---|---|---|
| PipeWire via the pulse layer (Linux) | `pactl` on our stream: `buffer_latency_usec` 0.0, `source_latency_usec` 0.0, `resample_method` = PipeWire; `pw-top` — the nominal quantum only | `parec` subprocess: no `pa_stream` of our own, `pa_stream_get_latency` has nothing to be called on |
| classic PulseAudio | `pa_stream_get_latency` — for your OWN `pa_stream` | same `parec`, the API is out of reach |
| Windows/WASAPI | `IAudioCaptureClient::GetBuffer` (`pu64QPCPosition`), `IAudioClient::GetStreamLatency`, `IAudioClock` | the `soundcard` recorder: its public API has none of these fields |

Measured on this machine (PipeWire 1.6.2 through the pulse layer, 10 ms
quantum): server "PulseAudio (on PipeWire 1.6.2)", `parec` is visible in
`pactl -f json list source-outputs`, but both latency fields are 0.0 and the
resampler is PipeWire. The zero is not "latency is zero" but "there is no
number": substituting it would drop the correction entirely and leave the
picture lagging by the whole audio path. The probe that tells the two apart is
`scripts/latency_sources_probe.py` (it prints either "does not report" or
"reports, usec").

A second native capture client (ctypes/COM next to `parec`/`soundcard`) was
rejected (D15): it wins about 1 ms on platforms with the API and nothing on the
current one, while doubling the failure surface — a foreign library crash in the
worker thread. So there is no system value, the number appears only through
calibration, and the source is named on every surface: "from the config", "from
the calibration file (method loopback, …)", "default by source type".

The capture latency is **never adjusted at runtime**: `capture_latency_ms` does
not follow the average phase error of the loop. Such a shift is
indistinguishable from a real phase shift — the loop absorbs it and the sync
"converges" to a wrong grid. The value is changed only by calibration (CLI
`--calibrate`, the dialog, the overlay file) and by editing the config; the ban
is enforced by a test that fails on any new writer of this field.

A noisy measurement and a bluetooth device are visible before the sync starts
looking broken:

- profile round-trip σ above 5 ms — the warning "the measurement is unstable,
  repeat it in silence" in the dialog and in the source line; the value is
  still applied: this rates the measurement, it does not reject it;
- the device looks like bluetooth (`bluez_output.*`/`bluetooth` in the name, or
  the `pactl` properties `device.api`/`device.bus`/`device.icon_name`) — the
  warning "the latency drifts, phase is barely usable". Phase mode does not
  hold on such a device, and the number is a rough estimate at best.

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
[ui/main](../ui/main/index-en.md)): a live wave of the signal filling the
whole widget height, gradient strips with detected (top) and
timeline-generated (bottom) beat columns, a timeline grid, a phase Δ chip
in the top-right corner, a red segment on overload (only the points above
the 0.95 threshold).

The envelope arrives at the UI together with the detected beat of the same
chunk, and both carry time: wave points are in capture time (a chunk's last
point), the beat is the onset position in the same scale minus
`capture_latency_ms`. Markers are laid out by that time, so a column sits
where the beat sounded rather than where the message arrived. Alignment
accuracy is one chunk (~12 ms at 44.1 kHz/512): every envelope point is a
peak of its own chunk dated by the chunk end. The absolute sound-path offset
(`capture_latency_ms`, ≈20 ms) is common to both markers, so the relative
position of the grid and a detected beat is exact, while the phase error
comes from the Δ chip — computed from timestamps, not from pixels.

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