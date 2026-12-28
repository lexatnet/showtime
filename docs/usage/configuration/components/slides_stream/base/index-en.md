[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[slides_stream](../index-en.md) >
[`slides_stream` component](index-en.md)


# `slides_stream` component

Represents a component providing a slide stream driven by beats.

The component contains no slide or beat settings of its own; it receives them from connected components. Therefore it must be wired in the `connections` section to:

- [`beats_stream`](../../beats_stream/index-en.md) - the source of beats that switch the slides;
- [`slides_source`](../../slides_source/index-en.md) - the source of the slide list;
- [`metadata`](../../metadata/index-en.md) - the source of slide metadata (for hooks and queue building).

The slide stream is passed to [`ui_main`](../../ui/main/index-en.md) via the `slides_stream` protocol, and control (next/previous slide) is received via the `slides_stream_control` protocol.

Together with each slide the stream passes a **prediction** of the next show (`signal_prediction`): a list of candidate slides ordered by likelihood. The UI pre-decodes them in advance (image decoding runs in a background thread; the pixmap cache is an LRU with a memory limit), so a slide change is usually shown instantly. The exact next slide may depend on the parameters of the future beat — see the [`on_prediction`](#on_prediction) hook.

### Show deadline (`t_due`)

Both slide stream events are timing events: they carry the `t_due` deadline (a `MessageEnvelope` field).

- For a slide the deadline is the moment it must be on screen: the beat grid point (`Beat.t_ns`).
- For a prediction it is the deadline of the next show: the next grid point (`Beat.next_ns`). It is duplicated in the `SlidesStreamPredictionData.t_due_ns` payload because the receiver never sees the envelope.

What the UI does with the prediction deadline: candidates are prepared in advance and in a background thread, not at the beat.

- The candidate image is decoded no later than `t_due − 20 ms` (the estimate of showing: putting on the scene and painting).
- The blurred background of the `fit_blur_*` modes is computed immediately on receiving the prediction: the computation costs 20–30 ms and does not fit into the 20 ms window before the deadline. The background is cached by the triple "slide, display area size, blur radius", the total size is limited to 128 MB with the oldest entries evicted.

The actual preparation time of the image is compared with the deadline and goes into the "prepared in time / late" counters. A background cache miss is not an error: the background is computed synchronously at show time, the slide is shown, and the miss is visible in a separate counter. This happens on the first slide, without a prediction, and when the window size changes at the moment of a transition.

Latency acceptance (`fit_blur_bg`, radius 30): median "frame − deadline" ≤ 20 ms, p95 ≤ 35 ms, the synchronous part of the show ≤ 3 ms, no GUI thread pauses above 100 ms. Measured under xvfb on a live window (the viewport's `QEvent.Paint`): 5120x1354 — the show starts 2 ms after the deadline, the synchronous part is 0.7 ms, the frame is on screen after 10 ms (p95 11); 1600x922 — 6 ms (p95 8); the `fit` mode at 5120x1354 — 9 ms (p95 12). The numbers come from a software rasterizer: they describe preparation and the moment of Paint, not the cost of GPU composition.

Late policy: the slide is shown immediately even if the deadline has passed (not showing a new slide is worse than showing it later), and the delay is counted at the channel boundary — the `late`, `late_p95_ms`, `late_max_ms` columns of the metrics dump (`dump_channel_metrics`).

The deadline exists only where the source knows the future: for generated beats in the timeline `phase` mode (`audio_sync: "phase"`, see [`beats_stream_timeline`](../../beats_stream/timeline/index-en.md)). For recognized beats and in `off`/`tempo` modes there is no deadline (`None`) and the behaviour is unchanged: the slide changes on beat arrival and candidates are decoded immediately.

Connection diagram:

```mermaid
flowchart LR
    SSS["slides_source_folder"] -->|slides_source| SL[slides_stream]
    BT["beats_stream_timeline"] -->|beats_stream| SL
    MD["metadata_json"] ---|metadata_control: request/response| SL

    SL -->|slides_stream: current slide| UI[ui_main]
    SL -.->|slides_stream: prediction candidates| UI
    UI -->|slides_stream_control| SL
```


```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_after_metadata_loaded": "<path-to-script>.py",
    "on_recept_beat": "<path-to-script>.py",
    "on_prediction": "<path-to-script>.py"
  }
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `slides_stream`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `react_to`

List of source component names whose beats advance slides. Three states:

- the field is absent or `null` — beats of ALL linked `beats_stream` sources
  are accepted (behavior before the field existed);
- `[]` — no source is accepted: slides move only manually
  (`display_next_slide`, `display_previous_slide`, `emit_current_slide`);
- `["main-beats-stream"]` — only the listed components.

The filter runs before the `on_recept_beat` hook: a rejected beat never reaches
the script and does not become the "last beat" — a manual transition takes its
show deadline from the last accepted beat.

```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "react_to": ["main-beats-stream"],
  "hooks": { "on_recept_beat": "<path-to-script>.py" }
}
```

If more than one source is linked and `react_to` is not set, a warning goes to
the log: slides react to every source, including detected audio beats. Names,
not beat kind: two timelines share the same `origin`, only the component name
tells them apart.

## `queue`

A declarative show policy: the queue is built from data, not code. The field is
optional; without it the component acts as before — a flat playlist.

```json
"queue": {
  "seed": 1,
  "library": { "order": "path", "shuffle": false },
  "topics": {
    "base":  { "tags_none": ["promo"] },
    "promo": { "tags_any": ["promo"], "rate_min": 3, "repeat": "rate", "shuffle": true }
  },
  "weights": { "base": 1.0, "promo": 0.25 },
  "pattern": ["base", "base", "base", "promo"],
  "rules": [
    { "scope": "beat",
      "when": { "origin": ["timeline"], "accent_min": 0.5 },
      "then": { "topic": "promo", "weight_multiply": 2.0 } },
    { "scope": "window", "window": 12,
      "when": { "topic_absent": "promo" },
      "then": { "topic": "promo", "weight_multiply": 2.0 },
      "reset": "on_hit" }
  ]
}
```

A complete configuration to start from lives in
`showtime-config.queue.example.json` in the repository root.

### Library and topics

- **Library** — every slide of the source, unique by path.
  `library.order`: `path` (sorted by path, the default, deterministic) or
  `source` (source order); `library.shuffle` permutes it with the global
  `seed`.
- **Topic** — a materialized ordered list of library slides built by criteria.
  An empty object `{}` means the whole library. Filters combine with AND:
  `tags_any` (at least one tag), `tags_all` (all of them), `tags_none` (none),
  `rate_min`, `rate_max`, `rated` (`true` — only slides with rate > 0). A slide
  without metadata counts as "tags `[]`, rate 0".
- `repeat` — how many times a slide enters the topic list: an integer ≥ 1 or
  `"rate"` (as many times as its rate; 0/missing — once). Duplicates in a topic
  are normal: a topic is a play order, not a set. Topic `shuffle`/`seed` define
  its own order.

### Show selection

- `pattern` — a strict rotation: show position = `show count % len(pattern)`.
  An unusable topic (empty list or weight 0) is skipped and the first usable one
  further along the rotation is taken. Without `pattern` every non-empty topic
  is eligible and the topic is chosen by weights (deterministically from `seed`
  and the show number).
- Inside a topic slides go sequentially through its list; exhaustion starts a
  new round.
- `weights` — a number ≥ 0 per topic, a missing one is 1.0. Weight 0 excludes a
  topic even if `pattern` names it. If no eligible topic remains, the next
  library slide is shown and a warning is logged.

### Rules

One list of rules, `scope` is required, there are no `else` branches. A rule is
a `when` condition plus exactly one weight action in `then`
(`weight_multiply` / `weight_add` / `weight_set`). Actions apply in list order
and the weight is clamped to 0..1000 after every step.

- `scope: "beat"` — affects the current show only, no lifetime; conditions:
  `origin` (e.g. `["timeline"]`), `source` (component names),
  `accent_min`/`accent_max`, `part_min`/`part_max`. Accent/part conditions
  require `origin`: the timeline pattern accent and detected audio energy are
  different quantities.
- `scope: "window"` — looks at the last `window` shows and latches when the
  condition goes from false to true. Conditions: `topic_absent` /
  `topic_present`. Lifetime is set by `reset`: `on_hit` (the default, released
  when a shown slide matches the rule's topic filters), `after_n` (plus the
  `after_n` field — how many selections the correction lives, the trigger
  selection included), `decay` (plus `decay_factor` 0.5 and `decay_floor`
  1.01 — the correction weakens on every show), `never` (until restart, with a
  warning). Re-arming happens only after the condition goes false → true again.

### Compatibility and metadata

- `queue` is incompatible with the `on_recept_beat` and `on_prediction` hooks
  and with a controller: two selection sources are two truths.
  `on_after_metadata_loaded` is allowed and runs after the library and topics
  are built.
- Metadata is not required: topics are built from an empty cache and rebuilt on
  the metadata response. Rebuilding a topic keeps the current slide by path when
  it is still in the new list, otherwise the cursor starts at the beginning.
- Manual NEXT shows the top prediction candidate and commits the selection; PREV
  rewinds the show history without committing. The prediction of the next show
  is computed by the same policy (up to 3 candidates).
- The prediction is exact when the source knows the future beat: a timeline beat
  carries `preview` (pattern, part, accent of the next beat), the policy computes
  the selection from it and returns exactly the slide that will be shown.
  Recognized (audio) beats have no `preview` — a set of up to 3 candidates
  remains.
- The `slides_stream_info` panel shows the **position in the library** (and the
  library size), not "queue progress": with topic-based shows the position may
  jump. The actual progress is the "Shown: N" line (committed selections).

### Metadata refresh and the index

- Metadata is requested at startup and on an explicit refresh; there is no
  background file watching. A refresh is triggered by saving a rating/tags in
  the UI (the `REFRESH_METADATA` control action), by the controller
  (`api.refresh_metadata()`) and by a hook (`refresh_metadata()`).
- A refresh re-reads `metadata.json` when the file changed since the last load,
  replaces the cache with the provider response (a removed record does not stay
  behind with stale tags), rebuilds the index and the `queue` topics and runs
  `on_after_metadata_loaded` again. Without a refresh the show keeps using the
  previous snapshot.
- The "tag → slides", "rate → slides" and `all_tags` index is built from the
  library when it changes and on the metadata response, so a tag lookup does not
  scan the library on every show. Helpers: `slides_by_tag(tag)`,
  `slides_by_rate(rate)` (0 — slides without a rating), `all_tags()`,
  `refresh_metadata()`.
- Bundle metadata is read-only: the UI does not save edits, but a manual file
  edit is picked up by a refresh — the file is re-read by its modification time.

## `controller`

The `controller` field is a path to a Python module that picks the slide
itself: instead of the flat "next in the playlist" behavior, trusted code
drives the show. The module must declare a `Controller` class; the instance is
created once with the `api` facade.

```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {},
  "controller": "controller.py"
}
```

Facade: `library()`, `current()`, `current_index()`, `next()`, `previous()`,
`set_current(path)`, `show(trigger=None)`, `predict(slides)`, `fact(name)`
(`shown_total`, `history_length`, `library_index`, `library_count`),
`recent_shows(limit)`, `metadata()`, `all_tags()`, `slides_by_tag(tag)`,
`slides_by_rate(rate)`, `refresh_metadata()`, `log(data)`. The facade keeps no
state store: the controller owns its fields. `show()` from a beat handler
records the `beat` trigger, from anywhere else — `init`.

Events are `on_<event>(self, api, ...)` methods; a missing method does nothing:

- `start` — when the controller is created;
- `beat` — on an accepted beat, before selection; the controller shows the
  slide itself via `api.next()` / `api.show()`;
- `slide_shown` — after the slide emission, with the show record;
- `manual` — manual NEXT/PREV (the component has already emitted);
- `prediction` — candidates for the next show;
- `metadata_loaded` — after the metadata response;
- `stop` — on application shutdown.

Beat order: `start` → `beat` → `slide_shown` → `manual` → `prediction`. A
handler exception is logged with a traceback, playback continues, the failure
counter grows.

- `controller` is incompatible with `queue` and with the `on_recept_beat`/
  `on_prediction` hooks: two selection sources are two truths.
  `on_after_metadata_loaded` is allowed.
- Code runs only after consent (see "Bundle for exchange"): without it the
  module is not imported and the previous "next slide on beat" path works.
  `--no-scripts` disables the controller too, `--allow-code` grants consent
  without a prompt.
- Without `on_beat`, beats do not move slides: the controller is the only
  selection source.
- The controller starts no threads or timers — that is outside this runtime.

Example — the `examples/bundle-controller` bundle: shows the next slide on
every beat and passes a prediction candidate.

## Default behavior

Without the `on_recept_beat` hook, every received beat advances to the next slide and passes it to `ui_main`.

Slide show lifecycle (without the `on_recept_beat` hook):

```mermaid
sequenceDiagram
    participant BT as beats_stream
    participant SL as slides_stream
    participant H as hooks
    participant UI as ui_main

    BT->>SL: Beat
    SL->>H: on_recept_beat (if set)
    SL->>SL: set_next_slide() — playlist neighbor
    SL->>UI: signal_slide (current slide)
    SL->>H: on_prediction (next candidates)
    SL->>UI: signal_prediction (candidates)
    Note over UI: the cache pre-decodes candidates in the background —<br/>the next show is usually instant
```

With the `on_recept_beat` hook the transitions and showing are driven by
the script: the script calls `set_next_slide()`/`emit_current_slide()`
itself (see the example below) — up to skipping beats or showing an
off-queue slide.

## `hooks`

A section with script settings that allow interfering with the component's operation at various stages of its lifecycle.

Hooks are paths to Python scripts (`.py`). The scripts run with a restricted context: only names from the execution context and empty `__builtins__` are available.

For own (local/intermediate) variables inside a script use the `var_` prefix. This restricts access to arbitrary language constructs — the script can only use the functions passed into the context (see the list below), while own variables are declared with `var_`, which provides the necessary flexibility: any name with the `var_` prefix is allowed and requires no passing into the context.

Available script context functions:

- `load_from_context(name)` - get a value from the hook context (e.g. `beat.pattern_accent`);
- `get_slides()` - get the current slide list;
- `set_slides(slides)` - set the slide list;
- `get_slide_metadata(slide)` - get slide metadata;
- `get_slide_rate(slide)` - get the slide rate;
- `get_slide_tags(slide)` - get the slide tags;
- `fact(name)` - value of a read-only component fact: `shown_total` (all slide emissions, including a re-show after PREV), `history_length` (committed selections, without PREV), `library_index` (current slide index in the library) and `library_count` (library size);
- `recent_shows(limit)` - the last `limit` shows (ring of 64 records) in chronological order: dictionaries with `path`, `index`, `t_ns`, `trigger` (`beat`/`manual`/`init`), `pattern_name`, `pattern_accent`; copies are returned;
- `current_index()` - current slide index in the library;
- `slides_by_tag(tag)` - library slides with the `tag` (library order, a copy);
- `slides_by_rate(rate)` - library slides rated exactly `rate` (`0` — unrated);
- `all_tags()` - all library tags in alphabetical order;
- `refresh_metadata()` - re-request library metadata (after editing tags/rating); `False` — the metadata channel is not connected;
- `set_current_slide(index)` - make the slide with the given index current;
- `shuffling(sequence)` - shuffle a sequence;
- `set_next_slide()` - advance to the next slide;
- `emit_current_slide()` - pass the current slide to `ui_main`;
- `predict(slides)` - pass prediction candidates (see [`on_prediction`](#on_prediction));
- `log(data)` - write a message to the log.

### `on_after_metadata_loaded`

Called after metadata is loaded. Can be used to modify the slide queue.

Below is a complete example with a walkthrough; this is the actual content of the `on_after_metadata_loaded.script.py` file next to the config:

```python
var_slides = []                                # empty list for the new queue
for var_slide in get_slides():                 # iterate over the original slides
    var_rate = get_slide_rate(var_slide)       # slide rate from metadata
    var_ext = [var_slide]
    if var_rate:                               # if rate is set and > 0
        var_ext = var_ext * var_rate           # duplicate the slide rate times

    var_slides = var_slides + var_ext

var_slides = shuffling(var_slides)             # shuffle the resulting queue
set_slides(var_slides)                         # set it as the current one
```

What the example does: a slide with rate `rate` is repeated `rate` times in the queue (a slide with a high rating appears more often), then the queue is shuffled. This is how a rating-weighted queue is built through a script.

### `on_recept_beat`

Called when a `Beat` is received. Can be used to change the behavior upon receiving a `Beat`.

The context additionally provides the beat values: `beat.pattern_id`, `beat.pattern_name`, `beat.pattern_part` (the fraction of the beat's position in the pattern, in the `(0, 1]` range), `beat.pattern_accent` (normalized beat accent strength, in the `(0, 1]` range), `beat.origin` (beat kind: `timeline` — a grid beat, `audio` — a detected hit) and `beat.source` (the source component name, e.g. `main-beats-stream`).

`beat.source` is the only attribute that tells sources apart: `origin` and `pattern_id` coincide for two timelines. Decide "this is a strong pattern beat" by `beat.origin`/`beat.source`, not by the accent: for a detected beat the accent is onset energy and saturates at `1` on the loudest hit, so a `beat.pattern_accent < 1` check lets foreign beats through.


For example, to emit slides not on every beat but only on the strong beat:


```python
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa < 1:
    log("Beat skipped: beat.pattern_accent < 1")
    pass
else:
    set_next_slide()
    emit_current_slide()
```

Note: hook scripts run in a sandbox — f-strings, attribute access (`x.y`)
and names outside the context are forbidden (see
`app/lib/expressions/ast_guard.py`). Local variables are declared with
the `var_` prefix.

### `on_prediction`

Called after each slide is passed to `ui_main`: the slide stream asks for
**candidates for the next show**. The script receives the same beat values
as `on_recept_beat` (`beat.pattern_id`, `beat.pattern_name`,
`beat.pattern_part`, `beat.pattern_accent`) and passes the candidates via
the `predict(slides)` function — the order in the list corresponds to the
likelihood of showing (the first one is the most likely).

Why this matters: the UI decodes candidate images in advance in a
background thread (an LRU pixmap cache with a memory limit) and prepares
the blurred background of the `fit_blur_*` modes there as well. If the
prediction comes true, the next slide is shown instantly, with no file
read/decode delay. If not, the slide is decoded asynchronously as usual.

Time lookahead: the context also provides `beat.next_ns` — the time of the
**next** grid point (monotonic nanoseconds). A prediction is about the show one
beat ahead, and a transition cannot be prepared and painted in the 0 ms before
a beat, so the script decides the slide and the effect for N+1 rather than for
the current beat. The value is present only when the source knows the future —
the timeline `phase` mode; in `off`/`tempo` and for recognized beats it is
absent, so test `load_from_context('beat.next_ns')` for truthiness.

The whole future beat: when the source knows the next beat (timeline), the
context also provides `beat.next_pattern_id`, `beat.next_pattern_name`,
`beat.next_pattern_part`, `beat.next_pattern_accent`, `beat.next_origin` and
`beat.next_source`. With these the prediction is exact: for `queue` the policy
computes the selection from the future beat and returns a single slide instead
of a set. Recognized (audio) beats have none of these — a candidate set
remains.

When to predict several variants: if the next slide depends on the
parameters of the future beat (e.g. "on the strong beat show slide A, on a
weak one continue series B"), pass all the variants — the cache warms up
for each of them.

```python
var_slides = get_slides()
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa > 0.5:
    predict([var_slides[1], var_slides[2]])   # slides 1 and 2 are likelier
else:
    predict([var_slides[0]])                  # slide 0 is likelier
```

If the hook is not set (or passed nothing via `predict`), the default
prediction is used — the **next slide of the playlist** (cyclically, after
the one just shown). A one-slide playlist is not predicted.

Note: duplicate candidates are collapsed by slide path; the order of the
first addition is preserved.