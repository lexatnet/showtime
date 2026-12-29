# Showtime — контракт для агента и ревьюера

Приложение на PySide6: слайдшоу, переключаемое в ритме битового потока.
Компонентно-канальная архитектура (`Host` + протоколы), конфиг — JSON.

## Окружение

- Python 3.14.5 (Pipfile, `[requires]`). Зависимости — только pipenv:
  `pipenv sync --dev`. Все команды запускаются через `.venv/bin/...`
  (гейт сам берёт `${VENV_PATH:-.venv}/bin`). Системный python не использовать.
- `src/` — код (`app/...`), `tests/` — pytest, `scripts/` — гейты, сборка,
  пробы; `docs/` — mkdocs; `examples/` — конфиги-пакеты.
- `.plans/` (планы и один `backlog.md`) и `.tmp/` (одноразовые пробы,
  `commit-msg.md`) — gitignored. `.tmp/` не архив: повторяемый рецепт пробы
  уходит в `scripts/` и `docs/dev/howto/probes/`, закрытая работа удаляется.
  Артефакты проб не коммитить.

## Команды

```bash
# запуск из исходников; phase-пример годится для живых проб, в обычном
# showtime-config.example.json в hook-секции плейсхолдер пути — старт падает
.venv/bin/python src/main.py --config showtime-config.phase.example.json --log debug

# редактор схемы конфигурации
.venv/bin/python src/main.py --edit <path-to-config>

# единый гейт качества (тот же набор, что в CI)
scripts/check-quality.sh

# тесты: весь набор / как в CI / один файл
xvfb-run -a .venv/bin/pytest -q
xvfb-run -a .venv/bin/pytest -q -m "not env_dependent and not flaky"
xvfb-run -a .venv/bin/pytest tests/test_x.py -q

# документация: сборка после правки доков (в гейт не входит)
.venv/bin/python -m mkdocs build --strict
```

## Документация

Полное оглавление — `nav:` в `mkdocs.yml`; он покрывает все страницы и
проверяется `scripts/check-docs.py`, поэтому это единственный актуальный
индекс. Копию в этот файл не заводить. Ориентиры по частым задачам:
архитектура — `docs/dev/arch/`, состав и запуск гейта —
`docs/dev/howto/check/`, поля конфига — `docs/usage/configuration/`.
Устройство самой документации (языковые файлы, крошки, относительные
ссылки, шаблоны) — `docs/dev/documentation/`: читать перед первой правкой
доков.

## Правила

- «Локально зелено» = «CI зелёный»: проверки запускаются только через
  `scripts/check-quality.sh`; конвейеры вызывают этот скрипт, а не
  перечисляют шаги. Новую проверку добавляют в скрипт, а не в YAML.
- Идентификаторы и UI-msgid — по-английски; комментарии и docstring —
  по-русски.
- `src/` форматирует `black --line-length=88`; `ruff format` по `src/` не
  запускать (у ruff `line-length = 99`, форматтеры спорят). В `tests/` линт —
  `ruff check`, форматного гейта нет.
- Новый тип компонента или поле конфига — одна правка в нескольких местах:
  реестр `src/app/lib/component/registry.py`, схема
  `src/app/lib/config/<type>/schema.py`, DTO, поля формы редактора, пример
  конфига, доки ru/en. `tests/test_component_registry.py` падает, если
  реестр и `ComponentType` разъехались, — чистка входит в ту же правку.
- Сгенерированные `showtime.qss` / `showtime-light.qss` руками не править:
  источник — `scripts/qss_template.qss` и `docs/dev/design/tokens.json`,
  регенерация `scripts/gen_qss.py`, тест сверяет файл с генератором.
- Строки UI — только через `_()` с английским msgid; кириллический литерал в
  UI-слое валит гейт. Перевод — `locale/ru/LC_MESSAGES/showtime.po`, `.mo`
  собирается `scripts/build-translations.py`.
- Документация правится парой ru/en в одном коммите: структура, крошки и
  ссылки проверяются `scripts/check-docs.py`.
- В коде и доках не ссылаться на планы, номера решений и «этап N»: это живёт
  только в `.plans/` (gitignored); гейт — `scripts/check-plan-refs.py`.
- Коммит-сообщения — Conventional Commits (`тип(scope): ...`), тело —
  факты live-проверки. Текст сообщения кладётся в `.tmp/commit-msg.md`.
- Историю и состояние git-репозитория меняет только владелец: `commit`,
  `push`, `merge`, `rebase`, `reset`, `revert`, `cherry-pick`, `tag`,
  создание/переименование/удаление веток, переключение ветки
  (`checkout`/`switch`), `stash apply/pop/drop`, `submodule`, правка
  remote/config. Агент готовит текст сообщения и печатает готовую команду
  (`git add` + `git commit -F`) для запуска владельцем.
- Агенту разрешены только обратимые и локальные операции: чтение
  (`status`, `diff`, `log`, `show`, `blame`), индексация собственных
  правок этапа (`git add`), точечный откат своих временных проб
  (`git restore -- <файл>`, `git checkout -- <файл>` с явным списком
  файлов). Никогда — `git checkout .`, `git restore .`, `git clean`:
  они уничтожают незакоммиченную работу владельца.
