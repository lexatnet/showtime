# Переводы интерфейса (gettext)

- Язык исходных строк — английский (msgid), секция конфига `ui.language`:
  `en` (дефолт) | `ru`. План: docs/dev/_todo.md, пункт «Интернационализация».
- Русский каталог: `locale/ru/LC_MESSAGES/showtime.po` — правки текста
  делаются здесь; `.mo` в git не хранится.
- Компиляция: `python scripts/build-translations.py` (скрипт с чистым
  парсером po, без polib; требуется заголовочная запись `msgid ""` с
  `charset=UTF-8`).
- Новый UI-текст: литерал в коде — английский msgid в `_(...)`;
  русский перевод — в ru.po. Голые кириллические литералы в UI-слое
  запрещены (scripts/check-ui-literals.py, шаг в check-quality.sh;
  allowlist — shortcut_engine.py, LAYOUT_PAIRS — раскладка клавиш).
- Каталог попадает в сборку автоматически (build.py компилирует .mo
  и подключает locale через --add-data).
