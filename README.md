# Showtime

[documentation](docs/index.md) | [читать на русском](README-ru.md)

main window screenshot:<br>
![main window screenshot](docs/images/screenshot-1.png "main window screenshot")

configuration schema editor:<br>
![configuration schema editor](docs/images/screenshot-editor-scheme.png "configuration schema editor")


# features

Showtime is a beat-driven slideshow application: slides are switched not only manually, but automatically in rhythm with a configurable beat stream (BPM, patterns, timeline).

- **Component-based architecture** — the application is assembled from components declared in a JSON configuration file (`components` + `connections`). You pick which components to run and wire them together via named protocols, keeping several configs for different shows.
- **Slide sources** — load slides from a folder on disk (`slides_source_folder`); attach slide metadata from a JSON file (`metadata_json`), readable/writable by the stream and the UI.
- **Beat stream (`beats_stream_timeline`)** — configurable BPM, ticks per beat, patterns with accented/quiet beats, and a repeating `flow` of patterns; validation rejects malformed patterns at config load.
- **Beat-driven slide stream (`slides_stream`)** — switches slides in sync with beats; supports pause/resume, next/previous slide, progress tracking, and slide tags/rating.
- **GUI (`ui_main`)** — full-screen slideshow window built with Qt/PySide6:
  - configurable translucent overlay: grid/vbox/hbox layouts with areas and widgets (`beat_info`, `bpm_info`, `slides_stream_info`, `spacer`), with styles and size policies;
  - hotkeys: fullscreen control, slide navigation, pause, tap tempo, beat/pattern navigation and reset, tags dialog, slide voting;
  - scripted shortcuts: bind Python scripts to keys, executed in a sandbox with a limited context (no attribute access, f-strings, or outside names).
- **Monitoring (`monitor_logger`)** — observe beat and slide events in the log.
- **Protocol-based connections** — control and data flow (start/stop, BPM, slide switching, metadata request/reply) is expressed as explicit connections between components.

## install slideshow application
- download executable file from [releases](https://gitflic.ru/project/fract4lex/showtime/release) and put it into desirable folder.

## update slideshow application 
- download new executable file and override old executable.

# usage
- you should use configuration file for configuration of application
- you should create configuration file based on [example](./showtime-config.example.json) more details [here](./docs/usage/configuration/index.md)
- run application with command line:
  - with application folder nested configuration file ```<path-to-application>```
  - with specific configuration file `<path-to-application> --config <path-to-config-file>`
  - you can specify more available arguments according to [specification](./docs/usage/cmd-args/index.md): `<path-to-application> --help`


## windows script 
To use installed utils from command line without any additional preparing 
but to avoid version conflicts in case if you have few versions installed in your working environment
we recommend use `bat` script file which prepare environment only for application.

```bat
cd <path-to-showtime-application-folder>
set "CONFIG_FILE=<path-to-slideshow-config>"

showtime.exe --config "%CONFIG_FILE%" --log info
```

example:
```bat
cd \Users\someuser\apps\showtime
set "CONFIG_FILE=C:\Users\someuser\apps\showtime\showtime-config.json"

showtime.exe --config "%CONFIG_FILE%" --log info
```

You could create link or shortcut on corresponding `bat` file to execute configured application by mouse click on it.


# license

Showtime is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version.

Showtime is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See the [GNU General Public License v3.0](./LICENSE) for
details.