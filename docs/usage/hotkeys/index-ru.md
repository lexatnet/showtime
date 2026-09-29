[Select Language](index.md)
[Руководство пользователя](../index-ru.md) >
[Клавиши быстрого доступа (хоткеи)](index-ru.md)


# Клавиши быстрого доступа (хоткеи)

Привязки клавиш настраиваются в файле конфигурации в секции [`main_window.shortcuts`](../configuration/components/ui/main/index-ru.md) компонента `ui_main`.

Каждый ярлык задается объектом с полями:
- `trigger` - клавиша или комбинация (в формате `QKeySequence`, например `"Ctrl+F"`, `"Right"`, `"Esc"`), либо стандартная клавиша вида `"StandardKey.Cancel"` (это Esc);
- `action` - имя встроенного действия, либо
- `script` - путь к скрипту `.py`, который будет выполнен.

## Как работает обработка нажатия

Клавиши обрабатываются движком шорткатов (`ShortcutEngine`), установленным
глобальным фильтром событий на приложение — нажатия ловятся независимо от
того, какой виджет в фокусе. Сопоставление клавиш раскладко-независимое:
кириллическая клавиша нормализуется в «каноническую» латинскую (ЙЦУКЕН),
поэтому триггер `B` срабатывает и на русской раскладке (физическая клавиша `И`).

```mermaid
flowchart TD
    KEY["Нажатие клавиши<br/>в любом виджете"] --> APP["QApplication<br/>глобальный eventFilter"]
    APP --> SO{ShortcutOverride<br/>от scroll-областей?}
    SO -->|"клавиша — наш шорткат"| ACC["event.accept()<br/>встроенный shortcut не срабатывает"]
    SO -->|нет наш| SKIP["доставка как обычно"]
    ACC --> NORM
    APP --> NORM["Нормализация клавиши<br/>(ЙЦУКЕН → латиница)"]
    NORM --> TREE{"Поиск в дереве<br/>шорткатов"}
    TREE -->|"лист: действие"| ACT["action из белого списка<br/>или script"]
    TREE -->|"префикс"| SEQ["Накопление последовательности<br/>(напр. 'G G', таймаут 1с)"]
    TREE -->|"не найдено"| PASS["событие уходит дальше"]
```

Последовательности клавиш работают в стиле IDE: `"G G"`, `"Ctrl+K B"` —
нажатия накапливаются с таймаутом 1с; одиночный шорткат, являющийся
префиксом последовательности, исполняется по таймауту.

## Действия (`action`)

| Действие | Описание |
|---|---|
| `toggle_fullscreen` | переключить полноэкранный режим |
| `enter_fullscreen` | развернуть окно на весь экран (вариант из `docks.fullscreen_default`) |
| `enter_fullscreen_clean` | полный экран «чистый показ»: дисплей + оверлей, панели скрыты |
| `enter_fullscreen_panels` | полный экран «с панелями»: dock-панели видимы |
| `toggle_overlay` | показать/скрыть оверлей над дисплеем |
| `open_config_editor` | открыть окно конфигурации (немодально) |
| `exit_fullscreen` | вернуть окно в развёрнутый режим |
| `cancel_action` | выход из полноэкранного режима |
| `display_next_slide` | следующий слайд |
| `display_previous_slide` | предыдущий слайд |
| `show_tags_dialog` | редактирование тегов слайда |
| `vote_slide` | оценка слайда (рейтинг) |
| `tap_tempo` | задание темпа постукиванием (tap tempo) |
| `reset_tap_tempo` | сброс tap tempo |
| `toggle_pause` | пауза/продолжение |
| `push_slide_metadata` | сохранить метаданные текущего слайда |
| `reset_beat_progress` | сброс прогресса бита |
| `next_beat` | следующий бит |
| `prev_beat` | предыдущий бит |
| `reset_pattern_progress` | сброс прогресса паттерна |
| `next_pattern` | следующий паттерн |
| `prev_pattern` | предыдущий паттерн |

Контекстное меню по правой кнопке мыши дублирует основные действия:
«Панели» (вкл/выкл панелей), «Режим показа» (полноэкранные варианты,
оверлей, редактирование оверлея) и «Открыть конфигурацию…».

## Схема прохождения действия

Действие (`action`) или `script` активируется нажатием клавиши в `ui_main` и отправляется в соответствующую связь по управляющему протоколу:

```mermaid
flowchart LR
    KEY["Нажатие клавиши<br/>(trigger)"] --> UI["ui_main<br/>обработчик действия"]
    UI -->|action / script| CTRL["link-канал управления"]

    CTRL -->|beats_stream_control / beats_stream_timeline_control| BT["beats_stream_timeline"]
    CTRL -->|slides_stream_control| SLS["slides_stream"]
    CTRL -->|metadata_control| MD["metadata_json"]
```

Пример: `Right` → действие `display_next_slide` → `slides_stream_control` → слайдстрим; `B` → `tap_tempo` → `beats_stream_control` → установка BPM в битстриме.

