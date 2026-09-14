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

## Единая проверка

Скрипт запускает все проверки одним прогоном:

```bash
scripts/check-quality.sh
```

Состав: pylint по `src` (категории E/W; ~50 базовых предупреждений приняты —
скрипт не падает на них), проверка аннотаций `no-name-in-module`, ruff по
репозиторию.

### Правило аннотаций no-name-in-module (PySide6)

Ложные срабатывания pylint на импортах Qt подавляются только формой
`disable-next` на отдельной строке перед импортом. Inline-форма на строке
импорта (`from PySide6.QtCore import Qt  # pylint: disable=no-name-in-module`)
запрещена: она сливается с кодом и мешает переупорядочиванию импортов
инструментами. Проверка: `python scripts/check-pylint-annotations.py`
(inline на импортах — WARNING, disable-next не перед импортом — ERROR).

### Докстринги в ruff (D-правила) — чинятся постепенно

Отсутствующие докстринги (D100–D107) пока выключены в `ignore` `ruff.toml`,
чтобы не блокировать конвейер: по мере написания докстрингов категории
удаляются из ignore и становятся обязательными. Прочие D-правила (формат
текста докстринга) действуют уже сейчас.

## CI/CD (GitFlic)

Конвейер описан в [gitflic-ci.yaml](../../../../gitflic-ci.yaml) и запускается на собственном
агенте (Runner): у облачного GitFlic нет бесплатных общедоступных раннеров — задачи выполняет
агент, установленный на своей машине и зарегистрированный в настройках проекта
(Настройки проекта → Агенты CI/CD).

Порядок подключения:

1. Установить агент типа Docker (см. [Агент GitFlic Runner](../gitflic-runner/index-ru.md)) —
   задачи конвейера выполняются в контейнере CI-образа.
2. Пуш в ветку / merge request запускает конвейер автоматически.

## Тесты

Проект покрыт юнит- и интеграционными тестами на [pytest](../../../../tests), пакет `pytest` добавлен в `[dev-packages]`.

```bash
# установить тестовую зависимость (первый раз)
pipenv install --dev pytest

# запустить весь набор
pipenv run pytest -q

# отчёт покрытия по модулям (pytest-cov)
pipenv run pytest -q --cov=app --cov-report=term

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