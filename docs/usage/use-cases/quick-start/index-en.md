[Select Language](index.md)
[User guide](../../index-en.md) >
[Use cases](../index-en.md) >
[Quick start](index-en.md)


# Quick start

Goal: show pictures from a folder fullscreen with keyboard navigation.
The minimal set is three components:

- [`slides_source_folder`](../../configuration/components/slides_source/folder/index-en.md) — reads slides from a folder;
- [`slides_stream`](../../configuration/components/slides_stream/base/index-en.md) — controls the order and switching;
- [`ui_main`](../../configuration/components/ui/main/index-en.md) — the display window and hotkeys.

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
      "type": "slides_stream",
      "name": "main-slide-stream"
    },
    {
      "type": "ui_main",
      "name": "main-ui",
      "main_window": {
        "shortcuts": [
          { "trigger": "Right", "action": "display_next_slide" },
          { "trigger": "Left", "action": "display_previous_slide" },
          { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
          { "trigger": "Space", "action": "toggle_pause" }
        ]
      }
    }
  ],
  "connections": [
    { "protocols": ["slides_source"], "sources": ["main-slides-source"], "targets": ["main-slide-stream"] },
    { "protocols": ["slides_stream"], "sources": ["main-slide-stream"], "targets": ["main-ui"] },
    { "protocols": ["slides_stream_control"], "sources": ["main-ui"], "targets": ["main-slide-stream"] }
  ]
}
```

Values in angle brackets (`</home/user/photos/>`) — replace with your own
paths. The full list of hotkey actions is in the
[Hotkeys](../../hotkeys/index-en.md) section.

## Running

```bash
./run.sh -c my-config.json
```

(or whatever your installation uses; the `-c` argument is described in
[Command line arguments](../../cmd-args/index-en.md)).

## What you should see

![The main window: a slide and the overlay](../../../images/screenshot-main-window.png)

1. A window opens showing the first slide from the folder.
2. `Right` / `Left` switch slides, `Space` pauses the show,
   `Ctrl+F` toggles fullscreen.
3. No errors in the log. If the window is empty — check that `path`
   points to a folder with images and that the `slides_source`
   connection links the source to the slide stream.

## What to add next

- `metadata_json` — slide ratings and tags ([Configuration](../../configuration/index-en.md));
- `beats_stream_timeline` — automatic slide switching on beats
  ([Slideshow synced to music](../slides-with-music/index-en.md));
- overlay widgets (`slides_stream_info`, counters) in `ui_main`
  ([The `ui_main` component](../../configuration/components/ui/main/index-en.md)).
