[Select Language](index.md)
[Разработка](../index-ru.md) >
[Архитектура](index-ru.md)


# Архитектура

Приложение построено на **компонентно-канальной** архитектуре: **`Host`** собирает из конфигурации компоненты и соединяет их сигнальными каналами (линками), не имея прямых ссылок между компонентами.

## Сборка системы

```mermaid
flowchart TB
    CFG["showtime-config.json"]
    ARGS["аргументы командной строки"]

    H["Host<br/>(QObject, core-host)"]
    A["QCoreApplication"] 

    CFG -->|parse| CD["Config<br/>ConfigDataSchema"]
    ARGS --> CD

    CD --> H
    A --> H

    H -->|ленивое свойство| COM[Components]
    H -->|ленивое свойство| LNK[Linker]
    H -->|ленивое свойство| HCH[HostChannel]

    COM -->|создаёт по типу| C1["Компонент A<br/>(напр. slides_stream)"]
    COM -->|создаёт по типу| C2["Компонент B<br/>(напр. ui_main)"]

    LNK -->|на каждую связь| L1["Link(protocol, source, target)"]
    LNK -->|protocol_to_channels_map| CH["LinkChannel<br/>(напр. SlidesStreamControlChannel)"]

    CH -.->|connect_components| C1
    CH -.->|connect_components| C2
    HCH -.->|сигналы в связь| C1
    HCH -.->|сигналы в связь| C2
```

Ключевые элементы:

- **`Host`** — точка входа приложения; держит `Config`, `Components` (реестр компонентов), `Linker` (построитель линков) и общий `HostChannel`.
- **`Components`** — создаёт компоненты по `config.components` (тип → класс через единый реестр `component/registry.py`), разрешает имена.
- **`Linker`** — по `config.connections` разворачивает картезианское произведение `protocols × sources × targets` в объекты `Link`; для каждого протокола создаёт канал-линк (`protocol_to_channels_map`) и связывает через `connect_components(source, target)`.
- **`BaseChannel`** — канал-линк между двумя компонентами одного протокола. Декларирует `signal_decl` (имя сигнала + направление `SOURCE_TO_TARGET` / `TARGET_TO_SOURCE`); по нему автоматически строит симметричные соединения в `_connect_peer`.
- **`HostChannel`** — особый служебный протокол `host`: хост уведомляет компоненты о готовности (`signal_connected`), компоненты могут запросить выход (`signal_exit`).

## Жизненный цикл запуска

```mermaid
sequenceDiagram
    participant APP as App
    participant H as Host
    participant L as Linker
    participant C as Components
    participant CH as LinkChannel
    participant P as Component
    participant HCH as HostChannel

    APP->>H: Host(config, app)
    APP->>H: run()
    H->>L: linker.linking()
    L->>C: перебрать components
    L->>CH: protocolChannelMap[protocol] (parent=host)
    CH->>P: connect_components(source, target)
    Note over CH,P: source.connect_channel(SOURCE),<br/>target.connect_channel(TARGET)
    H->>HCH: host_channel.signal_connected.emit()
    HCH-->>P: on_signal_host_connected
    P-->>P: стартовые запросы (get_state и т. п.)
```

## Направления сигналов

Для каналов `_control` (управляющих) действует конвенция: **`source` — источник контроля, `target` — объект контроля**.

Например, для `slides_stream_control`:

```mermaid
flowchart LR
    UI["UI (source)"] -->|signal_get_state, signal_action| CTRL["link-канал slides_stream_control"] -->|те же сигналы| SLS["слайдстрим (target)"]
    SLS -->|signal_state| CTRL -->|signal_state| UI
```

Противоположный случай — протокол `slides_source`: компонент-**приёмник** (слайдстрим) запрашивает данные у компонента-**источника** (папка на диске). Поэтому запросы (`signal_get_state`, `signal_get_slides`) объявлены `TARGET_TO_SOURCE`, а ответы (`signal_state`, `signal_slides`) — `SOURCE_TO_TARGET`. См. `channel/base.py` (в репозитории: `src/app/lib/channel/base.py`) и таблицу направлений в [`docs/usage/configuration/index-ru.md`](../../usage/configuration/index-ru.md).

## Строгая линковка (ExceptionUnknownChannel)

