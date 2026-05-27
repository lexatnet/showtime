# Настройка окружениия для локальной разработки

`Linux`

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip setuptools
pip install pipenv
export PIPENV_VENV_IN_PROJECT=1
pipenv install  --dev
```

`Windows`

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -U pip setuptools
$env:PIPENV_VENV_IN_PROJECT=1
pipenv install  --dev
pipenv install --dev pywin32-ctypes
pipenv run pyinstaller --onefile --name showtime.exe src\main.py
```