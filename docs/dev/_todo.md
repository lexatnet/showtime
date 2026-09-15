# TODO — план улучшения качества проекта

Выполнено 2026-09-14 (см. git-историю): приоритеты 1–3 (автоматизация, документация, архитектура) и весь блок «Производительность горячего пути» — гвард logger.debug в tick(), time-based тик Timeline (TickScheduler, QElapsedTimer + PreciseTimer), декодирование слайдов в worker + LRU-кеш QPixmap (SlidePixmapCache), предсказание следующего слайда (signal_prediction + пре-декод в UI). Полные описания — в git-истории и docs.

## План продолжения (приоритеты)

1. **Редактор hook-скриптов в UI** (см. раздел ниже) — пользовательская ценность сейчас: валидация до сохранения, подсветка, автодополнение. План готов по этапам, старт не согласован.
2. **Дизайн-система: тема/QSS/токены** (см. раздел ниже) — унификация UI, план готов, старт не согласован. Хорошо идёт после редактора скриптов (его диалоги тоже переводим на токены).
3. **Фича audio_stream (захват аудио → биты)** — выполнена 2026-09-15 (этапы 1–5; follow_bpm-механика выполнена 2026-09-15; отложены: WASAPI, тяжёлый фоновый анализ; wine-сборка требует wine ≥ 11 — см. этап 5). Детали — раздел «Фича audio_stream».
4. **Микрооптимизации горячего пути** — только после профилирования (cProfile/pyinstrument на реальном показе). Пока отложено: частота событий низкая, реальный выигрыш уже получен time-based тиком и worker-декодом.

## Фича audio_stream: компонент-источник аудио (захват → анализ → биты)

Статус: этапы 1–4 реализованы 2026-09-15 (частично), wine-сборка — блокер
(см. этап 5). Открытые вопросы: WASAPI (Windows) — отложен; follow_bpm —
выполнен 2026-09-15.

Суть: второй источник для протокола BEATS_STREAM — вместо таймера доли
берутся из реального аудио (захват выходного микса системы). Инфраструктура
«доли → потребители» уже есть: слайдстрим и UI подписаны на
BeatsStreamChannel, control-каналы (start/stop, set_bpm) работают. Если новый
компонент эмитит в тот же канал, потребители не меняются вовсе.

### Этап 1. Компонент-источник аудио — ВЫПОЛНЕН (частично)
- ✅ `ComponentType.AUDIO_STREAM`; `app/lib/component/audio_stream/`:
  component.py (наследует BaseBeatsStreamComponent), audio_source.py
  (AudioSource: SynthAudioSource — тесты/CI; PulseAudioMonitorSource —
  Linux `parec`, не тестируется в CI по приёмке), analysis_worker.py
  (QThread, по образцу SlidePixmapCache; queued-сигнал beat_detected в GUI).
- ❌ WASAPI loopback (Windows) — не начат (согласовано: отложен; блокер —
  ucrtbase wine, см. этап 5).

### Этап 2. Анализ долей — ВЫПОЛНЕН (без тяжёлого фонового анализа)
- ✅ aubio.tempo (биты) + aubio.onset (энергия) в BeatAnalyzer (Qt-free).
- ✅ Сглаживание темпа: медиана по окну BPM_MEDIAN_WINDOW=8 оценок.
- ✅ Акценты: нормализация относительно скользящего максимума энергии
  (сильная доля ≈ 1.0); PatternAccent хватает (Fraction 0..1) — поле
  `strength` в Beat НЕ добавляем.
- ✅ Приёмка: тесты на синтетике (120 BPM → 120.7), latency-тест (первая
  детекция < 1.5с от старта), медианная устойчивость.
- ⏳ Комбинированный тяжёлый фоновый анализ (идея плана: повышать точность
  попадания битов в аудиопоток необходимо учесть возможность переключении треков в плейлисте) — отложен; зафиксировать
  при появлении реальных треков с меняющимся темпом.