`connect_channel(role, channel)` каждого компонента диспетчеризует канал по фактическому типу. Канал неподдерживаемого протокола — ошибка: компонент бросает `ExceptionUnknownChannel` (`channel/base.py`). Раньше цепочка `isinstance/elif` без `else` молча «подключала» такой канал — линк получал статус `CONNECTED`, но ни один сигнал не доставлялся.

Контракт иерархии:

- `BaseComponent.connect_channel` обрабатывает только `HostChannel` и возвращает `bool` (обработан ли канал);
- подкласс разбирает **свои** каналы первым и вызывает `super()` только для несовпадающих;
- `else: raise ExceptionUnknownChannel` ставится в классах, чей набор каналов не расширяется подклассами.

## Песочница скриптов (ast_guard)

Пользовательские скрипты (хуки слайдстрима, шорткаты) компилируются через `app/lib/expressions/ast_guard.py`: **белый список узлов AST** до `compile()`.

Запрещено:

- доступ к атрибутам (`x.y`, `().__class__` — главный путь обхода eval-песочницы);
- `import` / `import from`, f-строки, `try`/`with`/`yield`;
- вызовы `eval`, `exec`, `compile`, `globals`, `getattr`, `__import__` по имени;
- любые имена вне контекста исполнения (собственные переменные — только с префиксом `var_`).

Скрипт проверяется в конструкторе `Script`/`Expression` — опасный код падает при загрузке конфига, а не в Qt-слоте во время исполнения.

## Конверт сообщения и метрики каналов

Каждое сообщение по каналу несёт конверт `MessageEnvelope` (`app/lib/dto/connection/envelope.py`):
payload и метки монотонного времени процесса (`time.monotonic_ns()` — у
`QElapsedTimer` свой якорь у каждого объекта, показания разных якорей
сравнивать нельзя).

- `t_created_ns` — момент рождения события; ставит компонент, знающий, когда
  событие произошло (хук, декод, вычисление бита).
- `t_sent_ns` — момент отправки; ставит единственная воронка
  `BaseComponent.send`, а не вызывающий код (иначе часть каналов осталась бы
  без метки).
- `t_due_ns` — срок события у получателя; несут только timing-протоколы, в
  control/status-каналах его нет.

Конверт ходит только по каналам-линкам. На границе «линк → канал
компонента» стоит трамплин `BaseChannel._make_delivery`: он разворачивает
конверт, поэтому слоты компонентов получают ровно тот payload, что и раньше
(подписи `signal.connect(self.on_...)` не менялись). Сигналы без полезной
нагрузки (`signal_get_state`, `signal_get_slides`, `signal_exit`,
`signal_connected`) объявлены `SignalDecl(..., payload=False)`: конверта у
них нет — датировать нечего.

Поле `SignalDecl.payload_type` объявляет тип payload (`float`, `Status`,
`Beat`…): Qt его не проверяет, потому что сигнал объявлен `Signal(object)`.
Тип сверяет контрактный тест (`tests/test_channels_decl.py`): он объявлен у
каждого payload-сигнала и совпадает с тем объектом, который реально отдаёт
получателю трамплин доставки на сквозной связке «источник → линк → приёмник».

Метрики (`app/lib/channel/metrics.py`) собираются по паре (протокол, сигнал)
и являются диагностикой, а не контрактом поведения:

| метрика | формула | что показывает |
|---|---|---|
| age | `t_sent − t_created` | сколько источник думал до отправки |
| queue | `t_slot − t_sent` | ожидание в очереди (только на переходе потоков) |
| handler | `t_done − t_slot` | длительность обработчика (только прямая доставка) |
| sent / received | счётчики | `sent_without_receipt` вскрывает emit из TARGET-стороны |
| due / late | `t_slot − t_due` | политика просрочки timing-событий: сколько доставок несли срок, сколько опоздало и насколько |

Опоздание снимается на границе линка по `t_due_ns` конверта (колонки
`due_count`, `late`, `late_p95_ms`, `late_max_ms`): `beats_stream`
пропускает опоздавшие биты, `slides_stream` показывает слайд сразу и
оставляет опоздание только числом. Дальше срока живут два потребителя —
слайды получают его в конверте и в payload (`SlidesStreamPredictionData`),
таймлайн — по сетке `BeatClock`.

