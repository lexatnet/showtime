[Select Language](index.md)
[Разработка](../../index-en.md) >
[How-to](../index-en.md) >
[Project checks](index-en.md)


# Project checks

```bash
source .venv/bin/activate

# static type checking
mypy src/main.py

# linter
pipenv run ruff check tests/
pipenv run ruff format --check tests/
```

## Tests

The project is covered by unit and integration tests via [pytest](../../../../tests); the `pytest` package is added to `[dev-packages]`.

```bash
# install the test dependency (first time)
pipenv install --dev pytest

# run the whole suite
pipenv run pytest -q

# run a specific test file
pipenv run pytest tests/test_channel_base.py -q

# run a specific test
pipenv run pytest tests/test_linker.py::test_cartesian_expansion_protocols_sources_targets -q
```

Notes:

- Qt signal tests run headless: `tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen` on import (before importing PySide6) and creates a single `QCoreApplication` per session.
- The package is resolved from `src/` via `pythonpath = src` (see `pytest.ini`).
- ruff `D` rules (docstrings) are disabled for `tests/**` (see `ruff.toml`).
- Integration tests (`tests/test_integration_host.py`) build the full app (`Config → Host → run()`) on a temporary config and exercise end-to-end channel flows without a GUI.