## Скрипты (`script`)

Вместо действия можно указать путь к Python-скрипту. Скрипт выполняется при нажатии клавиши. В контексте скрипта доступны следующие функции:

- `log(data)` - записать сообщение в лог;
- `display_next_slide()` - показать следующий слайд;
- `display_previous_slide()` - показать предыдущий слайд;
- `reset_beat_progress()` - сбросить прогресс бита;
- `reset_pattern_progress()` - сбросить прогресс паттерна;
- `next_beat()`, `prev_beat()` - следующий/предыдущий бит;
- `next_pattern()`, `prev_pattern()` - следующий/предыдущий паттерн;
- `get_status()` - текущий статус (`idle`, `in_progress`, `paused`).

Скрипты выполняются в песочнице: доступны только функции контекста и переменные с префиксом `var_`; f-строки, доступ к атрибутам (`x.y`) и имена вне контекста запрещены — скрипт с запрещённой конструкцией отклоняется при загрузке конфига.

## Раскладка клавиатуры и layout_map

Горячие клавиши срабатывают независимо от активной раскладки: встроенная таблица соответствия (ЙЦУКЕН) связывает физические клавиши — триггер `T` срабатывает и на клавише `Е` русской раскладки.

Поддерживаются комбинации с несколькими модификаторами (`"Ctrl+Shift+F"`) и последовательности клавиш через пробел (`"G G"`, `"Ctrl+K B"`) в стиле IDE.

Для нестандартной раскладки таблицу можно дополнить секцией `layout_map` в `main_window` (формат: латинская буква -> символ той же физической клавиши):

```json
"main_window": {
  "layout_map": { "q": "й", "b": "и" },
  "shortcuts": [...]
}
```

## Диалог тегов и оценок

По действию `show_tags_dialog` (клавиша `T` в example-конфиге) открывается модальный диалог редактирования тегов текущего слайда; по `vote_slide` (`V`) — диалог оценки.

Подсказки тегов в диалоге:

- базовый уровень — все теги из хранилища метаданных (`--metadata`);
- недавние теги, добавленные в этой сессии, показываются впереди (их вес выше);
- теги с разделителем `.` (например `animal.mammal.canine`) раскрываются в подсказки всех уровней иерархии: `animal`, `animal.mammal`, `animal.mammal.canine`.

Положение и размер диалога запоминаются между открытиями (в рамках одного запуска приложения).

![Диалог тегов](../../images/screenshot-hotkeys-tags-dialog.png)

Выпадающий список подсказок при наборе префикса:

![Подсказки тегов](../../images/screenshot-hotkeys-tags-popup.png)

Диалог оценки (`vote_slide`):

![Диалог оценки](../../images/screenshot-hotkeys-rate-dialog.png)

## Пример настройки

Пример назначения скриптов (в актуальном example-конфиге секция `shortcuts` содержит только встроенные действия — скрипты можно добавить по образцу):

```json
"shortcuts": [
  { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
  { "trigger": "Esc", "action": "cancel_action" },
  { "trigger": "Right", "action": "display_next_slide" },
  { "trigger": "Left", "action": "display_previous_slide" },
  { "trigger": "T", "action": "show_tags_dialog" },
  { "trigger": "V", "action": "vote_slide" },
  { "trigger": "B", "action": "tap_tempo" },
  { "trigger": "R", "action": "reset_tap_tempo" },
  { "trigger": "Space", "action": "toggle_pause" },
  { "trigger": ".", "script": "<путь>/next_slide.script.py" },
  { "trigger": ",", "script": "<путь>/prev_slide.script.py" }
]
```

### Примеры скриптов

Вместо **встроенного действия** можно назначить произвольное поведение скриптом — например, клавиша `.` вызывает `next_slide.script.py`, а `,` — `prev_slide.script.py` (файлы лежат в корне репозитория рядом с конфигом):

`next_slide.script.py`:

```python
log("next_slide SCRIPT")

reset_pattern_progress()
if get_status() != "in_progress":
    display_next_slide()

log("next_slide SCRIPT END")
```

`prev_slide.script.py`:

```python
log("prev_slide SCRIPT")
reset_pattern_progress()
if get_status() != "in_progress":
    display_previous_slide()
log("prev_slide SCRIPT END")
```

Разбор:

- `reset_pattern_progress()` — сбрасывает прогресс паттерна (переход слайда не «съедает» ритм битов);
- `get_status() != "in_progress"` — листаем слайды только когда слайдстрим спокоен (иначе нажатия игнорируются, чтобы не сбить показ под биты);
- `display_next_slide()` / `display_previous_slide()` — функции контекста `ui_main`, отправляющие команду по протоколу `slides_stream_control` в слайдстрим.

Подробнее о структуре секции `main_window` смотрите в [описании компонента `ui_main`](../configuration/components/ui/main/index-ru.md).