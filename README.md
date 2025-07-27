# Showtime

linux kde screenshot example:<br>
![linux kde screenshot example](docs/images/screenshot-1.png "linux kde screenshot example")


## install slideshow application 
- download executable file from [releases](https://gitflic.ru/project/fract4lex/showtime/release) and put it into desirable folder.

## update slideshow application 
- download new executable file and override old executable.

# usage
- you should use configuration file for configuration of application
- you should create configuration file based on [example](./showtime-config.example.json) more details [here](./docs/configuration.md)
- run application with command line:
  - with application folder nested configuration file ```<path-to-application>```
  - with specific configuration file `<path-to-application> --config <path-to-config-file>`
  - you can specify more available arguments according to [specification](docs/cmd-args.md): `<path-to-application> --help`

## hotkeys/shortcuts

- `Ctrl+F` - toggle fullscreen
- `Esc` - exit fullscreen
- `right arrow` - next image
- `left arrow` - previous image
- `b` - tap tempo for selected beat stream
- `r` - reset tap tempo
- `space` - toggle Pause
 

## windows script 
To use installed utils from command line without any additional preparing 
but to avoid version conflicts in case if you have few versions installed in your working environment
we recommend use `bat` script file which prepare environment only for application.

```bat
cd <path-to-showtime-application-folder>
set "METADATA=<path-to-slideshow-metadata>"
set "CONFIG_FILE=<path-to-slideshow-config>"

showtime.exe --config "%CONFIG_FILE%" --metadata "%METADATA%" --log info
```

example:
```bat
cd \Users\someuser\apps\showtime
set "METADATA=C:\Users\someuser\showtime-metadata.json"
set "CONFIG_FILE=C:\Users\someuser\apps\showtime\showtime-config.json"

showtime.exe --config "%CONFIG_FILE%" --metadata "%METADATA%" --log info
```

You could create link or shortcut on corresponding `bat` file to execute configured application by mouse click on it.