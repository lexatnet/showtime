# Дизайн-система showtime (v1, внедрена 2026-09-15)

Минималистичная, стильная тема для UI-компонентов showtime (config editor,
рантайм-оверлей, инфо-виджеты) с учётом производительности и кроссплатформенности
(Linux + wine/Windows, PyInstaller onefile). Внедрена полностью: тёмная тема —
дефолт, светлая — по выбору (`editor.theme` в конфиге).


## Принципы

1. **Минимализм**: только 1 accent-цвет, две нейтральные шкалы (тёмная/светлая),
   никаких градиентов и теней без причины; пусто́е пространство вместо рамок.
2. **Производительность**: вся стилизация через **один статический QSS-файл**,
   загружаемый один раз при старте приложения (`QFile.readAll` → `qApp.setStyleSheet`).
   Никаких setStyleSheet на каждый виджет/кадр (перекраска виджета = re-parse стиля
   + full repaint). Динамические цвета в рантайм-оверлее — только через QPalette
   (дёшево) и не в горячем цикле отрисовки.
3. **Кроссплатформенность**: не полагаться на нативный QStyle (QFusionStyle — база,
   одинаково на Linux/Windows); системные шрифты через generic fallback-цепочку;
   проверка DPI-масштабирования (Qt6 high-DPI по умолчанию).
4. **Токены вместо магических значений**: цвета/отступы/радиусы объявлены один раз
   (tokens.json + сгенерированный QSS), код не хардкодит `#hex`.

## Токены

Источник истины: `tokens.json` (машинно-читаемый). Из него генерируется
`showtime.qss` скриптом `scripts/gen_qss.py` (этап 1 плана).

### Цвета — тёмная тема (основная, дефолт)

| Токен            | Значение  | Назначение                                  |
|------------------|-----------|---------------------------------------------|
| `bg/base`        | `#14161A` | фон окна / сцены                             |
| `bg/surface`     | `#1C1F26` | панели, диалоги, таблицы                     |
| `bg/surface-alt` | `#242833` | hover-строки, выделенные области             |
| `bg/input`       | `#101216` | поля ввода, редактор кода                    |
| `border/subtle`  | `#2C313C` | разделители, рамки полей                     |
| `border/strong`  | `#3B4252` | фокус-рамка, активные разделители            |
| `text/primary`   | `#E6E9EF` | основной текст                               |
| `text/secondary` | `#9AA3B2` | вторичный текст, подписи                     |
| `text/disabled`  | `#5C6572` | неактивные элементы                          |
| `accent/base`    | `#4C8DFF` | выделение, ссылки, главные кнопки            |
| `accent/hover`   | `#6BA1FF` | hover accent-элементов                       |
| `accent/pressed` | `#3A73D9` | нажатая кнопка                               |
| `danger/base`    | `#E5534B` | ошибки (валидация скриптов, delete)          |
| `success/base`   | `#57AB5A` | валидация прошла                             |
| `warning/base`   | `#C69026` | предупреждения                               |

Контраст `text/primary` на `bg/base` ≈ 13:1 (AA/AAA); `text/secondary` ≈ 6:1 (AA).

### Типографика

- UI: `-apple-system, "Segoe UI", "Noto Sans", Ubuntu, sans-serif` (fallback-цепочка,
  без поставки шрифта).
- Моно (редактор скриптов, JSON): `"JetBrains Mono", "Cascadia Code", "Consolas",
  "DejaVu Sans Mono", monospace`.
- Размеры: `text/xs` 11px (подписи-микро), `text/sm` 12px, `text/base` 13px
  (дефолт UI), `text/lg` 15px (заголовки диалогов), `text/code` 13px.
- Веса: 400 обычный, 600 заголовки/акценты (без 300 — плохо рендерится мелко).

### Геометрия

- Радиусы: `radius/sm` 4px (поля, кнопки), `radius/md` 6px (панели, диалоги).
- Отступы (сетка 4px): `space/1`=4, `space/2`=8, `space/3`=12, `space/4`=16,
  `space/6`=24.
- Кнопки: высота 28px; поля ввода: 26px; минимальная ширина кнопки 72px.
- Фокус: 1px рамка `accent/base` (вместо нативных пунктирных).

## Внедрение (как устроено)

```mermaid
flowchart LR
    TJ["docs/dev/design/tokens.json<br/>(источник истины)"] -->|scripts/gen_qss.py<br/>(без --theme: обе темы)| Q1["src/app/ui/showtime.qss (dark)"]
    TJ --> Q2["src/app/ui/showtime-light.qss (light)"]
    Q1 --> TH["src/app/ui/theme.py<br/>load_theme(app, theme)"]
    Q2 --> TH
    TH -->|Fusion + QPalette + QSS| APP["QApplication"]
    TH -->|tokens.set_theme| TK["src/app/ui/tokens.py<br/>color(), font_family()"]
    TK --> PAINT["paint-код: node, edge, minimap,<br/>script_editor, инфо-оверлеи"]
```

- **Сборка**: `pipenv run python scripts/gen_qss.py` — перегенерация обеих тем;
  тест `test_theme_qss.py::test_generated_file_matches_generator` следит, чтобы
  файлы в репозитории соответствовали генератору (править руками — нельзя).
- **Выбор темы**: секция `editor.theme` конфига (`"dark"` — дефолт, `"light"`);
  валидируется `EditorSectionSchema` (OneOf), применяется в
  `main.run_config_editor` после загрузки конфига, до показа окна.
  Переключение в рантайме не предусмотрено.
- **Код**: цвета из токенов — только через `app/ui/tokens.py`
  (`color('bg_base')`, `font_family('mono')`); хардкод `QColor("#...")` в
  виджетах запрещён. Paint-код (узлы/миникарта/редактор скриптов) читает
  токены при отрисовке — перекрашивается сменой активной темы.
- **PyInstaller**: оба QSS кладутся в бинарь через `--add-data`
  (`scripts/build.py`); в рантайме путь резолвится через `sys._MEIPASS`.

Питфоллы (см. тесты): с активным QSS `app.style()` возвращает
`QStyleSheetStyle`-обёртку с пустым `objectName` — Fusion-базу в тестах
проверяем через палитру; primary-кнопка — `property class="primary"`
(селектор `QPushButton[class="primary"]`).

## Что НЕ входит в v1

- Иконки/иконочный шрифт (кнопки текстовые; SVG-иконки — отдельное решение позже).
- Анимации (fade/hover-transition) — Qt QSS их не поддерживает, делать QVariantAnimation
  ради этого не будем.
- Переключение темы в рантайме (без рестарта).

## Связанные документы

- `tokens.json` — машиночитаемые токены (этот каталог).
- `src/app/ui/showtime.qss` / `showtime-light.qss` — сгенерированные стили.
- Раздел «Редактор hook-скриптов» — `docs/usage/config-editor/index-ru.md`.
- План внедрения — `docs/dev/_todo.md`, раздел «Дизайн-система».