### Этап 3. Интеграция в beats_stream — ВЫПОЛНЕН (follow_bpm — отдельно)
- ✅ Наследование BaseBeatsStreamComponent, эмит в существующий
  BeatsStreamChannel; протоколы: добавлен только `AUDIO_CONTROL`
  (AudioControlChannel: action start/stop, set_source, set_sensitivity;
  наружу signal_state, signal_bpm_detected для follow_bpm).
- ✅ Интеграционный тест: Host → audio_stream (synth 240 BPM) → beats_stream
  → slides_stream переключает слайд; изменения только в источнике.
- ✅ follow_bpm — ВЫПОЛНЕН 2026-09-15: audio_stream шлёт измеренный BPM в
  `beats_stream_control` (`signal_set_bpm`); timeline с `follow_bpm=true`
  подстраивает темп, ограничивая его `bpm_min..bpm_max` (по умолчанию
  60..200), без флага поведение прежнее. Поля `follow_bpm`, `bpm_min`,
  `bpm_max` в схеме и DTO timeline; тесты tests/test_follow_bpm.py;
  документация — docs/usage/configuration/components/beats_stream/timeline.

### Этап 4. Конфиг и UI — ВЫПОЛНЕН
- ✅ Схема `config/component/audio_stream/base/schema.py`: source
  (synth|pulse), device (None — по умолчанию), sample_rate, sensitivity,
  synth_bpm, beats_per_pattern, follow_bpm; регистрация в
  `_config_schema_map` (dump/load согласованы автоматически).
