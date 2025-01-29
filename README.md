# Slideshow

linux kde screenshot example:
![linux kde screenshot example](docs/screenshot-1.png "linux kde screenshot example")

# install

## requirements:
- python 3.12
- pipenv

### python 
install python 3.12 in your working environment

#### linux
you could do it with many options with `asdf` of `pyenv` or system package installation

#### windows
- download installer from python.org
- run installer
- install with preferred options
  
### pipenv
install pipenv for python 3.12 in your working environment

### linux
- install pipenv with pip run `pip install pipenv`

#### windows
- install pipenv with pip run `<path-to-python-installation-folder>/Scripts/pip.exe install pipenv`


## install slideshow application 
- download files 
- enter project folder in command line
- install dependencies with command `pipenv install`

## update slideshow application 
- download files 
- enter project folder in command line
- install dependencies with command `pipenv install`

### linux
```bash
cd <path-to-slideshow-application-folder>
export PYTHON_312_PATH=<path-to-python-installation-folder>
export PYTHON_312_SCRIPTS=${PYTHON_312_PATH}\Scripts\
export PATH=${PYTHON_312_PATH};${PYTHON_312_SCRIPTS};${PATH}"
pipenv install
```
  
### windows script
you could add paths to python installation folder and python scripts folder to your Path variable
to use installed utils from command line without any additional preparing 
but to avoid version conflicts in case if you have few versions installed in your working environment
we recommend use bat script file which prepare environment only for application

```bat 
cd <path-to-slideshow-application-folder>
set "PYTHON_312_PATH=<path-to-python-installation-folder>"
set "PYTHON_312_SCRIPTS=%PYTHON_312_PATH%\Scripts\"
set "PATH=%PYTHON_312_PATH%;%PYTHON_312_SCRIPTS%;%PATH%"
pipenv install
```

example for someuser and python installed only for this user:
```bat
cd \Users\someuser\apps\python-qt-slideshow
set "PYTHON_312_PATH=C:\Users\someuser\AppData\Local\Programs\Python\Python312\"
set "PYTHON_312_SCRIPTS=C:\Users\someuser\AppData\Local\Programs\Python\Python312\Scripts\"
set "PATH=%PYTHON_312_PATH%;%PYTHON_312_SCRIPTS%;%PATH%"
pipenv install"
```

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