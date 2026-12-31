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
`git describe --tags --match=v*` без ведущего «v»: на теге `v0.0.2-alpha`
файл называется `showtime-0.0.2-alpha.linux.x64.bin`. Если артефакт не
версионирован — собирайте на теге или переименуйте вручную.

Проверка перед вложением: `dist/showtime-<version>.linux.x64.bin --version`
печатает `Showtime <version>` — та же версия, что в имени файла (без «v»).

## 5. Собрать windows-версию (шаг скрипта: `--build`)

Один из вариантов (подробности: [сборка](../build/index-ru.md)):

- на windows-машине:

  ```bat
  pipenv run python scripts\build.py --target windows --expect-version v0.0.2-alpha
  ```

- на linux — кросс-сборка через wine (требуется `./scripts/setup-wine.sh`):

  ```bash
  export PATH="$HOME/wine110/opt/opt/wine-devel/bin:$PATH"   # wine 11 первым в PATH
  export WINEPREFIX="$HOME/wine110-prefix"
  pipenv run python scripts/build.py --target windows --expect-version v0.0.2-alpha
  ```

  `build.py` берёт `wine` из `PATH`: системный wine 10 падает на
  `ucrtbase.crealf`, поэтому wine 11 ставится первым в `PATH` (подробности —
  [сборка](../build/index-ru.md)).

Артефакт: `dist/showtime-<version>.windows.x64.exe`.

## 6. Создать релиз и приложить артефакты (шаги скрипта: `--create-release`, `--upload-artifacts`)

Релиз создаётся через публичный REST-API GitFlic (`api.gitflic.ru`):
веб-интерфейс нужен один раз — чтобы создать токен.

1. Профиль → Настройки → API токены → Создать; права `PROJECT_READ`,
   `PROJECT_WRITE` и `PROJECT_EDIT`. Создание релиза относится к записи
   (`PROJECT_WRITE`: с одним `PROJECT_EDIT` запрос отдаёт HTTP 403 — проверено
   на живом релизе), правка описания и вложения — к редактированию
   (`PROJECT_EDIT`). Полный релиз требует оба, поэтому набор из трёх прав —
   минимальный рабочий.
2. Токен положить в файл `~/.config/showtime/gitflic-token` (chmod 600)
   или в переменную `GITFLIC_TOKEN`; в репозиторий он не попадает.
3. Проект по умолчанию — `fract4lex/showtime`; другой задаётся переменной
   `GITFLIC_PROJECT=owner/project`.

Ручной путь без скрипта остаётся прежним: создать в веб-интерфейсе релиз по
тегу `v0.0.2-alpha` и приложить файлы. Конвенция имён вложений:

- для windows — `showtime-<version>.windows.x64.exe`
- для linux — `showtime-<version>.linux.x64.bin`
  (`<version>` — тег без ведущего «v»: `v0.0.6-alpha` → `0.0.6-alpha`)
- лицензия `LICENSE` (GPL-3.0) — вместе с бинарниками.

Название релиза — `Showtime <версия>` без ведущего «v»: «v» остаётся только
в имени тега (это git-идентификатор), а в названии стоит версия продукта.
Имена вложений берутся из `dist/` как есть, без переименования: версия в них
тоже без «v» и совпадает с выводом `--version` собранного файла.

Черновика у релиза нет: созданный через API релиз сразу виден на странице
проекта. Поэтому порядок — собрать, проверить, создать, залить, записать
описание.

## 7. Записать описание релиза (шаг скрипта: `--publish-release`)

Отдельного действия «опубликовать» нет: публикация — это запись описания,
в котором перечислены вложения с размерами и `sha256`. Скрипт собирает
описание (`git log <предыдущий тег>..<тег>`, разложенный по типам
Conventional Commits, плюс таблица файлов), отправляет его в API и сверяет
прочитанное с локальным текстом.

Описание собирается в **HTML**, а не в markdown: поле описания — rich-text
редактор GitFlic, он хранит разметку сам и в обычном тексте схлопывает
переводы строк. Проверено на прежних релизах: markdown-описание одного
лежит обёрнутым в ```` ```plaintext ```` (оттого видно как код), у другого
решётки экранированы. Готовый HTML кладётся рядом с артефактами
(`dist/release-<тег>.html`) — его видно до отправки.

## Автоматизация: scripts/release.py

Скрипт выполняет шаги 2–7 по флагам и ничего не делает без явного указания:

```bash
# только чтение: проверить токен и посмотреть текущие релизы
pipenv run python scripts/release.py --tag v0.0.2-alpha --list-releases

