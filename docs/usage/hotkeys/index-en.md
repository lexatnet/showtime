[Select Language](index.md)
[Руководство пользователя](../index-en.md) >
[Клавиши быстрого доступа (хоткеи)](index-en.md)


# Hotkeys and keyboard shortcuts

Hotkeys are configured in the configuration file in the [`main_window.shortcuts`](../configuration/components/ui/main/index-en.md) section of the `ui_main` component.

Each shortcut is an object with fields:
- `trigger` - a key or combination (in `QKeySequence` format, e.g. `"Ctrl+F"`, `"Right"`, `"Esc"`), or a standard key like `"StandardKey.Cancel"` (that is Esc);
- `action` - the name of a built-in action, or
- `script` - a path to a `.py` script to run.

## How key handling works

Keys are handled by the shortcut engine (`ShortcutEngine`) installed as a
global event filter on the application — key presses are caught no matter
which widget has focus. Key matching is layout-independent: a Cyrillic key
is normalized to its "canonical" Latin counterpart (JCUKEN layout), so the
`B` trigger also fires on a Russian layout (the physical `И` key).

```mermaid
flowchart TD
    KEY["Key press<br/>in any widget"] --> APP["QApplication<br/>global eventFilter"]
    APP --> SO{ShortcutOverride<br/>from scroll areas?}
    SO -->|"key is ours"| ACC["event.accept()<br/>built-in shortcut suppressed"]
    SO -->|not ours| SKIP["delivered as usual"]
    ACC --> NORM
    APP --> NORM["Key normalization<br/>(JCUKEN → Latin)"]
    NORM --> TREE{"Search the<br/>shortcut tree"}
    TREE -->|"leaf: action"| ACT["action from the white-list<br/>or script"]
    TREE -->|"prefix"| SEQ["Sequence accumulation<br/>(e.g. 'G G', 1s timeout)"]
    TREE -->|"not found"| PASS["event passes on"]
```

Key sequences work IDE-style: `"G G"`, `"Ctrl+K B"` — presses accumulate
with a 1s timeout; a single shortcut that is also a sequence prefix
executes on timeout.

Shortcuts apply only to the main show window (and its floating dock
panels). In dialogs and in the configuration editor window keys go to the
form: a component name, a path or JSON can be typed as usual. Inside text
fields of the main window (tags, dock-panel forms) keys without
`Ctrl`/`Alt`/`Meta` are typed too rather than triggering a shortcut;
combinations with modifiers still work while a field has focus.

The cancel action (`cancel_action`; `Esc` / `StandardKey.Cancel` by default)
inside the slide metadata form closes the form itself instead of the
fullscreen mode: a form placed in a dock panel is removed from it (same as
unchecking it in the "Panels" menu), a form in the overlay is hidden.
Fullscreen stays; the next cancel (with no form left) leaves it. In a form
input field the cancel fires only for keys that do not type a character
(Esc, F-keys): a letter bound to cancel is still typed.

## Actions

List of available `action` values:

| Action | Description |
|---|---|
| `toggle_fullscreen` | toggle fullscreen mode |
| `enter_fullscreen` | maximize to fullscreen (variant from `docks.fullscreen_default`) |
| `enter_fullscreen_clean` | fullscreen "clean show": display + overlay, panels hidden |
| `enter_fullscreen_panels` | fullscreen "with panels": dock panels visible |
| `toggle_overlay` | show/hide the overlay above the display |
| `open_config_editor` | open the configuration window (non-modal) |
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
| `dump_channel_metrics` | dump channel metrics to CSV (diagnostics; path is logged) |
| `show_calibration_dialog` | calibrate capture latency: measure, apply, reset |
| `reset_beat_progress` | reset beat progress |
| `next_beat` | next beat |
| `prev_beat` | previous beat |
| `reset_pattern_progress` | reset pattern progress |
| `next_pattern` | next pattern |
| `prev_pattern` | previous pattern |

The right-click context menu mirrors the main actions: "Panels" (toggle
panels), "Show mode" (fullscreen variants, overlay, overlay editing),
"Open configuration…" and "Calibrate capture latency…".

## Action flow

An `action` or `script` is triggered by a key press in `ui_main` and is sent into the connection via the control protocol:

```mermaid
flowchart LR
    KEY["Key press<br/>(trigger)"] --> UI["ui_main<br/>action handler"]
    UI -->|action / script| CTRL["control link channel"]

    CTRL -->|beats_stream_control / beats_stream_timeline_control| BT["beats_stream_timeline"]
    CTRL -->|slides_stream_control| SLS["slides_stream"]
    CTRL -->|metadata_control| MD["metadata_json"]
```

