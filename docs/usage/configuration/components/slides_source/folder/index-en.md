[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[slides_source](../index-en.md) >
[`slides_source_folder` component](index-en.md)

# `slides_source_folder` component

Represents a simple provider of slides stored in the file system.


```json
{
  "type": "slides_source_folder",
  "name": "<component-name>",
  "path": "<path-to-slides-folder>",
  "slides_extensions": ["<slides-extension>"],
  "hooks": {
    "on_load": "<expression-script>"
  }
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `slides_source_folder`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `path`

Path to the directory containing slide files.


## `slides_extensions`

A setting specifying which file extensions should be used. All other files are ignored by the component.

Default list of slide extensions:
```json
["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]
```


## `hooks`

A section with script settings that allow interfering with the component's operation at various stages of its lifecycle.

### `on_load`

Reserved (not implemented yet).

## Async loading

The directory traversal runs in a background thread (`QThreadPool`), so
large folders do not block the UI. The `slides_source` channel behavior:

1. On a `get_slides` request the component immediately replies with the
   `LOADING` state;
2. after the traversal completes it sends the `READY` state and the slide
   list as a separate signal;
3. a repeated request during loading drops the result of the stale run
   (delivery stays ordered);
4. the slide stream requests the list ONCE per session: `READY` arrives both
   as the answer to `get_state` and after every traversal, so requesting on
   every `READY` would form a `READY -> get_slides -> READY` loop. Refetching
   happens only on an explicit call (e.g. when the source config changes).

## Connection diagram

Via the `slides_source` protocol the slide stream (receiver) requests the slide list from the source, and the source replies with the list (`slides_source_folder`).

```mermaid
sequenceDiagram
    participant SL as slides_stream
    participant F as slides_source_folder
    participant W as QThreadPool

    SL->>F: signal_get_state
    F-->>SL: state = READY
    SL->>F: signal_get_slides
    F-->>SL: state = LOADING (immediately)
    F->>W: AsyncTask: folder traversal
    W-->>F: file list (queued signal)
    F-->>SL: state = READY + signal_slides (list)
    Note over SL,F: a repeated get_slides during loading<br/>drops the stale result
    Note over SL,F: the list is requested once per session:<br/>the READY after a traversal causes no new request
```
