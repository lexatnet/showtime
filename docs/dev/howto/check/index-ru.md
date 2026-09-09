[Select Language](index.md)
[Разработка](../../index-ru.md) >
[How-to](../index-ru.md) >
[Проверки проекта](index-ru.md)


# Проверки проекта

```bash
source .venv/bin/activate

# статическая проверка типов
mypy src/main.py

# линтер
pipenv run ruff check tests/
pipenv run ruff format --check tests/
```

## Тесты

Проект покрыт юнит- и интеграционными тестами на [pytest](../../../../tests), пакет `pytest` добавлен в `[dev-packages]`.

```bash
# установить тестовую зависимость (первый раз)
pipenv install --dev pytest

# запустить весь набор
pipenv run pytest -q

# запустить конкретный файл тестов
pipenv run pytest tests/test_channel_base.py -q

# запустить конкретный тест
pipenv run pytest tests/test_linker.py::test_cartesian_expansion_protocols_sources_targets -q
```

Замечания:

- Тесты Qt-сигналов выполняются headless: `tests/conftest.py` при импорте ставит `QT_QPA_PLATFORM=offscreen` (до импорта PySide6) и создаёт единственный `QCoreApplication` на сессию.
- Пакет ищется в `src/` через `pythonpath = src` (см. `pytest.ini`).
- Для тестов `D`-правила (docstrings) в ruff отключены для `tests/**` (см. `ruff.toml`).
- Интеграционные тесты (`tests/test_integration_host.py`) строят приложение целиком (`Config → Host → run()`) на временном конфиге и проверяют сквозные потоки каналов без GUI.