Example: `Right` → `display_next_slide` → `slides_stream_control` → slide stream; `B` → `tap_tempo` → `beats_stream_control` → set BPM in the beat stream.

## Scripts

Instead of an action you may specify a path to a Python script. The script runs when the key is pressed. The following functions are available in the script context:

- `log(data)`;
- `display_next_slide()`;
- `display_previous_slide()`;
- `reset_beat_progress()`;
- `reset_pattern_progress()`;
- `next_beat()`, `prev_beat()`;
- `next_pattern()`, `prev_pattern()`;
- `get_status()` - current status (`idle`, `in_progress`, `paused`).

Scripts run in a sandbox: only context functions and `var_`-prefixed variables are available; f-strings, attribute access (`x.y`) and names outside the context are forbidden — a script with a forbidden construct is rejected at config load.

## Keyboard layout and `layout_map`

Hotkeys fire regardless of the active layout: the built-in `layout_map` table
(JCUKEN) links physical keys — a `T` trigger also fires on the `Е` key of the
Russian layout.

Combinations with several modifiers (`"Ctrl+Shift+F"`) and IDE-style key
sequences separated by a space (`"G G"`, `"Ctrl+K B"`) are supported.

For a non-standard layout the table can be extended with a `layout_map`
section in `main_window` (format: Latin letter -> symbol of the same physical
key):

```json
"main_window": {
  "layout_map": { "q": "й", "b": "и" },
  "shortcuts": [...]
}
```

## Tags and rating dialogs

The `show_tags_dialog` action (key `T` in the example config) opens a modal dialog for editing the current slide's tags; `vote_slide` (`V`) opens the rating dialog.

Tag suggestions in the dialog:

- base level — all tags from the metadata store (`--metadata`);
- tags added recently in this session are shown first (higher weight);
- tags with a `.` separator (e.g. `animal.mammal.canine`) expand into suggestions for every hierarchy level: `animal`, `animal.mammal`, `animal.mammal.canine`.

The dialog position and size are remembered between openings (within a single application run).

![Tags dialog](../../images/screenshot-hotkeys-tags-dialog.png)

The suggestion drop-down list while typing a prefix:

![Tag suggestions](../../images/screenshot-hotkeys-tags-popup.png)

The rating dialog (`vote_slide`):

![Rating dialog](../../images/screenshot-hotkeys-rate-dialog.png)

## Example configuration

Example script bindings (the current example config's `shortcuts` section contains only built-in actions — scripts can be added following this sample):

```json
"shortcuts": [
  { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
  { "trigger": "Esc", "action": "cancel_action" },
  { "trigger": "Right", "action": "display_next_slide" },
  { "trigger": "Left", "action": "display_previous_slide" },
  { "trigger": "T", "action": "show_tags_dialog" },
  { "trigger": "V", "action": "vote_slide" },
  { "trigger": "B", "action": "tap_tempo" },
  { "trigger": "R", "action": "reset_tap_tempo" },
  { "trigger": "Space", "action": "toggle_pause" },
  { "trigger": ".", "script": "<path>/next_slide.script.py" },
  { "trigger": ",", "script": "<path>/prev_slide.script.py" }
]
```

### Script examples

Instead of a **built-in action**, you can bind arbitrary behavior with a script — e.g. the `.` key runs `next_slide.script.py` and `,` runs `prev_slide.script.py` (the files live in the repository root next to the config):

`next_slide.script.py`:

```python
log("next_slide SCRIPT")

reset_pattern_progress()
if get_status() != "in_progress":
    display_next_slide()

log("next_slide SCRIPT END")
```

`prev_slide.script.py`:

```python
log("prev_slide SCRIPT")
reset_pattern_progress()
if get_status() != "in_progress":
    display_previous_slide()
log("prev_slide SCRIPT END")
```

Walkthrough:

- `reset_pattern_progress()` — resets the pattern progress so flipping a slide does not corrupt the beat rhythm;
- `get_status() != "in_progress"` — slides are advanced only while the slide stream is calm (presses are otherwise ignored so the beat-driven show is not interrupted);
- `display_next_slide()` / `display_previous_slide()` — `ui_main` context functions sending the command to the slide stream via the `slides_stream_control` protocol.

See the [`ui_main` component description](../configuration/components/ui/main/index-en.md) for more details on the `main_window` section structure.