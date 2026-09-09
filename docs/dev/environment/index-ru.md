[Select Language](index.md)
[Разработка](../index-ru.md) >
[Настройка окружения для локальной разработки](index-ru.md)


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
pip install pipenv
$env:PIPENV_VENV_IN_PROJECT=1
pipenv install  --dev
```