- ✅ Редактор: TYPE_COLORS (audio_stream #d65f8d), подпись типа,
  _DEFAULT_FIELDS; Qt-тесты AddComponentDialog (дефолты) и Edit-диалога
  (roundtrip, невалидный JSON блокирует).
- ⚠️ hooks в схеме audio_stream НЕ добавлены (у анализатора пока нет
  hook-событий) — вернуть к вопросу при появлении.

### Этап 5. Финализация и открытые вопросы
1. ✅ Библиотека анализа: **aubio**, пакет **aubio-ledfx** (форк с win-wheels;
   официальный aubio на PyPI только sdist с 2019). Linux-сборка с aubio — ок
   (aubio в PYZ подтверждён разбором архива).
2. ✅ Windows: **wine-сборка починена 2026-09-15**. Корень был двойной:
   (а) wine 9 builtin ucrtbase не реализует `crealf` (stub) — нужен wine ≥ 11;
   (б) `Scripts\pyinstaller.exe` — zip-shim, `ShellExecuteEx` под wine его
   не запускает (General failure) — вызов заменён на
   `python.exe -m PyInstaller` (scripts/build.py).
   Развёртывание wine 11 без sudo: winehq .deb (wine-devel-amd64 + wine-devel
   11.17~noble) → `dpkg -x` в ~/wine110; новый префикс ~/wine110-prefix;
   Python 3.13.7 — embeddable zip (MSI-инсталлятор 32-битный, в new-wow64
   режиме wine 11 не стартует); pip через get-pip.py; зависимости
   `pipenv requirements` (без jeepney — Linux-only).
   Smoke windows-бинарника: `--help` ок; конфиг с audio_stream — компонент
   создаётся, линковка проходит, жив 40 c без единой ошибки (aubio-нативь
   `_aubio.pyd` + 16 зависимых DLL в бинаре подтверждены разбором PKG).
   ❗️ Остаток: системный wine остался 9.0 — для воспроизводимости CI надо
   либо зафиксировать wine 11 в setup-wine.sh (скачивание .deb без sudo,
   dpkg -x в префикс-каталог), либо задокументировать ручной шаг.
3. ✅ DTO Beat: PatternAccent хватает; strength не добавляем.
- ✅ Mermaid-диаграмма линков — добавлена в docs/dev/arch (audio_stream).
- ✅ Финализация: pylint/pytest чисто; wine-сборка — ок; пункт приоритетов
  закрыт. Остатки: WASAPI, тяжёлый фоновый анализ — отдельные работы (см.
  пометки в этапах); follow_bpm-механика — выполнена 2026-09-15.

## Редактор hook-скриптов в UI конфигурации (подсветка + автодополнение)

Статус: план составлен 2026-09-14, старт не согласован.

Сейчас: hook-скрипты (ограниченный Python — `ast_guard` + пустой `__builtins__`,
имена только из контекста + `var_*`) редактируются в `HooksEditor` как строки
«путь/выражение» (src/app/lib/component/ui/config_editor/hooks_editor.py).
Валидация — только на save через ConfigDataSchema.load; синтаксис и запрещённые
конструкции пользователь видит пост-фактум.

Цель: встроенный редактор текста скрипта с подсветкой синтаксиса Python и
автодополнением по белым спискам песочницы (имена контекста + `var_*` + ключевые
слова), с live-валидацией AST-гардом до закрытия диалога.

### Этап 1. Каркас: ScriptEditorWidget (QPlainTextEdit + подсветка) — ВЫПОЛНЕН 2026-09-15
- `src/app/lib/component/ui/config_editor/script_editor.py`: ScriptEditorWidget
  (QPlainTextEdit + LineNumberArea) + Qt-free tokenize_python() для юнит-тестов.
- Подсветка: pygments (PythonLexer) через QSyntaxHighlighter, один проход lex()
  на блок; палитра токенов — константы (_TOKEN_COLORS), на этап 3 плана темы
  перевести на токены. ruff сортирует pygments-импорты до PySide6 — пустая
  строка-разделитель обязательна (иначе I001).
- Приёмка выполнена: тесты test_config_editor_script_editor.py (5, включая
  проверку применения форматов через block.layout().formats()); offscreen
  smoke-скриншот → vision (номера строк + цвета токенов видны). Гейты чисто,
  417 passed.

### Этап 2. Автодополнение по белым спискам — ВЫПОЛНЕН 2026-09-15
- Списки кандидатов (реализовано): (а) имена контекста передаются в виджет
  извне (set_context_names); (б) `var_*` из текста документа; (в) ключевые
  слова и константы песочницы (SANDBOX_KEYWORDS: and/or/not/in/is + True/
  False/None); (г) атрибуты НЕ предлагаются (x.y запрещён ast_guard-ом).
- `src/app/lib/component/ui/config_editor/script_completion.py` (Qt-free):
  word_prefix_at (префикс слова под курсором), extract_var_names (var_* из
  текста), candidates_for_prefix (фильтрация без регистра: имена контекста →
  var_* → ключевые слова/константы песочницы, дедуп). Атрибуты не предлагаются.
- Интеграция в ScriptEditorWidget: QCompleter (PopupCompletion) +
  QStringListModel; set_context_names() — белые имена извне; Ctrl+Space +
  автопоказ после 2+ символов; навигационные клавиши popup отдаются комплишену;
  _insert_completion дописывает только хвост после префикса.
- Питфоллы: QCompleter и QStringListModel — PySide6.QtWidgets/QtCore
  соответственно (проверить hasattr при смене версии); popup — отдельное
  топ-левел окно, editor.grab() его не захватывает — для visual smoke
  composing popup.render(painter, QPoint(rel)) поверх grab().
- Приёмка выполнена: 10 юнит-тестов Qt-free ядра + тест popup
  (completionCount/currentCompletion/visible); visual smoke — составной
  скриншот с popup «slides» у курсора. Гейты чисто, 427 passed.

### Этап 3. Live-валидация — ВЫПОЛНЕН 2026-09-15
- `src/app/lib/component/ui/config_editor/script_validation.py` (Qt-free):
  validate_script_source() → текст ошибки с номером строки или None.
  Пустой скрипт валиден. Строка синтаксической ошибки — из SyntaxError.lineno;
  строка ошибки гарда — эвристика _forbidden_line: для Name — по имени из
  текста исключения, для ScriptForbiddenNodeException — по имени типа узла
  из «Forbidden syntax construct: <Node>» (класс исключения у ast_guard один
  на все узлы, lineno в нём не сохраняется).
- ScriptEditorWidget: debounce 300мс (QTimer singleShot на textChanged),
  красная волнистая (ExtraSelection WaveUnderline) на строке ошибки,
  validation_error() (статус для блокировки accept), set_status_callback
  (мгновенный колбэк), validate_now() (принудительная без debounce).
- Питфолл: ExtraSelection-подчёркивание рисуется только если cursor имеет
  ДЛИНУ (anchor в начале блока + EndOfBlock KeepAnchor); пустой курсор на
  блоке даёт невидимую точку у глифов предыдущей строки.
- Приёмка выполнена: 9 тестов (пустой валиден; import → ошибка; x.y →
  ошибка; var_x = 1 → ок; debounce; сброс после правки; колбэк; extraSelection
  появляется/сбрасывается); visual smoke — волна на строке 2 видна на
  скриншоте (проверка пиксельная + vision). Гейты чисто, 435 passed.

### Этап 4. Интеграция в HooksEditor / ComponentEditDialog — ВЫПОЛНЕН 2026-09-15
- `script_edit_dialog.py`: ScriptEditDialog (радио «Inline-скрипт / Файл .py»,
  распознавание режима по суффиксу .py — суффиксное правило Script.__init__,
  НЕ is_script_file, который требует существующий файл); inline — редактор
  этапов 1–3 (accept блокируется при ошибке валидации, collect() невалидный
  inline не возвращает никогда); файл — путь + «…» (QFileDialog) + «Загрузить
  в редактор» (просмотр/валидация; запись файла — вне диалога).
- `script_context_names.py`: CONTEXT_NAMES_BY_TYPE (slides_stream — статический
  контекст API + load_from_context; slides_source[_folder] — load_from_context);
  тест test_context_names_match_runtime_static_context сверяет с ключами
  _build_static_context реального API (защита от расползания).
- HooksEditor: кнопка «…» + двойной клик по строке открывают ScriptEditDialog;
  статус-строка (первый невалидный inline), has_script_error() — сигнал для
  диалога компонента; очистка строки сбрасывает статус.
- ComponentEditDialog._accept: при has_script_error() accept заблокирован
  (фокус на hooks-редактор) — как JSON-секция и patterns_error.
- Замечание из smoke: `def` запрещён песочницей (FunctionDef не в
  _ALLOWED_NODES) — live-валидация корректно помечает; скрипты хуков —
  линейный код без определений функций.
- Приёмка выполнена: 11 тестов (диалог inline/file, блокировка, collect,
  HooksEditor через мок-диалог, has_script_error, блокировка accept
  ComponentEditDialog); visual smoke диалога → vision. Гейты чисто,
  447 passed.

### Этап 5. Финализация — ВЫПОЛНЕН 2026-09-15
- PyInstaller-сборка с pygments проверена: linux (dist/showtime-*.linux.x64.bin,
  smoke-тесты артефакта 8 passed — --help и валидация битого конфига) и windows
  через wine (dist/showtime-*.windows.x64.exe). pygments в бинарях подтверждён
  разбором CArchive/PYZ (windows: TOC PYZ marshaled содержит
  pygments, pygments.lexers.python, pygments.token; hiddenimports не
  понадобились — PyInstaller находит импорт в config_editor/script_editor.py).
- pylint/ruff/annotations-гейты чисто; docs обновлены:
  docs/usage/config-editor/index-ru.md + index-en.md — раздел
  «Редактор hook-скриптов» (inline/файл, автодополнение, live-валидация,
  песочница); check-docs.py OK.
- Открытые вопросы закрыты: 1) pygments оставлен (сборка ок, свои regex не
  нужны); 2) автопоказ комплишена включён с минимальным префиксом 2 символа
  (шума нет); 3) редактор для hooks в JSON-секции НЕ включался — JSON-секция
  осталась для типов без HOOK_NAMES_BY_TYPE (нет hook-событий, редактировать
  нечего).

