[Select Language](index.md)
[Руководство пользователя](../../../../index-ru.md) >
[Конфигурация](../../../index-ru.md) >
[Компоненты](../../index-ru.md) >
[ui](../index-ru.md) >
[Компонент `ui_main`](index-ru.md)


# Компонент `ui_main`

Представляет собой графический интерфейс приложения: главное окно, отображение слайдов, оверлей с информацией, управление через горячие клавиши.

```json
{
  "type": "ui_main",
  "name": "<component-name>",
  "main_window": {
    "overlay": {
      "layout": {
        "type": "grid",
        ...
      },
      "widgets": [
        {
          "type": "<widget-type>",
          "area": "<area-name>"
        }
      ]
    },
    "shortcuts": [
      {
        "trigger": "<key-sequence>",
        "action": "<action-name>"
      }
    ]
  }
}
```

## `type`

Тип компонента. Общее поле для настройки всех компонентов, указывающее тип компонента. Для данного типа компонента: `ui_main`

## `name`

Уникальное имя настраиваемого компонента. Используется в секции настройки связей между компонентами.

## Связи

Компонент `ui_main` подключается в секции `connections` следующим образом:

- получает биты - протокол `beats_stream` (источник - битстрим);
- получает поток слайдов - протокол `slides_stream` (источник - слайдстрим);
- получает/отправляет метаданные слайдов - протокол `metadata_control` (компонент метаданных);
- отправляет управление битстримом - протокол `beats_stream_control` (запуск/остановка, установка BPM) и `beats_stream_timeline_control` (переключение битов и паттернов);
- отправляет управление слайдстримом - протокол `slides_stream_control` (следующий/предыдущий слайд).

Схема связей:

```mermaid
flowchart LR
    UI[ui_main]

    BT["beats_stream_timeline"] -->|beats_stream| UI
    SLS["slides_stream"] -->|slides_stream| UI
    SLS -.->|slides_stream: предсказание| UI
    MD["metadata_json"]

    UI -->|beats_stream_control| BT
    UI -->|beats_stream_timeline_control| BT
    UI -->|slides_stream_control| SLS

    UI ---|metadata_control: запрос/ответ| MD
```

Внутри окна поступающие данные распределяются так:

```mermaid
flowchart TD
    BEAT["signal_beat"] --> BIW["beat_info<br/>(прогресс бита)"]
    BEAT --> BIW2["bpm_info<br/>(темп)"]
    SLIDE["signal_slide"] --> DISP["Display<br/>(масштабирование + показ)"]
    SLIDE --> SSI["slides_stream_info<br/>(прогресс очереди)"]
    STATE["signal_state<br/>(slides_stream_control)"] --> SSI
    DISP --- OVL["Overlay (widgets по областям)"]
    KEYS["shortcuts"] -->|action/script| CTRL["control-каналы"]
    KEYS -->|"push_slide_metadata"| META["метаданные слайда"]
```

## `main_window`

Секция настройки главного окна. Содержит подсекции: `overlay` (оверлей поверх слайда), `docks` (dock-панели вокруг дисплея), `display` (стратегия масштабирования изображения) и `shortcuts` (горячие клавиши).

### `docks`

Необязательная секция dock-панелей: панели вокруг центрального дисплея,
которые перетаскиваются мышью, прикрепляются к сторонам окна, группируются
dock-вкладками (`tab_with`) и открепляются в плавающие окна. Оверлей
(если задан) продолжает работать поверх дисплея одновременно с панелями.

```json
{
  "docks": {
    "panels": [
      { "id": "mix", "title": "Микс", "area": "right",
        "tabs": ["bpm_info", "beat_info"] },
      { "id": "audio", "tabs": ["waveform_info"], "area": "bottom", "size": 120 }
    ],
    "fullscreen_default": "clean",
    "overlay_visible": true
  }
}
```

Поля:

