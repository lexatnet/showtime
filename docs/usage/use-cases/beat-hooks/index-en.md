[Select Language](index.md)
[User guide](../../index-en.md) >
[Use cases](../index-en.md) >
[Reacting to beats: hook scripts](index-en.md)


# Reacting to beats: hook scripts

Goal: change show behavior on received beats — for example, switch slides
only on strong accents.

By default (no hook) `slides_stream` moves to the next slide on every
accepted beat. The `on_recept_beat` hook overrides this: the script itself
decides whether and when to switch.

## The `on_recept_beat` hook

In the `slides_stream` component configuration:

```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_recept_beat": "</home/user/bin/showtime/on_recept_beat.script.py>"
  }
}
```

Script contents — only on strong timeline beats:

```python
log("on_recept_beat SCRIPT BEGIN")

var_origin = load_from_context("beat.origin")
var_source = load_from_context("beat.source")
var_accent = load_from_context("beat.pattern_accent")

# The decision is made on the beat kind and source, not on the accent: a
# detected beat has no pattern, and its pattern_accent is onset energy
# (clamped to 1, so it passes the accent == 1 check). A strong beat is still
# accent == 1.
if var_origin != "timeline":
    log("Beat skipped: origin=" + var_origin + ", source=" + var_source)
elif var_accent < 1:
    log("Beat skipped: weak part, source=" + var_source)
else:
    log("Strong beat: source=" + var_source)
    set_next_slide()
    emit_current_slide()

log("on_recept_beat SCRIPT END")
```

(a working example shipped with the app — `on_recept_beat.script.py` in the
repository).

The `var_origin != "timeline"` check is not redundant even with `react_to`:
the component filter drops whole sources, while the hook decides about each
beat — and a detected beat with onset energy 1.0 would otherwise pass as a
"strong beat". With several timelines `origin` is the same for all of them, and
only `beat.source` tells them apart.

The script context exposes the received beat values: `beat.pattern_id`,
`beat.pattern_name`, `beat.pattern_part` (the beat's position within the
pattern), `beat.pattern_accent` (normalized accent strength, `(0, 1]`),
`beat.origin` (beat kind: `timeline` — a grid beat, `audio` — a detected
hit) and `beat.source` (the source component name). The
full function list (`get_slides`, `set_slides`, `display_next_slide`, ...),
other hooks (`on_after_metadata_loaded`, `on_prediction`) and the slide
lifecycle are documented on the
[`slides_stream`](../../configuration/components/slides_stream/base/index-en.md)
component page.

Which sources reach the hook at all is set by the `slides_stream` component's
`react_to` field: by default every linked source, a list of names narrows it,
`[]` means none (the hook is then not called at all).

## Sandbox

Hook scripts run in a sandbox with a restricted context:

- f-strings, attribute access (`x.y`) and names outside the context are
  forbidden;
- local variables are declared with the `var_` prefix;
- a script is straight-line code: `def` is forbidden, loops and `if` are
  allowed.

Hooks are edited right in the scheme editor: the component form opens a
script editor with highlighting and live validation
([Configuration editor](../../config-editor/index-en.md)).

## The `on_prediction` hook — predicting the next slide

`on_prediction` runs after each slide is shown and lets you hint the
candidates for the next show — the UI pre-decodes them in a background
thread, so the switch is instant:

```python
var_slides = get_slides()
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa > 0.5:
    predict([var_slides[1], var_slides[2]])
else:
    predict([var_slides[0]])
```

Without the hook, the next playlist slide is predicted.

## What you should see

1. On weak beats the log shows `Beat skipped`, the slide does not change.
2. On a strong accent the slide switches and is sent to the window.
3. A script error (e.g. a forbidden construct) is visible in the log and in
   the editor's live validation — the show does not crash.