## Дизайн-система: минималистичный UI (тема, QSS, токены)

Статус: план составлен 2026-09-14, старт не согласован.
Артефакты: docs/dev/design/README.md (принципы, токены, палитра),
docs/dev/design/tokens.json (машиночитаемый источник истины).

Проблема: единой темы нет — стили разбросаны setStyleSheet-строками по виджетам
и хардкодом QColor("white") (bpm_info.py:47 и др.); нативный стиль различается
Linux/Windows; перекраска setStyleSheet-ом на лету = re-parse + full repaint.

Цель: одна статическая тёмная тема (позже светлая), QSS генерируется из токенов,
стиль применяется один раз на старте, Fusion-база для кроссплатформенности.

### Этап 1. Инфраструктура темы — ВЫПОЛНЕН 2026-09-15
- `scripts/qss_template.qss` — шаблон QSS с %(токенами)s (база, панели,
  таблицы, поля, кнопки + primary через property class, комбобоксы, списки,
  вкладки, скроллбары, меню, чекбоксы/радио).
- `scripts/gen_qss.py` — tokens.json → src/app/ui/showtime.qss (--theme light
  поддержан). Атрибутика: flatten_tokens разворачивает вложенные словари
  (bg_base…); шаблон использует короткие имена секций (space_1, radius_sm,
  size_sm, control_button_height) — алиасы добавляются в collect_tokens.
  Приёмка-тест: в QSS нет "%(" (check_output + тест).
