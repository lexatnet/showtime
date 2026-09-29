[Select Language](index.md)
[User guide](../../index-en.md) >
[Use cases](../index-en.md) >
[Slideshow synced to music](index-en.md)


# Slideshow synced to music

Goal: slides switch to the rhythm of the music playing on your system.
Two components are added to the "quick start" set:

- [`audio_stream`](../../configuration/components/audio_stream/index-en.md) — captures audio
  (the system output mix) and extracts beats and accents from it;
- [`monitor_logger`](../../configuration/components/monitor/logger/index-en.md) — optional,
  logs the beat stream (handy for checking that beats are actually flowing).

Consumers (`slides_stream`, `ui_main`) work with `audio_stream` over the same
`beats_stream` protocol as with the timeline — the slide stream needs no changes.

## Configuration

```json
{
  "components": [
    {
      "type": "slides_source_folder",
      "name": "main-slides-source",
      "path": "</home/user/photos/>"
    },
    {
      "type": "audio_stream",
      "name": "main-audio-stream",
      "source": "pulse",
      "device": null
    },
    {
      "type": "slides_stream",
      "name": "main-slide-stream"
    },
    {
      "type": "ui_main",
      "name": "main-ui",
      "main_window": {
        "shortcuts": [
          { "trigger": "Space", "action": "toggle_pause" },
          { "trigger": "Right", "action": "display_next_slide" }
        ],
        "overlay": {
          "widgets": [
            { "type": "beat_info", "area": "top-left" },
            { "type": "spacer", "area": "top-left" },
            { "type": "bpm_info", "area": "top-right", "sizing": { "horizontal": "maximum", "vertical": "maximum" } },
            { "type": "spacer", "area": "bottom-right" },
            { "type": "waveform_info", "area": "bottom-right", "sizing": { "horizontal": "maximum", "vertical": "maximum" } }
          ],
          "layout": {
            "type": "grid",
            "rows": [ { "row": 0, "stretch_factor": 1 }, { "row": 1, "stretch_factor": 3 } ],
            "columns": [ { "column": 0, "stretch_factor": 1 }, { "column": 1, "stretch_factor": 3 } ],
            "areas": [
              { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } },
              { "name": "top-right", "row": 0, "column": 1, "layout": { "type": "vbox", "nested": { "alignment": ["top","right"] } } },
              { "name": "bottom-right", "row": 1, "column": 1, "layout": { "type": "vbox", "nested": { "alignment": ["bottom","right"] } } }
            ]
          }
        }
      }
    }
  ],
  "connections": [
    { "protocols": ["slides_source"], "sources": ["main-slides-source"], "targets": ["main-slide-stream"] },
    { "protocols": ["beats_stream"], "sources": ["main-audio-stream"], "targets": ["main-slide-stream", "main-ui"] },
    { "protocols": ["slides_stream"], "sources": ["main-slide-stream"], "targets": ["main-ui"] },
    { "protocols": ["slides_stream_control"], "sources": ["main-ui"], "targets": ["main-slide-stream"] },
    { "protocols": ["beats_stream_control"], "sources": ["main-ui"], "targets": ["main-audio-stream"] }
  ]
}
```

Without the hook, slides switch on every beat. The `on_recept_beat` hook can
make switching rarer — e.g. only on strong accents: see
[Reacting to beats: hook scripts](../beat-hooks/index-en.md).

## What you should see

![A slide and the overlay: beats, BPM, waveform](../../../images/screenshot-main-window.png)

1. Play music in any system player — `audio_stream` analyzes the output
   mix; no separate audio input into the application is needed.
2. The overlay shows beats (`beat_info`), measured BPM (`bpm_info`) and
   the waveform (`waveform_info`).
3. Press `Space` (start/pause) — audio capture is started over the
   `beats_stream_control` channel together with the show.

## Troubleshooting

- Empty overlay, flat waveform: nobody pressed `Space` — capture does not
  start on its own, `toggle_pause` starts it.
- "Silence" while music plays: check that `device` points to a monitor
  port (`null` — the output mix of the default sink; a microphone only
  helps if the whole room sings along). Device list:
  `pactl list short sources`; the configuration editor has `Refresh` and
  `Check` buttons.
- Prefer a fixed tempo instead of live audio — use
  [`beats_stream_timeline`](../../configuration/components/beats_stream/timeline/index-en.md)
  instead of `audio_stream` (see `showtime-config.example.json`).
