[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[ui](../index-en.md) >
[`ui_main` component](index-en.md)


# `ui_main` component

Represents the application graphical interface: the main window, slide display, an information overlay, and hotkey control.

```json
{
  "type": "ui_main",
  "name": "<component-name>",
  "main_window": {
    "overlay": {
      "layout": {
        "type": "grid",
        ...
      },
      "widgets": [
        {
          "type": "<widget-type>",
          "area": "<area-name>"
        }
      ]
    },
    "shortcuts": [
      {
        "trigger": "<key-sequence>",
        "action": "<action-name>"
      }
    ]
  }
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `ui_main`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## Connections

The `ui_main` component is wired in the `connections` section as follows:

- receives beats - the `beats_stream` protocol (source - the beat stream);
- receives the slide stream - the `slides_stream` protocol (source - the slide stream);
- receives/sends slide metadata - the `metadata_control` protocol (the metadata component);
- sends beat stream control - the `beats_stream_control` protocol (start/stop, setting BPM) and `beats_stream_timeline_control` (beat and pattern switching);
- sends slide stream control - the `slides_stream_control` protocol (next/previous slide).

Connection diagram:

```mermaid
flowchart LR
    UI[ui_main]

    BT["beats_stream_timeline"] -->|beats_stream| UI
    SLS["slides_stream"] -->|slides_stream| UI
    SLS -.->|slides_stream: prediction| UI
    MD["metadata_json"]

    UI -->|beats_stream_control| BT
    UI -->|beats_stream_timeline_control| BT
    UI -->|slides_stream_control| SLS

    UI ---|metadata_control: request/response| MD
```

Inside the window, incoming data is distributed as follows:

```mermaid
flowchart TD
    BEAT["signal_beat"] --> BIW["beat_info<br/>(beat progress)"]
    BEAT --> BIW2["bpm_info<br/>(tempo)"]
    SLIDE["signal_slide"] --> DISP["Display<br/>(scaling + showing)"]
    SLIDE --> SSI["slides_stream_info<br/>(queue progress)"]
    STATE["signal_state<br/>(slides_stream_control)"] --> SSI
    DISP --- OVL["Overlay (widgets by areas)"]
    KEYS["shortcuts"] -->|action/script| CTRL["control channels"]
    KEYS -->|"push_slide_metadata"| META["slide metadata"]
```

## `main_window`

Main window configuration section. Contains subsections: `overlay` (an overlay on top of the slide), `docks` (dock panels around the display), `display` (image scaling strategy) and `shortcuts` (hotkeys).

### `docks`

Optional dock panels section: panels around the central display that can be
dragged with the mouse, attached to window sides, grouped into dock tabs
(`tab_with`) and detached into floating windows. The overlay (if configured)
keeps working on top of the display simultaneously with the panels.

```json
{
  "docks": {
    "panels": [
      { "id": "mix", "title": "Mix", "area": "right",
        "tabs": ["bpm_info", "beat_info"] },
      { "id": "audio", "tabs": ["waveform_info"], "area": "bottom", "size": 120 }
    ],
    "fullscreen_default": "clean",
    "overlay_visible": true,
    "single_window": true,
    "layouts": { }
  }
}
```

Fields:

- `panels` - array of panel containers. Each panel:
  - `id` - unique panel name (the key of the `dock_state` layout), required;
  - `tabs` - array of widget tab types for the panel (the same set as
    `overlay.widgets`); each widget is one tab inside the panel, required
    (at least one tab); one type can live in at most one panel or one
    overlay section;
  - `title` - panel title (optional; defaults to the first tab's title);
  - `area` - start zone: `left`, `right`, `top` or `bottom` (default `right`);
  - `tab_with` - `id` of the panel to start as a dock tab with in the same
    window zone (optional; these are tabs BETWEEN panels — not to be
    confused with widget tabs INSIDE a panel);
  - `floating` - start placement: floating window (`true`) or attached
    panel (optional);
  - `size` - start width (left/right) or height (top/bottom) of the zone
    in pixels (optional);
- `widgets` - deprecated format "one record = one panel with a single tab"
  (fields `type`/`area`/`tab_with`/`floating`/`size`). Old configs are read
  without changes: records are automatically converted into panels with
  `id = type`;
- `dock_state` - base64-serialized layout state (`QMainWindow.saveState`).
  Written automatically by the application when the window closes and takes
  priority over `panels` (the layout is restored from it if valid; a garbage
  value is ignored — the layout from `panels` is used);
- `single_window` - single-window mode (default `true`): `false` detaches
  all panels into floating windows at startup (the display stays free in
  the main window). Toggled via "Windows → Single window mode" and written
  back to the config on window close;
- `layouts` - layout presets (default empty): name -> base64 `dock_state`.
  Saved via "Windows → Save layout as…", switched by picking a preset in
  the "Windows" menu (the active one is check-marked);
- `fullscreen_default` - fullscreen variant for `enter_fullscreen`/
  `toggle_fullscreen`: `clean` ("clean show": display + overlay, panels
  hidden) or `panels` (panels visible). Default: `clean`;
- `overlay_visible` - overlay visibility at startup. Default: `true`.

Panels are managed via the "Panels" menu in the window (and the right-click
context menu): each panel has a submenu with checkboxes for all widget types
(checked = tab in the panel; toggling adds/removes the tab) and a
"Remove panel" item; a type that is not placed yet is shown as a separate
checkbox and creates a new panel with a single tab. The panel set and their
placement are saved on window close into `dock_state` (the `panels` record
is updated too) and restored on the next start.

The "Windows" menu holds macro operations over all panels: "Dock all
panels" (dock floating panels back into their default zones), "Float all
panels" (turn every panel into a floating window), "Reset layout" (clear
`dock_state`; panels return to the zones from `panels`). Floating panel
geometry (size and position, including on a second monitor) is stored in
`dock_state` and survives a restart.

Hotkey actions: `enter_fullscreen_clean`, `enter_fullscreen_panels`
(see `shortcuts`) and `toggle_overlay` (hide/show the overlay; the state is
saved into `overlay_visible`).

Forms (`slide_metadata_form` and future ones) are placed as regular panels;
a form placed neither in a panel nor in the overlay opens modally
(see [widgets](#widget-details)).

### `display`

Optional section configuring image scaling when a slide is displayed.

```json
{
  "display": {
    "scale_mode": "fit",
    "background_color": "#000000",
    "blur_radius": 30.0
  }
}
```

Fields:

- `scale_mode` - scaling strategy. Available values:

| Value | Description |
|---|---|
| `fit` | fit into the display keeping the aspect ratio (the whole slide is visible, borders possible). The default mode. |
| `stretch` | stretch over the whole display without keeping the aspect ratio |
| `fill` | fill the display keeping the aspect ratio (the excess is cropped off-screen) |
| `fit_width` | scale by display width without distortion (vertical excess goes off-screen) |
| `fit_height` | scale by display height without distortion (horizontal excess goes off-screen) |
| `fit_color_bg` | fit keeping the aspect ratio; the empty borders are filled with `background_color` |
| `fit_blur_bg` | fit keeping the aspect ratio; the borders are filled with an enlarged blurred copy of the image (scaled by width or height - whichever covers the display aspect-wise) |
| `fit_blur_mirror_bg` | like `fit_blur_bg`, the background copy is additionally mirrored along the missing axis |
| `fit_blur_gradient_bg` | like `fit_blur_bg`, the blur visually intensifies towards the frame edges |
| `original_size` | no scaling (1:1) |
| `ken_burns` | fit with a slow drift/zoom (Ken Burns) |

Example: a portrait slide in the `fit_blur_bg` mode - the borders show the enlarged defocused copy of the frame.

![Portrait slide in the fit_blur_bg mode, blurred copy on the borders](../../../../../images/screenshot-display-fit-blur-bg.png)

- `background_color` - fill color of the empty borders for the `fit_color_bg` mode (string, e.g. `"#101010"`). Default: `"#000000"`.
- `blur_radius` - defocus radius of the background copy for the `fit_blur_*` modes. Default: `30.0`.

In the `fit_blur_*` modes the background copy is not computed at show time: it is prepared in a background thread together with the image (immediately on receiving the prediction of the next show, see [`slides_stream`](../../slides_stream/base/index-en.md#show-deadline-t_due)) and cached by the triple "slide, display area size, `blur_radius`". Resizing the window or changing the radius invalidates the entries and the background is recomputed. If the background is not ready for the show (the first slide, no prediction, the size changed at the moment of the transition), it is computed on the spot: the slide is shown as usual, only the deadline accuracy is lost.

The total size of prepared backgrounds is limited to 128 MB: the oldest entries are evicted on overflow, so memory does not grow with the length of the show. In the acceptance run (5120x1354 window, `fit_blur_bg`, `blur_radius` 30) the frame is on screen 10 ms after the show deadline (median), and no later than 12 ms in 95 % of the shows; at 1600x922 - 6 and 8 ms.

An invalid `scale_mode` value is rejected at config load. The section is optional: without it the `fit` mode with a black background is used.

### `overlay`

The overlay is a translucent information layer on top of the slide. It consists of two parts: `layout` (the area layout) and `widgets` (widgets placed into the areas).

#### `layout`

The layout describes the structure of areas into which widgets are placed. Three layout types are supported:

- `grid` - a grid;
- `vbox` - a vertical box;
- `hbox` - a horizontal box.

Common optional field for all types:
- `debug` - boolean; when `true`, enables the debug display mode for the areas.

##### `grid` layout

```json
{
  "layout": {
    "type": "grid",
    "rows": [ { "row": 0, "stretch_factor": 1 } ],
    "columns": [ { "column": 0, "stretch_factor": 1 } ],
    "areas": [
      { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } }
    ]
  }
}
```

Fields:
- `rows` - array of grid rows. Each row: `row` - the row index, `stretch_factor` - stretch coefficient (how much of the vertical space the row takes relative to others).
- `columns` - array of grid columns. Each column: `column` - the column index, `stretch_factor` - stretch coefficient.
- `areas` - array of areas. Each area: `name` - unique area name (widgets reference it), `row`/`column` - the area position, `layout` - a nested layout of the area (e.g. `hbox` or `vbox` to align the content inside the area).

##### `vbox` and `hbox` layouts

```json
{
  "layout": {
    "type": "vbox",
    "nested": { "alignment": ["top", "right"] }
  }
}
```

Fields:
- `direction` - stacking direction. For `vbox`: `top_to_bottom` (default) or `bottom_to_top`. For `hbox`: `left_to_right` (default) or `right_to_left`.
- `alignment` - alignment of the content inside the layout. A list of values: `leading`, `left`, `right`, `trailing`, `h_center`, `justify`, `absolute`, `horizontal_mask`, `top`, `bottom`, `v_center`, `center`, `baseline`, `vertical_mask`. A horizontal and a vertical value can be combined, e.g. `["center", "top"]`.
- `areas` - array of nested areas (same as `areas` of `grid`, but without the `row`/`column` fields).
- `nested` - settings for stacking nested areas: `alignment` - alignment of nested areas/widgets.

#### `widgets`

Widgets are placed into the areas defined in `layout`. Each widget consists of the fields:

- `type` - the widget type;
- `area` - the name of the area the widget is placed into (see `layout.areas[].name`);
- `styles` - widget styles (optional): `background` - background color as a string (e.g. `"white"`);
- `sizing` - size policy (optional): `horizontal` and/or `vertical`. Available values: `fixed`, `minimum`, `maximum`, `preferred`, `expanding`, `minimum_expanding`, `ignored`.

Available widget types:

| Type | Shows | Data source |
|---|---|---|
| `spacer` | nothing — an empty filler | — |
| `beat_info` | beat progress, pattern name, part, accent, accent history | `beats_stream` |
| `bpm_info` | current BPM value | `beats_stream_control` |
| `slides_stream_info` | slide stream progress (current / total) | `slides_stream_control` |
| `waveform_info` | oscilloscope of the captured audio with two beat tracks (detected and generated), the timeline grid and a phase Δ chip | `audio_control` (link with `audio_stream`), `beats_stream` (link with `beats_stream_timeline`) |
| `slide_metadata_form` | slide metadata form (tags, rate) — panel/overlay/modal | current slide metadata (`metadata_control`) |

`styles` and `sizing` apply to every type; there are no other per-widget
fields — configuration boils down to picking an `area` plus optional
styles and size policy.

### Widget details

#### `spacer`

An empty transparent filler widget with an expanding size policy
(`expanding/expanding`). Useful as a spacer: it reserves part of an area
so a neighbouring widget is pushed to the desired edge (combined with the
`alignment` of the area's nested layout).

#### `beat_info`

Current beat information panel: beat progress, pattern name, beat part
(`1/4`, `2/4`, ...), accent and recent accent history. Data comes over
the `beats_stream` channel — the widget is alive if the config has a
`beats_stream` → `ui_main` link (source: `beats_stream_timeline` or
`audio_stream`). Without a beat stream it shows zeros / an empty history.

Timeline beats are shown: a detected beat has no pattern, and its
`pattern_*` fields are fabricated (onset energy instead of accent, an
`index % beats_per_pattern` position), so in a mixed stream the widget skips
them. The exception is a configuration without a timeline: until the first
grid beat arrives the widget shows detected beats (named `audio`) so the panel
is not dead.

The pattern length for the progress bar and the steps scale is the maximum
over the received parts: fractions are reduced (`1/4`, `1/2`, `3/4`, `1`), so
the denominator of the current part is not the pattern length. A pattern
change rebuilds the length.

#### `bpm_info`

Current BPM value. Updated from the `beats_stream_control` channel
state: the timeline tempo (including adjustments made by `follow_bpm`
of `beats_stream_timeline`). Requires a `beats_stream_control` →
`ui_main` link.

#### `slides_stream_info`

Slide stream progress: the current slide number and the total playlist
length. Updated from the `slides_stream_control` channel state (a
`slides_stream_control` → `ui_main` link is required). Shows zeros
until slides are loaded.

#### `waveform_info`

Oscilloscope of the `audio_stream` component's audio: a scrolling
history of the input signal envelope (~6 seconds, latency under 0.1 s).
The wave fills the whole widget height — its edges are the amplitude
maximum; on overload (envelope > 0.95) only the segment that crossed the
threshold turns red. The threshold has hysteresis: the red persists until the
signal drops to 0.90, so a short clip does not break into separate dots.

Along the top and bottom edges there are gradient-darkened marker strips
(24 px when the widget is at least 120 px high, otherwise 1/5 of the
height). Inside a strip there are beat columns: detected ones on top,
timeline-generated ones below. The column width is fixed (3 px with a
bright 5x2 px cap), its height follows the accent (8–100 % of the strip):
a strong hit gives a tall column, a weak one a short column. A detected
beat's accent is hit strength (the analyser does not determine a true
downbeat), a generated beat's accent is an honest fraction of the pattern
structure. Markers are placed on the buffer's time axis by their OWN
timestamp: a generated beat uses its planned grid point (`Beat.t_ns`), a
detected one uses the dated onset that arrives together with the envelope.
A beat whose time is beyond the buffer's right edge is invisible until a
chunk covers it (20–40 ms); in `off`/`tempo` there is no planned timestamp,
so the marker sits on the freshest point ("now"); a beat that arrives before
the first chunk waits for it instead of being lost.

A timeline grid runs over the wave: light vertical lines at the places
where a beat was generated, so you can see whether a detected hit lands on
our grid. The top-right corner holds a Δ chip: the median error over the
last 8 pairs "detected beat ↔ nearest grid point" in milliseconds, Δ =
measured − planned. Sign: a negative Δ means the sound arrives before our
point and we lag; a positive one means we run ahead. Colour by |Δ|: green
up to 10 ms, yellow up to 20 ms, red above. A pair is formed only when the
beat is within half a grid period; with no pairs there is no chip. The
grid and Δ work in phase mode (`audio_sync: "phase"` of
`beats_stream_timeline`): in `off`/`tempo` a timeline beat carries no
timestamp.

Δ is a measure of how well the loop tracks, not of absolute synchronisation
with the music: the loop absorbs a constant offset of the sound path into
its own grid, so Δ converges to zero at any `capture_latency_ms`. The
absolute offset is fixed by capture-latency calibration (see
[audio_stream](../../audio_stream/index-en.md)) and by `sync_offset_ms` on
the timeline; for the first tens of seconds after start Δ shows the
not-yet-converged transient (up to hundreds of ms).

Pairs are also visible on the picture itself: a detected beat's column is
joined to its grid point's line by a light bracket a little below the wave's
centre line (the axis itself is taken by the wave and would swallow the
line). The bracket's ends sit on the column and on the line, so its length
is the phase error in pixels and its side is the sign: a bracket to the left
of the grid line means the hit came before our point (we lag), to the right
means we run ahead. The freshest pair carries Δ in milliseconds above its
bracket, in the same colour as the chip; the other brackets have no number —
labels would merge on a dense grid and the chip gives the history anyway. No
bracket is drawn when a beat has no pair within half a period or one of its
ends has already been evicted from the buffer. The window's period is taken
from neighbouring grid points (median of distances), not from the config:
after a pattern change the old step would pull the bracket to a wrong point.
The bracket and the chip pair events by the same rule — "nearest point
within half a period" — but the chip takes the median of the last eight
errors while each bracket shows its own pair.

In phase mode the loop reports a verdict for every detected beat, and the
column's colour is that verdict: an accepted beat is yellow as before; one
the loop rejected (|error| ≥ a third of the period — a false hit or a phase
jump) is dimmed grey; one that triggered a relock (three rejections in a row,
grid moved onto that beat) is red. A rejected or relocked beat gets no
bracket: it did not move the grid, and a bracket would draw an error the
loop did not trust.

An expected sub-beat (`OFF_GRID`) is light grey and opaque. This is how a
detection outside the latched tempo band looks: e.g. the detector caught the
doubled level (an expected sub-beat), or the track changed and there has been
no tap at the new level yet. The grid is fine and does not move, no relock is
triggered, and such a beat gets no bracket either. The verdict only exists
with a tap-latched level (see
[`tap_octave`](../../beats_stream/timeline/index-en.md)): without a tap a
detection outside the band gives the usual rejected/relock verdicts.

The verdict travels as a separate `phase_feedback` signal over the same
`beats_stream` link from the timeline as the beats themselves — no extra
links are needed; without that link the columns stay yellow.

Markers live on the buffer's time axis: they freeze together with the wave
on pause and are evicted together with it. Therefore the horizontal gap
between a column and a grid line IS the phase error (scale: about 1.5 px per
11.6 ms with a 6 s window across the widget width), not a difference of
message arrival times. Both markers are drawn in acoustic time while the
wave points are in capture time, so both the column and the grid line sit
`capture_latency_ms` (≈20 ms, 2–3 px) to the left of their impulse: the
shift is common, so comparing the grid with a detected beat is unaffected.
Absolute synchronisation is not read from the picture — Δ and latency
calibration are for that. Detected beats are never duplicated on the lower
track (a beat in `beats_stream` carries `origin`: `audio` | `timeline`, and
the UI passes only `timeline` beats to the lower track). Requires:
1. an `audio_control` link: `ui_main` (source) → `audio_stream` (target);
2. the `waveform_info` widget in `ui_main` — when present, the UI enables
   envelope streaming on the audio component side automatically;
3. a running capture (Space): before start and after stop the wave is
   empty; with total silence it is a flat line (PipeWire suspends an
   idle sink). Capture configuration (`source`, `device`) — see
   [audio_stream](../../audio_stream/index-en.md);
4. a `beats_stream` link: `beats_stream_timeline` (source) → `ui_main`
   (target) — without it the lower track stays empty (expected for a
   configuration that only does audio detection);
5. a `beats_stream` link: `audio_stream` (source) → `ui_main` (target) —
   without it there is no Δ chip: the top columns are drawn from the chunk
   envelope, while a detected beat's timestamp arrives only as a
   `beats_stream` beat. The timeline grid and the lower columns work
   without this link.

```json
{
  "widgets": [
    { "type": "beat_info", "area": "top-left" },
    {
      "type": "bpm_info",
      "area": "top-right",
      "styles": { "background": "white" },
      "sizing": { "horizontal": "maximum", "vertical": "maximum" }
    }
  ]
}
```

#### `slide_metadata_form`

Slide metadata editing form: a tags line (separators — space/comma) and a
1–10 rate (the empty "—" value keeps the rate unchanged). The "Save" button
sends the metadata over the `metadata_control` channel (a `metadata_control`
→ `ui_main` link is required).

The placement is defined by the config:

- a `slide_metadata_form` tab in a panel (`docks.panels[*].tabs`) — the form lives in a dock panel (recommended);
- a record in `overlay.widgets` — the form in an overlay section;
- no records — the `show_tags_dialog` action opens the modal dialog as
  before (a placed panel suppresses the modal call).

The form automatically reflects the current slide's metadata on slide change.

```json
{
  "widgets": [
    { "type": "slide_metadata_form", "area": "top-left" }
  ]
}
```

### `shortcuts`

Array of hotkeys. Each element is an object:

- `trigger` - a key or combination in `QKeySequence` format (e.g. `"Ctrl+F"`, `"Right"`), or a standard key like `"StandardKey.Cancel"`;
- `action` - the name of a built-in action, or
- `script` - a path to a Python script executed on the key press.

Available actions (`action`):

| Action | Description |
|---|---|
| `toggle_fullscreen` | toggle fullscreen mode |
| `enter_fullscreen` | maximize to fullscreen (variant from `docks.fullscreen_default`) |
| `enter_fullscreen_clean` | fullscreen "clean show": display + overlay, panels hidden |
| `enter_fullscreen_panels` | fullscreen "with panels": dock panels visible |
| `toggle_overlay` | show/hide the overlay above the display |
| `exit_fullscreen` | return to maximized mode |
| `cancel_action` | close the metadata form, otherwise exit fullscreen mode |
| `display_next_slide` | display next slide |
| `display_previous_slide` | display previous slide |
| `show_tags_dialog` | edit slide tags |
| `vote_slide` | rate the slide |
| `tap_tempo` | tap tempo |
| `reset_tap_tempo` | reset tap tempo |
| `toggle_pause` | pause/resume |
| `push_slide_metadata` | save current slide metadata |
| `reset_beat_progress` | reset beat progress |
| `next_beat` | next beat |
| `prev_beat` | previous beat |
| `reset_pattern_progress` | reset pattern progress |
| `next_pattern` | next pattern |
| `prev_pattern` | previous pattern |

Script context functions available: `log`, `display_next_slide`, `display_previous_slide`, `reset_beat_progress`, `reset_pattern_progress`, `next_beat`, `prev_beat`, `next_pattern`, `prev_pattern`, `get_status`.

Scripts run in a sandbox: only context functions and `var_`-prefixed variables are available; f-strings, attribute access and names outside the context are forbidden. An action (`action`) is resolved only among window methods from the whitelist — a name outside the list is logged as a warning and the shortcut is skipped.

See also [Hotkeys](../../../../hotkeys/index-en.md).

## Configuration example:

```json
{
  "type": "ui_main",
  "name": "main-ui",
  "main_window": {
    "shortcuts": [
      { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
      { "trigger": "StandardKey.Cancel", "action": "cancel_action" },
      { "trigger": "Right", "action": "display_next_slide" },
      { "trigger": "Left", "action": "display_previous_slide" },
      { "trigger": "T", "action": "show_tags_dialog" },
      { "trigger": "V", "action": "vote_slide" },
      { "trigger": "B", "action": "tap_tempo" },
      { "trigger": "R", "action": "reset_tap_tempo" },
      { "trigger": "Space", "action": "toggle_pause" },
      { "trigger": ".", "script": "<path-to-script>/next_slide.script.py" },
      { "trigger": ",", "script": "<path-to-script>/prev_slide.script.py" }
    ],
    "overlay": {
      "layout": {
        "type": "grid",
        "rows": [
          { "row": 0, "stretch_factor": 1 },
          { "row": 1, "stretch_factor": 3 },
          { "row": 2, "stretch_factor": 1 }
        ],
        "columns": [
          { "column": 0, "stretch_factor": 1 },
          { "column": 1, "stretch_factor": 3 },
          { "column": 2, "stretch_factor": 1 }
        ],
        "areas": [
          { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } },
          { "name": "top-right", "row": 0, "column": 2, "layout": { "type": "vbox", "nested": { "alignment": ["top", "right"] } } },
          { "name": "bottom-right", "row": 2, "column": 2, "layout": { "type": "vbox", "nested": { "alignment": ["bottom", "right"] } } },
          { "name": "bottom-left", "row": 2, "column": 0, "layout": { "type": "vbox" } },
          { "name": "middle-middle", "row": 1, "column": 1 },
          { "name": "middle-top", "row": 0, "column": 1 },
          { "name": "middle-right", "row": 1, "column": 2 },
          { "name": "middle-bottom", "row": 2, "column": 1 },
          { "name": "middle-left", "row": 1, "column": 0 }
        ]
      },
      "widgets": [
        { "type": "beat_info", "area": "top-left" },
        { "type": "spacer", "area": "top-left" },
        {
          "type": "bpm_info",
          "area": "top-right",
          "styles": { "background": "white" },
          "sizing": { "horizontal": "maximum", "vertical": "maximum" }
        },
        { "type": "spacer", "area": "bottom-right" },
        {
          "type": "slides_stream_info",
          "area": "bottom-right",
          "styles": { "background": "white" },
          "sizing": { "horizontal": "maximum", "vertical": "maximum" }
        }
      ]
    }
  }
}
```
