[Select Language](index.md)
[Разработка](../index-ru.md) >
[Процесс релиза](index-ru.md)


# Процесс релиза

Процесс описан так, чтобы его можно было выполнить полностью вручную,
без скриптов. Скрипт `scripts/release.py` лишь автоматизирует шаги 1–6;
каждому шагу скрипта соответствует ручная команда ниже.

Релиз собирается **на теге**: имя артефакта формируется из `git describe`,
поэтому собирать нужно после создания тега.

Сборка релиза проверяет, какую версию собирает: `--expect-version <tag>`
останавливает сборку, если HEAD не на этом теге (иначе `git describe` даст
`<тег>-N-g<хеш>`), а `scripts/release.py --build` дополнительно запускает
готовый артефакт с `--version` и сверяет вывод с тегом.

## 1. Подготовка

- Убедиться, что рабочее дерево чистое: `git status`.
- Обновить основную ветку: `git pull origin <main-branch>`.
- Проверить тесты: `pipenv run pytest -m "not build"`.
- Выбрать тег по [семантическому версионированию](https://semver.org/lang/ru/):
  `v<MAJOR>.<MINOR>.<PATCH>[-alpha|-beta.N]`, например `v0.0.2-alpha`.

## 2. Создать тег (шаг скрипта: `--create-tag`)

```bash
git tag -a v0.0.2-alpha -m "Release v0.0.2-alpha"
```

## 3. Отправить тег в репозиторий (шаг скрипта: `--push-tag`)

```bash
git push origin v0.0.2-alpha
```

## 4. Собрать linux-версию (шаг скрипта: `--build`)

На linux-машине (подробности: [сборка](../build/index-ru.md)):

```bash
pipenv run python scripts/build.py --target linux --expect-version v0.0.2-alpha
# или обёртка (аргументы прокидываются)
./scripts/build-for-linux.sh --expect-version v0.0.2-alpha
```

Артефакт: `dist/showtime-<version>.linux.x64.bin`, где `<version>` = вывод
`git describe --tags --match=v*` (на теге совпадает с тегом, например
`v0.0.2-alpha`). Если артефакт не версионирован — собирайте на теге
или переименуйте вручную в `showtime-<tag>.linux.x64.bin`.

Проверка перед вложением: `dist/showtime-<tag>.linux.x64.bin --version`
печатает `Showtime <version>` — та же версия, что в имени файла.

## 5. Собрать windows-версию (шаг скрипта: `--build`)

Один из вариантов (подробности: [сборка](../build/index-ru.md)):

- на windows-машине:

  ```bat
  pipenv run python scripts\build.py --target windows --expect-version v0.0.2-alpha
  ```

- на linux — кросс-сборка через wine (требуется `./scripts/setup-wine.sh`):

  ```bash
  pipenv run python scripts/build.py --target windows --expect-version v0.0.2-alpha
  ```

Артефакт: `dist/showtime-<tag>.windows.x64.exe`.

## 6. Создать релиз и приложить артефакты (шаги скрипта: `--create-release`, `--upload-artifacts`)

Вручную — через веб-интерфейс хостинга (gitflic):

1. Создать новый релиз по тегу `v0.0.2-alpha` с описанием изменений
   (changelog: список значимых изменений с прошлого тега —
   `git log v<предыдущий-тег>..v0.0.2-alpha --oneline`).
2. Приложить исполняемые файлы. Конвенция имён вложений:
   - для windows — `showtime-<tag>.windows.x64.exe`
   - для linux — `showtime-<tag>.linux.x64.bin`

## 7. Опубликовать релиз (шаг скрипта: `--publish-release`)

Опубликовать релиз (в веб-интерфейсе: превратить черновик в опубликованный).
Релиз должен стать видимым по постоянной ссылке тега.

## Автоматизация: scripts/release.py

Скрипт выполняет шаги 2–7 по флагам, ничего не делая без явного указания:

```bash
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
pipenv run python scripts/release.py --tag v0.0.2-alpha --build
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-release --upload-artifacts --publish-release
```

- `--create-tag` — создать аннотированный тег (шаг 2);
- `--push-tag` — отправить тег в `origin` (шаг 3);
- `--build` — собрать обе платформы с проверкой версии (шаги 4–5): требует,
  чтобы HEAD стоял на теге; передаёт в `scripts/build.py` `--expect-version <tag>`
  и после сборки сверяет вывод `--version` артефакта с тегом;
- `--create-release` — вывести заготовку описания релиза из git log
  и открыть страницу создания релиза (шаг 6; на хостинге без API релиз
  создаётся вручную);
- `--upload-artifacts` — вывести артефакты для ручного вложения и проверить
  их имена по конвенции (шаг 6);
- `--publish-release` — напомнить финальные проверки публикации (шаг 7).

Каждый шаг идемпотентен и безопасен для повторного запуска; скрипт не
выполняет действий, требующих полномочий веб-интерфейса, без подтверждения.