Внутри одного потока Qt соединяет сигнал со слотом прямым вызовом —
очереди нет, и `queue` там ноль; реальная очередь только на переходе
worker → GUI. При queued-доставке `handler` не меряется: emit возвращается
сразу, работа идёт позже.

Выгрузка — действие `dump_channel_metrics` (шорткат в конфиге): CSV
пишется в системный каталог временных файлов, путь пишется в лог уровня
info. Гистограммы фиксированные (границы корзин), перцентили приближённые —
верхняя граница корзины; список значений не хранится, чтобы метрики сами не
стали утечкой на горячем пути.

## Потоковая модель (threading)

Долгое время всё приложение жило в одном Qt-потоке; точки выноса работы
из UI-потока появились начиная с асинхронной загрузки слайдов и
собираются вокруг переиспользуемой утилиты `app/lib/util/async_task.py`.

- **`AsyncTask`** — один вынос вызова в `QThreadPool` (глобальный пул).
  Результат или исключение доставляется в GUI-поток через queued-сигнал
  (`_TaskSignals.done/failed`), независимо от того, где создан
  подписчик. Канал-архитектура не затрагивается.
- **`TickScheduler`** (`beats_stream/timeline/tick_scheduler.py`) —
  чисто питоновский планировщик без Qt: QTimer тикает с интервалом
  `tick_delta`, а число исполняемых тиков считается от монотонных
  миллисекунд `QElapsedTimer` (`advance(now_ms)`). Отставание обработки
  (latency) догоняется пачкой до 4 интервалов; зазор больше —
  ресинхронизация одним тиком без лавины битов.

```mermaid
flowchart LR
    subgraph GUI["GUI-поток"]
        T["QTimer (PreciseTimer)"] -->|"timeout → tick()"| SCH["TickScheduler.advance(elapsed_ms)"]
        SCH -->|"0..N тиков"| TL["Timeline.tick() → Beat"]
        TL -->|send signal_beat| CH

        subgraph DISP["ui_main Display"]
            DC["SlidePixmapCache.get(path)"]
            HIT{в кеше?}
            SHOW["_display_pixmap(pixmap)"]
            DC --> HIT
            HIT -->|да| SHOW
        end
    end

    subgraph POOL["QThreadPool (worker'ы)"]
        W1["AsyncTask: QImage(path)"]
        W2["AsyncTask: get_files() + Slide(...)"]
    end

    CH["beats_stream-канал"] --> SLS["slides_stream"]
    SLS -->|signal_slide| DC
    SLS -.->|signal_prediction: кандидаты| PREP["SlidePixmapCache.prepare()"]

    HIT -->|нет| W1
    W1 -->|"queued-сигнал: QImage"| DC
    PREP --> W1

    SLS -->|get_slides| SRC["slides_source_folder"]
    SRC --- W2
    W2 -->|"queued-сигнал: список слайдов"| SLS
```

Правила:

- QPixmap создаётся **только** в GUI-потоке (`QPixmap.fromImage` в
  `SlidePixmapCache._store`); в worker'е допустим `QImage`.
- Всё, что приходит из worker'а, доставляется queued-сигналом —
  подписчики не знают о потоках.
- Устаревшие ответы дропаются generation-счётчиком (см.
  `SlidePixmapCache`, `FolderSlidesSourceComponent`): пока грузился
  слайд A, запрос B отменяет колбэк A.

## Показ слайда: от бита до пикселей

```mermaid
sequenceDiagram
    participant TL as Timeline (GUI)
    participant SS as slides_stream
    participant UI as ui_main / Display
    participant PC as SlidePixmapCache
    participant WP as QThreadPool

    TL->>SS: signal_beat
    SS->>UI: signal_slide (текущий слайд)
    SS->>UI: signal_prediction (кандидаты)
    UI->>PC: get(path, on_ready)
    alt hit
        PC-->>UI: pixmap → показ немедленно
    else miss
        PC->>WP: AsyncTask(QImage(path))
        WP-->>PC: queued: QImage
        PC->>PC: QPixmap.fromImage (GUI), LRU-store
        PC-->>UI: on_ready(pixmap) → показ
    end
    UI->>PC: prepare(кандидаты) — пре-декод в фоне
```

## Рендерер кадра: raster, GL выключен

Кадр дисплея рисует растровый вьюпорт `QGraphicsView`. GL-вьюпорт
(`setViewport(QOpenGLWidget())`) и отдельный GL-слой отклонены замерами в
живой сессии (Wayland, окно 5120x1354, таймлайн 120 BPM, замер пауз
GUI-потока; 8 с на вариант):