pipenv run python scripts/release.py --tag v0.0.2-alpha --create-tag --push-tag
pipenv run python scripts/release.py --tag v0.0.2-alpha --build
pipenv run python scripts/release.py --tag v0.0.2-alpha --create-release --upload-artifacts --publish-release
```

- `--create-tag` — создать аннотированный тег (шаг 2);
- `--push-tag` — отправить тег в `origin` (шаг 3);
- `--build` — собрать обе платформы с проверкой версии (шаги 4–5): требует,
  чтобы HEAD стоял на теге; передаёт в `scripts/build.py` `--expect-version <tag>`
  и после сборки сверяет вывод `--version` артефакта с тегом;
- `--list-releases` — только чтение: список релизов проекта;
- `--create-release` — создать релиз по тегу через API, приложив архив
  исходников (шаг 6); если релиз по тегу уже есть, шаг ничего не делает;
- `--upload-artifacts` — приложить артефакты и `LICENSE` (шаг 6).
  Одноимённое вложение сначала удаляется, поэтому повторный запуск
  заменяет файл, а не плодит копию. После загрузки сверяются размер и
  `sha256` из ответа API — проверка результата, а не кода ответа. Файл,
  не принятый по allowlist типов, получает HTTP 415: для `LICENSE` это
  предупреждение (догрузите через веб-интерфейс), для артефактов — ошибка;
- `--archive-rejected` — упаковать исполняемые (windows `.exe`) в zip перед
  загрузкой: REST-API их не принимает, а архив принимает;
- `--remove-attachment <имя>` — удалить вложение релиза по имени (ошибочно
  залитый файл, замена вручную загруженного);
- `--publish-github` — опубликовать зеркало релиза на GitHub (см. ниже);
- `--publish-release` — записать описание с таблицей вложений (шаг 7);
- `--dry-run` — напечатать план запросов, не обращаясь к API.

Ограничение сервиса: через REST-API нельзя приложить windows-исполняемый
файл. Сервер определяет тип вложения по содержимому (`application/x-dosexec`
или `application/x-msdownload`) и отвечает HTTP 415 — переименование и
подмена `Content-Type` не помогают, проверено. Форма веб-интерфейса те же
файлы принимает, поэтому `--upload-artifacts` заливает linux-артефакт,
а `.exe` и `LICENSE` печатает отдельным списком и завершается с кодом 1:
его прикладывают вручную на странице релиза. Таблицу с хешами в описании
`--publish-release` строит по локальным файлам и после ручного шага.

Если ручной шаг неприемлем (например, релиз из конвейера), есть режим
`--archive-rejected`: windows-артефакт перед загрузкой упаковывается в
`showtime-<версия>.windows.x64.zip` — zip-контейнер API принимает. Цена —
пользователь распаковывает архив, и ряд релизов становится неоднородным,
поэтому по умолчанию режим выключен.

Сетевые шаги идут через `scripts/gitflic_api.py` — тонкий клиент REST-API
на urllib, без внешних зависимостей. Сеть трогает только транспорт, поэтому
клиент проверяется тестами без обращения к сервису (`tests/test_release.py`).
Лимит сервиса — 500 запросов в час; полный релиз укладывается в десяток.

Каждый шаг идемпотентен и безопасен для повторного запуска.

## Зеркало на GitHub

Основной канал релиза — GitFlic; GitHub получает те же файлы и то же описание.

1. Тег отправляется в remote `github` отдельно (историю и remote меняет
   владелец): `git push github v0.0.2-alpha`.
2. Токен — fine-grained personal access token с правом Contents: read and
   write. Порядок в интерфейсе GitHub:
   1. аватар → **Settings** → **Developer settings** (низ левого меню) →
      **Personal access tokens** → **Fine-grained tokens** →
      **Generate new token**;
   2. **Resource owner** — владелец репозитория, **Repository access** →
      **Only select repositories** → `showtime`;
   3. **Permissions** → **Repository permissions** → **Contents**:
      **Read and write** (`Metadata: Read-only` добавляется сам);
   4. **Generate token** и скопировать значение — оно показывается один раз.

   Поля можно предзаполнить ссылкой (останется выбрать репозиторий):

   ```text
   https://github.com/settings/personal-access-tokens/new?name=showtime-release&target_name=lexatnet&expires_in=90&contents=write
   ```

   Токен положить в `~/.config/showtime/github-token` (chmod 600) или
   в переменную `GITHUB_TOKEN`.
3. Зеркало публикуется шагом `--publish-github`.

Отличия от GitFlic: ограничения на типы вложений нет, поэтому `.exe`
заливается автоматически и ручной шаг не нужен. Шаг идемпотентен: релиз
по тегу переиспользуется (описание обновляется), ассеты с совпадающим
размером и `digest` не перезаливаются. Репозиторий по умолчанию —
`lexatnet/showtime`, переопределяется переменной `GITHUB_REPO`.