- `panels` - массив панелей-контейнеров. Каждая панель:
  - `id` - уникальное имя панели (ключ раскладки `dock_state`), обязательно;
  - `tabs` - массив типов виджетов-вкладок панели (тот же набор, что в
    `overlay.widgets`); каждый виджет - одна вкладка внутри панели, обязателен
    (минимум одна вкладка); один тип может жить максимум в одной панели или
    одной секции оверлея;
  - `title` - заголовок панели (необязательно; по умолчанию - заголовок
    первой вкладки);
  - `area` - стартовая зона: `left`, `right`, `top` или `bottom`
    (по умолчанию `right`);
  - `tab_with` - `id` панели, с которой панель стартует dock-вкладкой
    в одной зоне окна (необязательно; это вкладки МЕЖДУ панелями -
    не путать с вкладками виджетов ВНУТРИ панели);
  - `floating` - стартовое положение: плавающее окно (`true`) или
    прикреплённая панель (необязательно);
  - `size` - стартовая ширина (левая/правая) или высота (верхняя/нижняя)
    зоны в пикселях (необязательно);
- `widgets` - устаревший формат «1 запись = 1 панель с одной вкладкой»
  (поля `type`/`area`/`tab_with`/`floating`/`size`). Конфиги старого вида
  читаются без правки: записи автоматически превращаются в панели с
  `id = type`;
- `dock_state` - base64-сериализованное состояние раскладки
  (`QMainWindow.saveState`). Записывается приложением автоматически при
  закрытии окна и имеет приоритет над `panels` (раскладка восстанавливается
  из него, если валидна; мусорное значение игнорируется — используется
  раскладка из `panels`);
- `fullscreen_default` - вариант полноэкранного режима для
  `enter_fullscreen`/`toggle_fullscreen`: `clean` («чистый показ»:
  дисплей + оверлей, панели скрыты) или `panels` (панели видимы).
  По умолчанию: `clean`;
- `overlay_visible` - видимость оверлея при старте. По умолчанию: `true`.

Панели управляются меню «Панели» в окне (и контекстным меню по правой
кнопке): у каждой панели - подменю с чекбоксами всех типов виджетов
(отмечен = вкладка в панели; выбор = добавить/снять вкладку) и пунктом
«Убрать панель»; ещё не размещённый тип отображается отдельным чекбоксом
и при выборе создаёт новую панель с одной вкладкой. Состав панелей и их
расположение сохраняются при закрытии окна в `dock_state` (и запись
`panels` обновляется) и восстанавливаются при следующем запуске.

Действия горячих клавиш: `enter_fullscreen_clean`, `enter_fullscreen_panels`
(см. `shortcuts`) и `toggle_overlay` (скрыть/показать оверлей; состояние
сохраняется в `overlay_visible`).