| вариант                                   | p95 паузы | пауз >100 мс |
|-------------------------------------------|-----------|--------------|
| raster `fit_blur_bg` (по умолчанию)       | 24 мс     | 1–3          |
| raster + `DeviceCoordinateCache`          | 29 мс     | 1            |
| GL-вьюпорт                                | 122 мс    | 15–17        |
| GL-вьюпорт без opacity-эффекта оверлея    | 122 мс    | 16           |
| GL-вьюпорт, режим `fit` без blur          | 100 мс    | 10           |
| отдельный `QOpenGLWidget` с 4K-текстурой  | 45 мс     | 4            |

Причина: `QGraphicsView` + `QOpenGLWidget` не переносит рисование сцены на
GPU — Qt рендерит сцену растром в FBO и каждый кадр загружает кадр
5120x1354 текстурой. Цена не зависит ни от blur-фона, ни от
`QGraphicsOpacityEffect` оверлея, поэтому снятие эффекта не помогает. Даже
«чистый» GL-виджет с уже загруженной 4K-текстурой на этой машине
(Intel UHD 630, Mesa 26.0, GL 4.6 — контекст аппаратный, не llvmpipe) даёт
p95 45 мс, то есть хуже raster.

Следствия для реализации:

- `QGraphicsView.setViewport(QOpenGLWidget())` в живом приложении не
  включать; raster — единственный путь.
- Пересборка сцены (`scene.clear()` + новые items) стоит 0.2 мс на смену
  слайда, поэтому переиспользование `QGraphicsPixmapItem` выигрыша не даёт.
- Основная оставшаяся цена смены слайда — подготовка размытого фона
  (~23 мс медиана на 5120x1354) в GUI-потоке; её можно снять только
  переносом расчёта blur вне GUI-потока (кандидат, не реализовано).

## Внутреннее устройство ui_main

- `MainWindow` владеет состоянием окна (отображение, статус, метаданные слайда — единственный источник); `MainUIComponent` читает/пишет метаданные напрямую через окно, без дублирующего хранилища.
- Диалоги тегов и оценки, подсказки тегов и геометрия диалогов вынесены в `TagsController` (`tags_controller.py`); чистая логика подсказок — Qt-free `TagsSuggestionsStore` (`tags/suggestions.py`).
- Dock-панели (меню «Панели» и «Окна», раскладка `dock_state`, пресеты, макро-операции) обслуживает `DockLayoutController` (`dock_layout_controller.py`); окно держит его и делегирует публичные действия, DTO конфига и словарь панелей остаются у окна.
- Построение оверлея из конфига — `OverlayFactory`, горячие клавиши — `ShortcutEngine` с белым списком `ALLOWED_ACTIONS`: `action` из конфига резолвится через `getattr` только среди разрешённых методов окна, имя вне списка — warning и пропуск.

## Дизайн-система и темы

Подробно — [`docs/dev/design/README.md`](../design/README.md). Архитектурно:

```mermaid
flowchart LR
    TJ["tokens.json<br/>(источник истины)"] -->|scripts/gen_qss.py| Q["showtime.qss (dark)<br/>showtime-light.qss (light)"]
    Q --> TH["theme.load_theme(app, theme)"]
    TH -->|"Fusion + QPalette + статический QSS (один раз на старте)"| APP["QApplication"]
    TH -->|set_theme| TK["tokens.py: color(path)"]
    TK --> P["paint-код (node, edge, minimap,<br/>script_editor, оверлеи)"]
```

- Вся стилизация — один статический QSS на приложение (никаких
  `setStyleSheet` на виджет/кадр: перекраска = re-parse + full repaint).
  Динамические цвета рантайм-оверлея — через QPalette.
- Выбор темы — `editor.theme` конфига (`dark` дефолт | `light`), применяется
  при старте редактора; переключения в рантайме нет.
- Цвета из кода — только через `app/ui/tokens.py`; хардкод `QColor` в
  виджетах запрещён. Paint-код читает токены при отрисовке, поэтому
  перекрашивается сменой активной темы.
- Оба QSS идут в PyInstaller-бинарь (`--add-data`, `scripts/build.py`).

## Редактор hook-скриптов (config editor)

