[Select Language](index.md)
[User guide](../../index-en.md) >
[Use cases](../index-en.md) >
[Building a configuration in the editor](index-en.md)


# Building a configuration in the editor

Goal: assemble the component scheme with the mouse and save it into a working
config without hand-editing JSON.

## Running

```bash
./run.sh -e
```

![The example configuration scheme in the editor](../../../images/screenshot-editor-scheme.png)

The `-e` key opens the [scheme editor](../../config-editor/index-en.md) and loads
the working config "softly": validation errors do not crash the editor — the
scheme opens empty with a warning, and `Save` writes straight back to the
loaded config file.

## Creating components

1. Context menu on empty scene space → create a component of the needed type.
2. The component form shows declarative fields for its type; keys not covered
   by the form are available as JSON in a separate field (invalid JSON blocks
   accepting the dialog).
3. Remember the unique `name` — connections reference it.

## Linking

- Drag an edge with the mouse: press on the source node and release on the
  target node (a rubber line shows the current link end).
- Or node menu → "Link to…" → click the target node.
- The edge protocols are chosen in the link dialog. For protocol guidance see
  the table in [Configuration](../../configuration/index-en.md) and its
  typical-connections scheme.
- Clicking an edge opens the edge menu (change protocols, remove the pair).

## Verification and saving

1. Compare your connections with the example: `showtime-config.example.json`
   in the repository root is the reference "timeline + slides + UI" scheme
   (see also the typical-connections scheme in
   [Configuration](../../configuration/index-en.md)).
2. `Save` — the config is validated against the schema on save; validation
   errors are shown and prevent writing an invalid file.
3. Restart the application with the saved config and check that it starts.

## Good to know

- Node positions and the editor theme are stored in the config's `editor`
  section — do not delete it or you will lose the scheme layout.
- Removing an edge from a connection shared by several source/target pairs
  removes only the chosen pair — sibling connections stay intact.
