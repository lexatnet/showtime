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

## Connection diagram

Via the `slides_source` protocol the slide stream (receiver) requests the slide list from the source, and the source replies with the list (`slides_source_folder`).

```mermaid
flowchart LR
    F["slides_source_folder<br/>folder on disk"] ---|slides_source: response, slide list| SL["slides_stream"]
    SL ---|slides_source: request| F
```