- `src/app/ui/theme.py` — load_theme(app): QStyleFactory Fusion + тёмная
  QPalette + QSS из файла (путь: sys._MEIPASS/app/ui/showtime.qss в сборке,
  рядом с модулем в репозитории; QSS нет — warning, не падаем).
  Питфолл: с активным QSS app.style() возвращает QStyleSheetStyle-обёртку
  с пустым objectName — Fusion-базу в тестах проверяем через палитру.
- main.py create_app(gui=True) вызывает load_theme.
- build.py: --add-data app/ui/showtime.qss (linux: os.pathsep; wine: ';').
- Приёмка выполнена: 7 тестов (токены, генерация dark/light, файл в репо =
  генератор, load_theme: styleSheet начинается с заголовка + палитра Window
  #14161A); visual smoke диалога (QLineEdit/QComboBox/QGroupBox/QTableWidget/
  QPushButton+primary) → vision: тёмная тема целостна, accent-кнопка читается.
  Гейты чисто, 454 passed.

### Этап 2. QSS-стили виджетов
- В шаблоне: QMainWindow/QDialog/QGroupBox/QTableWidget/QLineEdit/QPushButton
  (обычная + primary-вариант через property class)/QComboBox/QTabWidget/
  QScrollBar/QMenu/QToolTip/QHeaderView/selection-цвета.
- Отступы/радиусы только из токенов; фокус — 1px accent-рамка.
- Приёмка: скриншоты ключевых диалогов редактора (component edit, patterns
  editor, link dialog) offscreen → vision-проверка на читаемость и контраст.

### Этап 3. Перевод существующих виджетов на токены — ВЫПОЛНЕН 2026-09-15
- `src/app/ui/tokens.py` — единственная точка доступа к цветам темы из кода:
  color('bg_base'), font_family('ui'|'mono'); источник tokens.json, кеш.
  Хардкод QColor в виджетах запрещён.
