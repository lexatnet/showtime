[Select Language](index.md)
[User guide](../../../../index-en.md) >
[Configuration](../../../index-en.md) >
[Components](../../index-en.md) >
[metadata](../index-en.md) >
[`metadata_json` component](index-en.md)

# `metadata_json` component

Represents a simple provider of metadata stored in the file system.


```json
{
  "type": "metadata_json",
  "name": "<component-name>",
  "path": "<path-to-metadata-file>"
}
```

## `type`

Component type. A common field in every component's configuration specifying the component type. For this component type: `metadata_json`

## `name`

Unique name of the configured component. Used in the connections configuration section.

## `path`

Path to the `JSON` file containing slide metadata.

## Metadata file format

The metadata file is a `JSON` array of slide objects. Each object describes one slide and is identified by its identifier (`id` - the path to the slide file).

```json
[
  {
    "id": "<path-to-slide-file>",
    "tags": ["<tag-1>", "<tag-2>"],
    "rate": <rate>
  }
]
```

Object fields:
- `id` - path to the slide file the metadata belongs to;
- `tags` - list of slide tags (optional field);
- `rate` - numeric slide rate (optional field).

The metadata file is used by the `slides_stream` component (read when building the slide queue) and `ui_main` (for displaying and editing tags and rates).

Slide metadata lifecycle:

```mermaid
flowchart LR
    FILE["showtime-metadata.json<br/>(--metadata)"] -->|load| MD["metadata_json"]
    MD -->|metadata_control: get| SLS["slides_stream<br/>queue: rate weighting"]
    MD -->|metadata_control: get/set| UI["ui_main<br/>tags and rate (V, T)"]
    UI -->|"push_slide_metadata:<br/>set → write to file"| MD
    MD -.->|save| FILE
```

Connection diagram (via the `metadata_control` protocol the provider is the control object, consumers are the requesters):

```mermaid
flowchart LR
    MD["metadata_json<br/>metadata provider (target)"]

    SLS["slides_stream (source)"] ---|metadata_control: request/response| MD
    UI["ui_main (source)"] ---|metadata_control: request/response| MD
```

By default the path to the metadata file is given by the `--metadata` command line argument (see [command line arguments](../../../../cmd-args/index-en.md)).

## Configuration example:

```json
{
  "type": "metadata_json",
  "name": "my-metadata",
  "path": "/home/someuser/showtime-metadata.json"
}
```