Формы (`slide_metadata_form` и будущие) размещаются как обычные панели;
форма, не помещённая ни в панель, ни в оверлей, открывается модально
(см. [виджеты](#виджеты-подробности)).

### `display`

Необязательная секция настройки масштабирования изображения при отображении слайда.

```json
{
  "display": {
    "scale_mode": "fit",
    "background_color": "#000000",
    "blur_radius": 30.0
  }
}
```

Поля:

- `scale_mode` - стратегия масштабирования. Доступные значения:

| Значение | Описание |
|---|---|
| `fit` | вписывание в дисплей с сохранением пропорций (весь слайд виден, возможны поля). Режим по умолчанию. |
| `stretch` | растягивание на весь дисплей без сохранения пропорций |
| `fill` | заполнение дисплея с сохранением пропорций (лишнее обрезается за краем) |
| `fit_width` | масштаб по ширине дисплея без искажения (избыток по высоте уходит за край) |
| `fit_height` | масштаб по высоте дисплея без искажения (избыток по ширине уходит за край) |
| `fit_color_bg` | вписывание с сохранением пропорций, оставшиеся пустыми поля заполняются цветом `background_color` |
| `fit_blur_bg` | вписывание с сохранением пропорций, поля заполняются увеличенной расфокусированной копией изображения (масштаб по ширине или высоте - смотря что покрывает дисплей по пропорциям) |
| `fit_blur_mirror_bg` | как `fit_blur_bg`, фоновая копия дополнительно отражена по недостающей оси |
| `fit_blur_gradient_bg` | как `fit_blur_bg`, размытие визуально усиливается к краям кадра |
| `original_size` | без масштабирования (1:1) |
| `ken_burns` | вписывание с медленным дрейфом/зумом (Ken Burns) |

- `background_color` - цвет заполнения пустых полей для режима `fit_color_bg` (строка, например `"#101010"`). По умолчанию: `"#000000"`.
- `blur_radius` - радиус расфокусировки фоновой копии для режимов `fit_blur_*`. По умолчанию: `30.0`.

Некорректное значение `scale_mode` отклоняется при загрузке конфига. Секция опциональна: без неё используется режим `fit` с чёрным фоном.

### `overlay`

Оверлей - полупрозрачное информационное наложение поверх слайда. Состоит из двух частей: `layout` (раскладка областей) и `widgets` (виджеты, размещаемые по областям).

#### `layout`

Раскладка описывает структуру областей, по которым раскладываются виджеты. Поддерживаются три типа раскладок:

- `grid` - сетка;
- `vbox` - вертикальный бокс;
- `hbox` - горизонтальный бокс.

Общее необязательное поле для всех типов:
- `debug` - логическое значение; при `true` включает отладочный режим отображения областей.

##### Раскладка `grid`

```json
{
  "layout": {
    "type": "grid",
    "rows": [ { "row": 0, "stretch_factor": 1 } ],
    "columns": [ { "column": 0, "stretch_factor": 1 } ],
    "areas": [
      { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } }
    ]
  }
}
```

Поля:
- `rows` - массив строк сетки. Каждая строка: `row` - индекс строки, `stretch_factor` - коэффициент растяжения (насколько строка занята по вертикали относительно других).
- `columns` - массив колонок сетки. Каждая колонка: `column` - индекс колонки, `stretch_factor` - коэффициент растяжения.
- `areas` - массив областей. Каждая область: `name` - уникальное имя области (на него ссылаются виджеты), `row`/`column` - позиция области, `layout` - вложенная раскладка области (например `hbox` или `vbox` для выравнивания содержимого внутри области).

##### Раскладки `vbox` и `hbox`

```json
{
  "layout": {
    "type": "vbox",
    "nested": { "alignment": ["top", "right"] }
  }
}
```

Поля:
- `direction` - направление укладки. Для `vbox`: `top_to_bottom` (по умолчанию) или `bottom_to_top`. Для `hbox`: `left_to_right` (по умолчанию) или `right_to_left`.
- `alignment` - выравнивание содержимого внутри раскладки. Список значений: `leading`, `left`, `right`, `trailing`, `h_center`, `justify`, `absolute`, `horizontal_mask`, `top`, `bottom`, `v_center`, `center`, `baseline`, `vertical_mask`. Можно комбинировать горизонтальное и вертикальное значение, например `["center", "top"]`.
- `areas` - массив вложенных областей (аналогично `areas` у `grid`, но без полей `row`/`column`).
- `nested` - настройки укладки вложенных областей: `alignment` - выравнивание вложенных областей/виджетов.

#### `widgets`

Виджеты размещаются в областях, заданных в `layout`. Каждый виджет состоит из полей:

- `type` - тип виджета;
- `area` - имя области, в которую помещается виджет (см. `layout.areas[].name`);
- `styles` - стили виджета (необязательно): `background` - цвет фона в виде строки (например `"white"`);
- `sizing` - политика размера (необязательно): `horizontal` и/или `vertical`. Доступные значения: `fixed`, `minimum`, `maximum`, `preferred`, `expanding`, `minimum_expanding`, `ignored`.

Пример раскладки из конфигурации по умолчанию (сетка 3×3 с растяжением центральной строки/колонки) — так области распределяются по экрану поверх слайда:

```mermaid
block-beta
    columns 3
    a["top-left\nbeat_info"] m["middle-top"] b["top-right\nbpm_info"]
    c["middle-left"] M["middle-middle\n(слайд)"] d["middle-right"]
    e["bottom-left"] f["middle-bottom"] g["bottom-right\nslides_stream_info"]

    classDef info fill:#1f6feb,color:#fff
    classDef mid fill:#30363d,color:#8b949e
    class a,b,g info
    class M mid
```

Виджеты `beat_info`, `bpm_info`, `slides_stream_info` показывают живые
данные (бит, темп, прогресс очереди); `spacer` заполняет остаток области.

Доступные типы виджетов:

| Тип | Что показывает | Источник данных |
|---|---|---|
| `spacer` | ничего — пустой заполнитель | — |
| `beat_info` | прогресс бита, имя паттерна, доля, акцент, история акцентов | `beats_stream` |
| `bpm_info` | текущее значение BPM | `beats_stream_control` |
| `slides_stream_info` | прогресс слайдстрима (текущий слайд / всего) | `slides_stream_control` |
| `waveform_info` | осциллограмма захваченного аудио | `audio_control` (линк с `audio_stream`) |
| `slide_metadata_form` | форма метаданных слайда (теги, оценка) — панель/оверлей/модально | метаданные текущего слайда (`metadata_control`) |

`styles` и `sizing` применимы к любому типу; других индивидуальных полей
у виджетов нет — вся настройка сводится к выбору `area` и опциональным
стилям/политике размера.

### Виджеты: подробности

#### `spacer`

Пустой прозрачный виджет-заполнитель с расширяющей политикой размера
(`expanding/expanding`). Полезен как распорка: резервирует часть области,
чтобы соседний виджет прижался к нужному краю (в связке с `alignment`
вложенной раскладки области).

#### `beat_info`

Информационная панель текущего бита: прогресс бита, имя паттерна, доля
такта (`1/4`, `2/4`, ...), акцент и история последних акцентов. Данные
приходят по каналу `beats_stream` — виджет жив, если в конфиге есть линк
`beats_stream` → `ui_main` (источник — `beats_stream_timeline` или
`audio_stream`). Без потока битов показывает нули/пустую историю.

#### `bpm_info`

Текущее значение BPM. Обновляется из состояния канала
`beats_stream_control`: значение темпа таймлайна (в том числе
подстроенное `follow_bpm` у `beats_stream_timeline`). Требует линка
`beats_stream_control` → `ui_main`.

#### `slides_stream_info`

Прогресс слайдстрима: номер текущего слайда и общее количество в
плейлисте. Обновляется из состояния канала `slides_stream_control`
(линк `slides_stream_control` → `ui_main` обязателен). До загрузки
слайдов показывает нули.

#### `waveform_info`

Осциллограмма аудиопотока компонента `audio_stream`: скользящая история
огибающей входного сигнала (~6 секунд, задержка меньше 0.1 с), вертикальная
шкала `[-1..1]`, вспышка маркера по последнему биту; при перегрузке
(|амплитуда| > 0.95) линия становится красной. Требует:
1. линка `audio_control`: `ui_main` (источник) → `audio_stream` (приёмник);
2. виджета `waveform_info` в `ui_main` — при его наличии UI сам включает
   передачу огибающей на стороне аудио-компонента;
3. запущенного захвата (Space): до старта и после остановки волна пустая;
   при полной тишине в системе — плоская линия (PipeWire приостанавливает
   пустой sink). Конфигурация захвата (`source`, `device`) — в разделе
   [audio_stream](../../audio_stream/index-ru.md).

```json
{
  "widgets": [
    { "type": "beat_info", "area": "top-left" },
    {
      "type": "bpm_info",
      "area": "top-right",
      "styles": { "background": "white" },
      "sizing": { "horizontal": "maximum", "vertical": "maximum" }
    }
  ]
}
```

#### `slide_metadata_form`

Форма редактирования метаданных текущего слайда: строка тегов
(разделители — пробел/запятая) и оценка 1–10 (пустое значение «—»
не меняет оценку). Кнопка «Сохранить» отправляет метаданные по каналу
`metadata_control` (требуется линк `metadata_control` → `ui_main`).

Место показа определяется конфигом:

- вкладка `slide_metadata_form` в панели (`docks.panels[*].tabs`) — форма живёт в dock-панели (рекомендуется);
- запись в `overlay.widgets` — форма в секции оверлея;
- нет записей — по действию `show_tags_dialog` открывается модальный
  диалог, как раньше (панель, если размещена, подавляет модальный вызов).

Форма автоматически отражает метаданные текущего слайда при его смене.

```json
{
  "widgets": [
    { "type": "slide_metadata_form", "area": "top-left" }
  ]
}
```

### `shortcuts`

Массив горячих клавиш. Каждый элемент - объект:

- `trigger` - клавиша или комбинация в формате `QKeySequence` (например `"Ctrl+F"`, `"Right"`), либо стандартная клавиша вида `"StandardKey.Cancel"`;
- `action` - имя встроенного действия, либо
- `script` - путь к Python-скрипту, выполняемому при нажатии.

Доступные действия (`action`):

| Действие | Описание |
|---|---|
| `toggle_fullscreen` | переключить полноэкранный режим |
| `enter_fullscreen` | развернуть окно на весь экран (вариант из `docks.fullscreen_default`) |
| `enter_fullscreen_clean` | полный экран «чистый показ»: дисплей + оверлей, панели скрыты |
| `enter_fullscreen_panels` | полный экран «с панелями»: dock-панели видимы |
| `toggle_overlay` | показать/скрыть оверлей над дисплеем |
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

В контексте скриптов доступны функции: `log`, `display_next_slide`, `display_previous_slide`, `reset_beat_progress`, `reset_pattern_progress`, `next_beat`, `prev_beat`, `next_pattern`, `prev_pattern`, `get_status`.

Скрипты выполняются в песочнице: доступны только функции контекста и переменные с префиксом `var_`; f-строки, доступ к атрибутам и имена вне контекста запрещены. Действие (`action`) резолвится только среди методов окна из белого списка — имя вне списка логируется как warning и шорткат пропускается.

См. также [Клавиши быстрого доступа](../../../../hotkeys/index-ru.md).

## Пример конфигурации:

```json
{
  "type": "ui_main",
  "name": "main-ui",
  "main_window": {
    "shortcuts": [
      { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
      { "trigger": "StandardKey.Cancel", "action": "cancel_action" },
      { "trigger": "Right", "action": "display_next_slide" },
      { "trigger": "Left", "action": "display_previous_slide" },
      { "trigger": "T", "action": "show_tags_dialog" },
      { "trigger": "V", "action": "vote_slide" },
      { "trigger": "B", "action": "tap_tempo" },
      { "trigger": "R", "action": "reset_tap_tempo" },
      { "trigger": "Space", "action": "toggle_pause" },
      { "trigger": ".", "script": "<path-to-script>/next_slide.script.py" },
      { "trigger": ",", "script": "<path-to-script>/prev_slide.script.py" }
    ],
    "overlay": {
      "layout": {
        "type": "grid",
        "rows": [
          { "row": 0, "stretch_factor": 1 },
          { "row": 1, "stretch_factor": 3 },
          { "row": 2, "stretch_factor": 1 }
        ],
        "columns": [
          { "column": 0, "stretch_factor": 1 },
          { "column": 1, "stretch_factor": 3 },
          { "column": 2, "stretch_factor": 1 }
        ],
        "areas": [
          { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } },
          { "name": "top-right", "row": 0, "column": 2, "layout": { "type": "vbox", "nested": { "alignment": ["top", "right"] } } },
          { "name": "bottom-right", "row": 2, "column": 2, "layout": { "type": "vbox", "nested": { "alignment": ["bottom", "right"] } } },
          { "name": "bottom-left", "row": 2, "column": 0, "layout": { "type": "vbox" } },
          { "name": "middle-middle", "row": 1, "column": 1 },
          { "name": "middle-top", "row": 0, "column": 1 },
          { "name": "middle-right", "row": 1, "column": 2 },
          { "name": "middle-bottom", "row": 2, "column": 1 },
          { "name": "middle-left", "row": 1, "column": 0 }
        ]
      },
      "widgets": [
        { "type": "beat_info", "area": "top-left" },
        { "type": "spacer", "area": "top-left" },
        {
          "type": "bpm_info",
          "area": "top-right",
          "styles": { "background": "white" },
          "sizing": { "horizontal": "maximum", "vertical": "maximum" }
        },
        { "type": "spacer", "area": "bottom-right" },
        {
          "type": "slides_stream_info",
          "area": "bottom-right",
          "styles": { "background": "white" },
          "sizing": { "horizontal": "maximum", "vertical": "maximum" }
        }
      ]
    }
  }
}
```