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

Connection diagram:

```mermaid
flowchart LR
    SSS["slides_source_folder"] -->|slides_source| SL[slides_stream]
    BT["beats_stream_timeline"] -->|beats_stream| SL
    MD["metadata_json"] ---|metadata_control: request/response| SL

    SL -->|slides_stream| UI[ui_main]
    UI -->|slides_stream_control| SL
```


```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_after_metadata_loaded": "<path-to-script>.py",
    "on_recept_beat": "<path-to-script>.py"
  }
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `slides_stream`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## Default behavior

Without the `on_recept_beat` hook, every received beat advances to the next slide and passes it to `ui_main`.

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
- `shuffling(sequence)` - shuffle a sequence;
- `set_next_slide()` - advance to the next slide;
- `emit_current_slide()` - pass the current slide to `ui_main`;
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

The context additionally provides the beat values: `beat.pattern_id`, `beat.pattern_name`, `beat.pattern_part` (the fraction of the beat's position in the pattern, in the `(0, 1]` range), `beat.pattern_accent` (normalized beat accent strength, in the `(0, 1]` range).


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
