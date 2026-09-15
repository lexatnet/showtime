# TODO — план улучшения качества проекта

Выполнено (см. git-историю и docs): приоритеты 2026-09-14 (автоматизация, документация, архитектура),
блок «Производительность горячего пути» (logger-гварды, time-based тик TickScheduler, worker-декод
слайдов + LRU-кеш, предсказание слайда), фича audio_stream (2026-09-15, вкл. follow_bpm и wine-сборку),
редактор hook-скриптов (2026-09-15, все 5 этапов), дизайн-система (2026-09-15: тема/QSS-генератор из
токенов, tokens.py, светлая тема). Детали закрытых работ — в git-истории.

## План продолжения (приоритеты)

1. **Фича: виджет-осциллограмма аудиопотока** (см. раздел ниже) — план готов по этапам, старт не
   согласован. Логичное продолжение audio_stream: наглядный мониторинг захвата и детекции битов.
2. **Дружелюбный UI: dock-панели и movable-тулбары** (см. раздел ниже) — план готов, старт не
   согласован. Можно частично связать с п.1: waveform_info сразу закладывается и как док-панель.
3. **Остатки audio_stream (мелкие):**
   - зафиксировать wine 11 в scripts/setup-wine.sh (скачивание .deb без sudo, dpkg -x в
     префикс-каталог) — воспроизводимость CI; сейчас системный wine остался 9.0;
   - отложено (не планировать без реальной потребности): WASAPI loopback (Windows), тяжёлый
     фоновый анализ темпа (переключение треков с меняющимся BPM).
4. **Микрооптимизации горячего пути** — только после профилирования (cProfile/pyinstrument на
   реальном показе). Реальный выигрыш уже получен time-based тиком и worker-декодом.
5. **Горячая перезагрузка конфига (hot reload)** — план есть (этапы 0–8: ConfigWatcher, безопасная
   загрузка, ConfigDiff, soft apply / relink, --reload), в туду ранее не фиксировался; предлагать
   как отдельную фичу после п.1–2, если актуально.

## Фича: виджет-осциллограмма аудиопотока (мониторинг audio_stream)

Статус: ВЫПОЛНЕНА полностью 2026-09-15 (этапы 1–4).

Цель: в главном окне — виджет-осциллограмма захватываемого аудио
(живая волна + индикация битов/акцентов), для наглядного мониторинга
работы audio_stream (что слышно, ловятся ли биты, уровень сигнала).

Контекст (проверено по коду): анализ идёт в `AnalysisWorker` (QThread,
`audio_stream/analysis_worker.py`) — наружу сейчас только `beat_detected`
(queued, accent/bpm/beat_index); сами PCM-чанки в GUI не попадают.
Канал `AudioControlChannel` (Protocol.AUDIO_CONTROL, `channel/audio_stream_control.py`)
уже связывает UI и audio_stream, но UI-сторона пока не обрабатывает его
(в `ui/main/component.py` нет AudioControlChannel-case в connect_channel —
UI сейчас только SOURCE для этого протокола в перспективе).

Архитектурные решения:
- Данные идут по существующему AUDIO_CONTROL (новый сигнал в канале), НЕ
  новый протокол — потребители подключаются к уже слинкованному каналу.
- Передаём НЕ сырой PCM: worker даунсэмплит чанк в огибающую
  (min/max по бакетам, ~64-128 точек на обновление) — десятки float вместо
  тысяч, queued-сигнал не забивает GUI-поток.
- Виджет рисует по таймеру repaint (или по приходу данных, троттлинг ~30fps),
  цвета — из tokens.py (не QPainter-хардкод), стиль инфо-оверлеев.

### Этап 1. Огибающая и транспорт данных — ВЫПОЛНЕН 2026-09-15
- `audio_stream/waveform.py`: downsample_chunk (abs-max по бакетам, pad до
  buckets, clamp [-1..1]); WAVEFORM_BUCKETS=64.
- `AnalysisWorker`: сигнал waveform_chunk(list[float]), троттлинг
  WAVEFORM_RATE_HZ=30 (time.monotonic между чанками), флаг
  set_waveform_enabled (по умолчанию False — в холостую не эмитит).
- `AudioControlChannel`: signal_waveform (TARGET_TO_SOURCE) + SignalDecl;
  линковка не сломана (тест декларации).
- Приёмка выполнена: 10 тестов test_waveform.py (огибающая: размер/пики/
  clamp/пустой/pad/ошибка; worker: чанки при включении, тишина при
  выключенном, троттлинг <= elapsed*rate+1; канал: направление и наличие).
  Питфолл: chunks() источника бесконечен — в тестах обёртка _LimitedSource
  останавливает поток после N чанков, иначе worker.run() не кончается.
  Гейты: 491 passed, check-quality.sh OK; mypy 14 ошибок — предсуществующие
  (тот же счёт на HEAD).