Скрипты хуков (слайдстрим, источники слайдов) редактируются визуально —
подробно в [`docs/usage/config-editor/index-ru.md`](../../usage/config-editor/index-ru.md).
Архитектурно (`app/lib/component/ui/config_editor/`):

- `script_editor.py` — `ScriptEditorWidget`: QPlainTextEdit с номерами строк,
  pygments-подсветкой (`QSyntaxHighlighter`, один проход `lex()` на блок),
  автодополнением (`QCompleter` по белым спискам песочницы) и live-валидацией
  (debounce 300 мс → `ast.parse` + `validate_script_ast`; ошибка — красная
  волнистая `ExtraSelection` на строке).
- `script_completion.py` / `script_validation.py` — Qt-free ядра (тестируются
  без Qt): префикс слова + фильтрация кандидатов; синтаксис + AST-гард.
- `script_edit_dialog.py` — диалог одного hook-значения: inline-скрипт или
  путь `.py` (распознавание по суффиксу — то же правило, что в
  `Script.__init__`); невалидный inline блокирует accept и не возвращается
  из `collect()`.
- `script_context_names.py` — белые имена контекста по типу компонента
  (тест сверяет их с реальными ключами `_build_static_context` API — защита
  от расползания).
- `hooks_editor.py` — таблица «событие → скрипт»; `has_script_error()`
  блокирует accept диалога компонента при невалидном inline-скрипте.

## audio_stream: второй источник битов

Компонент `audio_stream` (`app/lib/component/audio_stream/`) — второй источник
для протокола `BEATS_STREAM`: доли берутся из аудио (захват + aubio-анализ),
потребители (слайдстрим, UI) не меняются.

```mermaid
flowchart LR
    subgraph WORKER["QThread (worker)"]
        SRC["AudioSource<br/>(synth | PulseAudio monitor)"] -->|float32 чанки| BA["BeatAnalyzer<br/>(aubio tempo + онсеты,<br/>медиана BPM, акценты)"]
    end
    subgraph GUI["GUI-поток"]
        CMP["AudioStreamComponent"] -->|signal_beat| BSC["BeatsStreamChannel"]
        CMP -->|signal_beat: BeatTiming| ALC["AudioClockChannel"]
        CMP -->|signal_bpm_detected,<br/>signal_status_updated| ACC["AudioControlChannel"]
        UI["ui_main (control)"] -->|action, set_source,<br/>set_sensitivity| ACC
    end
    BSC --> SLS["slides_stream<br/>(без изменений)"]
    BSC --> MON["monitor_logger"]
    ALC --> TL["beats_stream_timeline"]
    BA -->|queued: beat_detected| CMP
```

- **Захват** — `AudioSource` (интерфейс per-platform): `SynthAudioSource`
  (синтетический клик-трек, тесты/CI), `PulseAudioMonitorSource`
  (Linux, `parec`); WASAPI loopback (Windows) — следующий шаг.
- **Анализ** — `BeatAnalyzer`: aubio.tempo (биты) + aubio.onset (онset-энергия);
  постобработка — медиана BPM по окну оценок, акцент относительно
  скользящего максимума (сильная доля ≈ 1.0).
- **Поток** — захват и анализ в QThread (`AnalysisWorker`), в GUI-поток
  доставляются только готовые решения «бит» (queued-сигнал).
- **Каналы** — `BEATS_STREAM` (биты, общий) + `AUDIO_CONTROL`
  (start/stop, выбор источника, чувствительность; наружу — измеренный BPM
  для UI и огибающая) + `AUDIO_CLOCK` (измеренные биты для таймлайна:
  время удара, BPM, акцент). В `beats_stream_control` BPM НЕ уходит: там
  audio — приёмник, а таймлайн — тоже приёмник того же протокола, поэтому
  линк невозможен по ролям; измерение идёт отдельным однонаправленным
  протоколом. Каждый бит в `beats_stream` несёт `t_ns` — монотонное время
  удара с вычтенной задержкой захвата.
- **Конфиг** — `audio_stream`-схема: `source` (synth|pulse|wasapi), `device`,
  `sample_rate`, `sensitivity`, `synth_bpm`, `latency_msec`,
  `capture_latency_ms` (постоянная «микс → наш чанк», None — дефолт по типу
  источника); `follow_bpm` — зарезервированное поле совместимости.
