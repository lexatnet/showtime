# Build


## Build on linux

### For linux

```bash
scripts/build.sh
```


### For Windows
```bash
sudo apt-get install wine
cd /tmp
wget "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
wine python-3.12.10-amd64.exe
# install with add to path
wine pip.exe install pipenv

cd <project-folder>
wine pipenv install
```