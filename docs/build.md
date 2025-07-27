# Build


## Build on linux

### For linux

```bash
./scripts/build-for-linux.sh
```


### For Windows

1. install VirtulBox
2. create Windows Virtual Machine(WVM) (use education version of windows)
3. install python 3.12
4. install pipenv
5. install git
6. git clone
7. cd showtime
8. pipenv install --dev
9. pipenv install --dev pywin32-ctypes
10. pipenv run pyinstaller --onefile --name showtime.exe src\main.py

<!-- ```bash
sudo apt-get install wine
cd /tmp
wget "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
wine python-3.12.10-amd64.exe
# install with add to path
wine pip.exe install pipenv

cd <project-folder>
wine pipenv install
``` -->