### (исходный план этапа 1, для истории)
1. Qt-free модуль `audio_stream/waveform.py`: downsample_chunk(samples,
   buckets) -> list[float] (пиковая огибающая min/max или abs-max по
   бакетам), clamp [-1..1]. Юнит-тесты (размер, clamp, пики на кликах).
2. `AnalysisWorker`: сигнал `waveform_chunk(list[float])` — эммит
   downsampl-огибающей, троттлинг (не чаще N Гц, константа); выключение
   эмита, когда потребитель не подключён (флаг set_waveform_enabled, иначе
   лишние queued-события в холостую).
3. Канал `AudioControlChannel`: сигнал `signal_waveform = Signal(object)`
   (list[float], TARGET_TO_SOURCE) + SignalDecl. Схема канала strict —
   новые сигналы не ломают линковку (проверить тестами линковки).
4. Приёмка: юнит-тесты огибающей; тест worker'а (synth-источник →
   waveform-чанки приходят, частота ограничена); критерий — огибающая
   доезжает до GUI-потока при работающем захвате.

### Этап 2. Компонент: проброс огибающей в канал — ВЫПОЛНЕН 2026-09-15
- `AudioStreamComponent`: set_waveform_enabled (хранит флаг, применяет к
  живому worker'у), слот _on_worker_waveform (queued) — send в
  audio_control_channel с guard ExceptionChannelNotReady (UI не подключён —
  чанк молча отбрасывается); start() пробрасывает флаг в новый worker.
- Приёмка выполнена: 4 теста test_waveform_integration.py — END STATE
  (sink на канале линка получил непустые чанки), оба порядка линковки
  (source-first через connect_target_channel / target-first через
  connect_channel), отсутствие чанков при выключенном флаге, остановка
  потока после stop(). Питфоллы: (а) компонент создаётся
  AudioStreamComponent(parent=None, config=config) — без parent QObject.__init__
  падает на ...; (б) в тесте, где линкуется только AUDIO_CONTROL,
  beats_stream-каналы нужно mark_linking_complete() вручную, иначе send битов
  роняет слот (ExceptionChannelNotReady); (в) AUDIO_CONTROL: аудио-компонент —
  TARGET, канал компонента подключается connect_target_channel (не source!).
  Гейты: 495 passed, check-quality.sh OK, mypy 14 — предсуществующие.

### (исходный план этапа 2, для истории)
1. `AudioStreamComponent`: слот `_on_worker_waveform` — отправка через
   send() в audio_control_channel (guard ExceptionChannelNotReady, как у
   signal_bpm_detected); только при активном подписчике — иначе worker
   не эмитит (вкл/выкл через метод компонента, напр. set_waveform_enabled).
2. Стартовая рассылка: после on_signal_host_connected UI шлёт
   get_state → компонент включает передачу огибающей (по аналогии с
   bootstrap-запросами; premature send в connect_channel запрещён).
3. Приёмка: интеграционный тест (Host + synth-источник → UI получает
   waveform-чанки; END STATE — буфер виджета непустой), оба порядка
   линковки.

### Этап 3. Виджет WaveformWidget в главном окне — ВЫПОЛНЕН 2026-09-15
- `ui/main/waveform_info.py`: WaveformInfo (BaseLayoutWidget) — deque-буфер
  ~6с при 30 чанках/с, paintEvent: abs-max огибающая симметрично от середины
  (линия между верхом и низом каждого бакета), mid-шкала border_strong,
  цвет accent_base → danger_base при max|amp|>0.95, маркер бита — полоса
  снизу с альфой по accent; цвета из tokens (bg_surface фон, opacity 0.5).
- Конфиг: enum WAVEFORM_INFO в MainUIWidgetType; ветка в OverlayFactory
  (registry-ключ waveform_info); MainWindow.waveform_info_widget (cast из
  реестра). _validate_ui_widgets не трогался: enum type уже проверяется
  strict-схемой (тест: waveform_info принимается, мусор отклоняется).
- UI-сторона: MainUIComponent.audio_control_channel (ленивый, SOURCE),
  connect_audio_control_channel + case в dispatch-таблице connect_channel;
  on_signal_audio_waveform → window.waveform_info_widget.on_waveform_chunk.
- Стартовое включение: новый сигнал канала signal_set_waveform_enabled(bool)
  (SOURCE_TO_TARGET + SignalDecl + обработчик _on_set_waveform_enabled у
  аудио-компонента); UI в on_signal_host_connected (через
  _request_audio_waveform_if_needed) шлёт True, если виджет в конфиге.
- Приёмка выполнена: 7 тестов test_waveform_info.py (буфер/вытеснение, paint
  пустого/заполненного, перегрузка пиксельно, маркер бита, схема enum
  валиден/мусор отклонён, UI принимает AUDIO_CONTROL как SOURCE и отказывает
  TARGET, сквозной Host-тест: synth → канал → envelope виджета непуст).
  Visual smoke под xvfb → vision: осциллограмма читается (симметричная
  синяя волна на тёмной панели, маркер бита внизу). Гейты: 502 passed,
  check-quality OK, mypy 14 предсуществующих.
- Питфоллы: (1) QGraphicsOpacityEffect гасит widget.render() в QImage — в
  пиксельных тестах эффект снять перед render (и после render пересоздать:
  старый C++ объект эффекта удалён, reuse даёт RuntimeError shiboken);
  (2) QWidget.render(QPainter) требует позиционный targetOffset QPoint(0,0);
  (3) grid-area схема не имеет rowspan/colspan (layout-схемы: rows/columns
  с обязательным stretch_factor); (4) tokens: accent_base/danger_base/
  border_strong — имена через section_key color().

### (исходный план этапа 3, для истории)
1. `ui/main/waveform_info.py`: QWidget, paintEvent рисует кольцевой буфер
   огибающей (deque фиксированной длины, скролл вправо), вертикальная
   шкала, маркер последнего бита (вспышка по accent); цвета из tokens
   (bg_surface фон, accent линия, danger/перегрузка при |x|>0.95).
2. Регистрация в OverlayFactory (registry-ключ "waveform_info") — виджет
   попадает в оверлей через обычный конфиг overlay.widgets (проверить
   _validate_ui_widgets: new widget type в cross-reference валидации);
   также в dock-варианте (после плана dock-панелей) — как обычный
   инфо-виджет.
3. UI-сторона канала: `ui/main/component.py` — connect_channel принимает
   AudioControlChannel (SOURCE), сигнал signal_waveform → окно → виджет
   (аналогично on_signal_beats_stream_*). Запрос get_state в
   on_signal_host_connected.
4. Конфиг: новое значение `WAVEFORM_INFO` в enum `MainUIWidgetType`
   (dto/component/ui/main/config.py:16, marshmallow fields.Enum — старые
   конфиги валидны), ветка в OverlayFactory.create (сейчас 4 ветки
   spacer/beat_info/bpm_info/slides_stream_info), запись в overlay.widgets
   добавляется пользователем в конфиг; приёмка: невалидный type в конфиге
   по-прежнему отклоняется схемой.
5. Приёмка: offscreen-тесты (подача чанков → буфер растёт, старые
   вытесняются; paint не падает на пустом буфере), pixel-проверка через
   viewport().render(QImage), visual smoke под xvfb → vision. Синтетика
   в CI (без реального аудио).

### Этап 4. Документация и финализация — ВЫПОЛНЕН 2026-09-15
- docs/usage/configuration/components/ui/main (ru+en): тип `waveform_info`
  в списке виджетов (назначение, линковка audio_control, замирание при
  паузе/стопе, красная линия при перегрузке).
- check-docs.py OK, audit-en-docs: en-страница ui/main FULL.
- Финальный гейт: 502 passed, mypy 14 (предсуществующие), check-quality OK.
- Критерий закрытия достигнут: Host-тест подтверждает непустую осциллограмму
  на synth-источнике; visual smoke → vision (волна, маркер бита читаются).

### (исходный план этапа 4, для истории)
1. docs/usage/ui/main (ru+en): виджет waveform_info, ключи конфига

## Дружелюбный UI: настраиваемые панели (dock/тулбары с drag-and-drop)

Статус: план составлен 2026-09-15, старт не согласован.

Цель: панели инструментов и информационные/форм-панели можно перетаскивать
мышью, прикреплять к сторонам окна, группировать (вкладки/рядом) и откреплять
в плавающее окно; раскладка сохраняется в конфиг и восстанавливается при
запуске. Очередь: сначала редактор конфига, затем главный экран.

Механизм: нативные Qt — `QDockWidget` (docking/табы/плавающие панели),
`QToolBar` (movable + allowLeft/Right/Bottom areas), сохранение через
`QMainWindow.saveState()/restoreState()` (QByteArray → base64 в конфиг).
Своего drag-and-drop не пишем.

### Этап 1. Редактор конфига: док-панели и movable-тулбар
1. `editor.dock_state` в схеме редактора (`EditorSectionSchema`, validate —
   строка/base64 или None): сохранение через `saveState()`, восстановление
   `restoreState()` после создания всех доков; None = дефолтная раскладка.
   Marshmallow-схема строгая — поле опционально, старые конфиги работают.
2. Тулбар (`editor_window.py:48-69`): `setMovable(True)` +
   `setAllowedAreas` (Top|Bottom|Left|Right), objectName у тулбара
   (обязателен для saveState), опционально вторая панель с «крупными»
   действиями — решить по ходу, тулбары тоже попадают в saveState.
3. Вынести тулбар-строительство в отдельный метод/класс
   (`toolbar.py` в config_editor) — редактор уже 217 строк, не раздувать.
4. Приёмка: Qt-тесты offscreen (тулбар movable, allowedAreas, saveState/
   restoreState roundtrip через окно), визуальный smoke → vision.
   Критерий закрытия: тулбар перетаскивается мышью к сторонам, после
   перезапуска редактора позиция восстанавливается.

### Этап 2. Редактор конфига: док-панель «Редактирование компонента»
1. Переиспользовать декларативные FIELD_SPECS из `component_form.py`:
   выделить Qt-free сборщик полей, чтобы диалог и док-панель строили
   ОДНУ форму (без копии логики; JSON-секция и patterns-редактор — те же
   правила блокировки accept/ошибок).
2. `component_dock.py`: QDockWidget с формой компонента, синхронизация с
   выделенным узлом сцены (сигнал selection_changed из EditorScene —
   проверить, есть ли; иначе добавить). Изменения применяются к модели
   по кнопке «Применить» (не на каждый keystroke), rebuild сцены.
   Модальный диалог остаётся как альтернатива (двойной клик/меню узла).
3. Dock-панель добавляется в окно, участвует в saveState (objectName).
4. Приёмка: тесты (форма в доке строится по FIELD_SPECS, apply → модель
   изменилась, невалидные данные не применяются); visual smoke → vision.
   Критерий закрытия: панель прикрепляется к сторонам, склеивается с
   другими доками, открепляется в плавающее окно; правки через панель
   попадают в сцену и в сохранённый конфиг.

### Этап 3. Главный экран: инфо-панели как доки
1. Сейчас инфо-виджеты (beat_info, bpm_info, slides_stream_info) рендерятся
   в оверлее поверх Display (QStackedLayout + OverlayFactory, конфиг-раскладка
   через AreasLayout). Сохранить этот режим как дефолт; добавить
   опциональный режим `main_ui.dock_mode` (bool/enum в схеме ui/main):
   те же виджеты упаковываются в QDockWidget-ы вокруг Display.
2. Виджеты переиспользуются как есть (BeatInfo/BpmInfo/SlidesStreamInfo —
   готовые QWidget); registry OverlayFactory не трогаем, в dock-режиме
   MainWindow собирает доки напрямую. Проброс состояний
   (on_beat/on_bpm_updated/...) не меняется.
3. Сохранение раскладки: `main_ui.dock_state` (base64, как в редакторе).
4. Приёмка: schema-тесты (режим опционален, дефолт = старое поведение),
   offscreen-тесты (в dock-режиме доки существуют, виджеты получают
   состояния), visual smoke под xvfb → vision.
   Критерий закрытия: пользователь может вытащить BPM/beat-панель к любой
   стороне или в плавающее окно, раскладка переживает перезапуск; старые
   конфиги работают как раньше.

### Этап 4. Документация и финализация
1. docs/usage/config-editor (ru+en): раздел про панели и dock_state;
   docs/usage/ui/main (ru+en): dock-режим, ключ конфига.
2. check-docs.py, полный гейт (pytest/mypy/pylint E/W), скриншоты в доках
   по необходимости.
Критерий закрытия: гейты чисто, документация описывает новые ключи конфига.

## Известные устаревшие пункты (старый TODO, проверять при воспроизведении)
- сделать зеркало на github для того чтобы хостить сгенерированную документацию
- прикрепить ранер для gitflic
- Несколько листов слайдов в слайдстриме (сортировка по тегам + хуки).
- Добавление метаданных слайда для выбранного слайдстрима.
- Прогрессбар для выбранного битстрима.
- Панель выбора активного битстрима.
- Панель выбора активного слайдстрима.
  (Предупреждение: пункты старого анализа могли уже устареть после рефакторингов — воспроизводить перед исправлением.)
-   WASAPI loopback (Windows) — не начат (согласовано: отложен; блокер —
ucrtbase wine, см. этап 5).