- Инфо-оверлеи (bpm_info, beat_info, slides_stream_info, timeline_info):
  Window white → bg_surface. Бар-виджеты (steps_bar, int_val_hist,
  fract_val_hist): фон black → bg_base.
- Config editor: node.py (панель/bg_surface, текст primary/secondary, hover
  surface_alt), edge.py (hover accent_base / обычная border_strong),
  scene.py (rubber-line accent_base), minimap.py (bg_base darker, границы
  border_strong, узлы surface_alt, рамка области accent_base), script_editor.py
  (фон bg_input, номера строк surface/secondary, волна danger_base, палитра
  подсветки: Name/Text — text_primary, Builtin — accent, Comment — secondary,
  String — success, Number — warning, Error — danger).
- Приёмка: grep QColor("white"/"black")/QColor(255,255,255) в src/ → 0 живых
  (2 закомментированных); setStyleSheet в src/ → только theme.py и
  script_editor.py (динамическая сборка из токенов — допустимо: статический
  набор, применяется один раз при создании виджета). Пиксельная проверка
  панели bg_surface на фоне bg_base; скриншот редактора целиком → vision:
  единая тёмная гамма, узлы/связи/миникарта читаемы. Гейты чисто, 454 passed.
- base_layout_widget QColor(200,200,200,100) — не тронут (водяной знак
  поверх контента display; к теме окна не относится).

### Этап 4. Светлая тема — ВЫПОЛНЕН 2026-09-15
- Выбор темы: секция `editor.theme` конфига ('dark' дефолт | 'light',
  validate.OneOf в EditorSectionSchema); в рантайме не переключается,
  применяется при старте редактора (main.py после load конфига, до show).
- `scripts/gen_qss.py` — без --theme генерирует ОБЕ темы: showtime.qss (dark)
  и showtime-light.qss; build.py кладёт оба в бинарь.
- `src/app/ui/theme.py` — load_theme(app, theme): палитра light (белый Window,
  тёмный текст), неизвестная тема → warning + dark fallback.
- `src/app/ui/tokens.py` — set_theme(theme): активная тема для paint-кода
  (node/edge/minimap/script_editor читают color() при отрисовке);
  load_theme вызывает set_theme. Кеш lru_cache по имени темы.
- Приёмка: 8 тестов (схема: light принимается, 'sepia' отклоняется, дефолт
  dark; QSS light/dell различаются; палитра меняется при свопе dark↔light;
  EditorModel roundtrip editor.theme: light сохраняется, dark не пишет);
  visual smoke редактора целиком → vision: светлые панели узлов с тёмным
  текстом, полосы типов, связи читаемы. Гейты чисто.
- Замечание: TYPE_COLORS узлов (цветные полосы типов) — общие для обеих тем,
  контраст на светлой панели достаточный.

## Фича: виджет-осциллограмма аудиопотока (мониторинг audio_stream)

Статус: план составлен 2026-09-15, старт не согласован.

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

### Этап 1. Огибающая и транспорт данных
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

### Этап 2. Компонент: проброс огибающей в канал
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

### Этап 3. Виджет WaveformWidget в главном окне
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

### Этап 4. Документация и финализация
1. docs/usage/ui/main (ru+en): виджет waveform_info, ключи конфига
   (включение в overlay.widgets), поведение при паузе/стопе (замирает).
2. check-docs.py, полный гейт (pytest/mypy/pylint E/W), visual smoke.
Критерий закрытия: при запуске с audio_stream в конфиге оверлей показывает
живую осциллограмму; на synth-источнике видны клики и вспышки битов; гейты
чисто.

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
- Несколько листов слайдов в слайдстриме (сортировка по тегам + хуки).
- Добавление метаданных слайда для выбранного слайдстрима.
- Прогрессбар для выбранного битстрима.
- Панель выбора активного битстрима.
- Панель выбора активного слайдстрима.
  (Предупреждение: пункты старого анализа могли уже устареть после рефакторингов — воспроизводить перед исправлением.)
