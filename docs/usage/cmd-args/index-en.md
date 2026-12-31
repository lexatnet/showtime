[Select Language](index.md)
[Руководство пользователя](../index-en.md) >
[Command line arguments](index-en.md)


# Command line arguments

`-h`, `--help`:  
show help message and exit

`--version`:  
show program version and exit  
(in a built executable — the build version, from sources — `git describe --tags --match=v*`)

`-c CONFIG_FILE_PATH`,  
`--config CONFIG_FILE_PATH`:  
> (default value: `<application-folder>/showtime-config.json`)  
> path to configuration file

`-m METADATA`,  
`--metadata METADATA`:  
> (default value: `<application-folder>/showtime-metadata.json`)  
> path to json file to store/load slides metadata

`--log {error,warning,info,debug}`:  
> (default value: `error`)  
> logging level:  
>> `error` - logging errors only,  
>> `warning` - logging errors and warnings only,  
>> `info` - logging general information,  
>> `debug` - logging detailed information for debug application  

`-ng`, `--no-gui`:  
> run application without GUI

`-e`, `--edit`:  
> open the configuration schema editor instead of running the application  
> (see [Schema editor](../config-editor/index-en.md))

`--bundle BUNDLE_PATH`:  
> open a bundle folder instead of a config file: `config.json`,
> `metadata.json` and slides with relative paths; the same happens when a
> directory is passed to `-c` (see [Shareable bundle](../bundles/index-en.md))

`--allow-code`:  
> run code files of the config/bundle without asking for consent
> (non-interactive runs); `--no-scripts` wins

`--no-scripts`:  
> run without any user scripts: inline hooks, hook files and shortcut
> scripts are not executed

`--consent ACTION ...`:  
> manage remembered code-consent decisions (works without GUI and TTY):  
>> `--consent list` — show decisions: decision, date, fingerprint, config path;  
>> `--consent forget <path|all>` — drop the decision for a config or all.  
> A decision is bound to the contents of `config.json` and every code file:
> editing any of them asks again. `--allow-code` and `--no-scripts` win over
> a remembered decision. In window mode the "Code execution…" context-menu
> item shows and changes decisions; its actions take effect from the next
> launch, and in restricted mode the window title gets a "code disabled"
> suffix.

`--calibrate`:  
> measure the audio capture latency by click loopback and save the profile
> next to the config, without opening a window; before the run and after the
> profile is written it prints the effective value and its source ("from the
> config", "from the calibration file", "default by source type") together
> with warnings about a noisy measurement and a bluetooth device
> (see [audio_stream: capture latency calibration](../configuration/components/audio_stream/index-en.md))

## Shutdown

The application shuts down on `Ctrl+C` in the terminal (SIGINT) at any moment: during playback, while paused, with a modal dialog open (tags, rating) and in the schema editor (`--edit`).

## Startup flow

```mermaid
flowchart LR
    CLI["Command line"]
    ARGS["parse_args()<br/>--version, --config, --metadata, --log, --no-gui, --edit,<br/>--bundle, --allow-code, --no-scripts,<br/>--consent, --calibrate"]
    EDIT["Schema editor<br/>(--edit)"]
    CFG["config.json<br/>(--config)"]
    APP["QCoreApplication /<br/>QApplication (--gui/--no-gui)"]
    H["Host"]
    LOG["setup_logger()<br/>(--log)"]
    PID["save_pid()"]

    CLI --> ARGS
    ARGS --> LOG
    ARGS --> PID
    ARGS --> EDIT
    ARGS --> CFG --> H
    ARGS --> APP --> H
    H --> RUN["host.run()<br/>(linking components)"]
```