# Slideshow

linux kde screenshot example:
![linux kde screenshot example](docs/screenshot-1.png "linux kde screenshot example")


## install slideshow application 
- download files 
- enter project folder in command line
- install dependencies with command `pipenv install`

## update slideshow application 
- download files 
- enter project folder in command line
- install dependencies with command `pipenv install`


# usage
- enter project folder in command line
- run command `pipenv run python main.py <arguments>`

## arguments

- `-h, --help` - help description
- `-s, --source` - folder with images
- `-d, --delay` - delay between slides in seconds
- `-p, --slide-progress` - show slide progress
- `-c, --slideshow-progress` - countdown for of total slides in slideshow are shown
- `--log` - logging level, `error` - logging errors only, `info` - logging general information, `debug` - logging detailed information for debug application.

## hotkeys/shortcuts

- `Ctrl+F` - toggle fullscreen
- `Esc` - exit fullscreen
- `right arrow` - next image
- `left arrow` - previous image
- `t` - tag image with metatags
- `space` - toggle Pl
 

## windows script 
you could add paths to python installation folder and python scripts folder to your Path variable
to use installed utils from command line without any additional preparing 
but to avoid version conflicts in case if you have few versions installed in your working environment
we recommend use bat script file which prepare environment only for application

```bat
cd <path-to-slideshow-application-folder>
set "PYTHON_312_PATH=<path-to-python-installation-folder>"
set "PYTHON_312_SCRIPTS=%PYTHON_312_PATH%\Scripts\"
set "PATH=%PYTHON_312_PATH%;%PYTHON_312_SCRIPTS%;%PATH%"
pipenv run python main.py --source "<path-to-images-folder>"
```

example:
```bat
cd \Users\someuser\apps\python-qt-slideshow
set "PYTHON_312_PATH=C:\Users\someuser\AppData\Local\Programs\Python\Python312\"
set "PYTHON_312_SCRIPTS=C:\Users\someuser\AppData\Local\Programs\Python\Python312\Scripts\"
set "PATH=%PYTHON_312_PATH%;%PYTHON_312_SCRIPTS%;%PATH%"
pipenv run python main.py --source "C:\Users\someuser\photos"
```