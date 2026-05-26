```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip setuptools
pip install pipenv
export PIPENV_VENV_IN_PROJECT=1
pipenv install  --dev
```