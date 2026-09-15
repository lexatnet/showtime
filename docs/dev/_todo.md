# TODO — план улучшения качества проекта

Выполнено 2026-09-14 (см. git-историю): приоритеты 1–3 (автоматизация, документация, архитектура) и весь блок «Производительность горячего пути» — гвард logger.debug в tick(), time-based тик Timeline (TickScheduler, QElapsedTimer + PreciseTimer), декодирование слайдов в worker + LRU-кеш QPixmap (SlidePixmapCache), предсказание следующего слайда (signal_prediction + пре-декод в UI). Полные описания — в git-истории и docs.

## План продолжения (приоритеты)

1. **Редактор hook-скриптов в UI** (см. раздел ниже) — пользовательская ценность сейчас: валидация до сохранения, подсветка, автодополнение. План готов по этапам, старт не согласован.
2. **Дизайн-система: тема/QSS/токены** (см. раздел ниже) — унификация UI, план готов, старт не согласован. Хорошо идёт после редактора скриптов (его диалоги тоже переводим на токены).
3. **Фича audio_stream (захват аудио → биты)** — детальный план ниже, раздел «Фича audio_stream». Перед стартом согласовать открытые вопросы (этап 5).
4. **Микрооптимизации горячего пути** — только после профилирования (cProfile/pyinstrument на реальном показе). Пока отложено: частота событий низкая, реальный выигрыш уже получен time-based тиком и worker-декодом.

## Фича audio_stream: компонент-источник аудио (захват → анализ → биты)

Статус: план детализирован 2026-09-15 (восстановлен из старого анализа и сверен с текущим кодом), старт не согласован. Открытые вопросы — этап 5, согласовать до старта этапа 1.

Суть: второй источник для протокола BEATS_STREAM — вместо таймера доли
берутся из реального аудио (захват выходного микса системы). Инфраструктура
«доли → потребители» уже есть: слайдстрим и UI подписаны на
BeatsStreamChannel, control-каналы (start/stop, set_bpm) работают. Если новый
компонент эмитит в тот же канал, потребители не меняются вовсе.

### Этап 1. Компонент-источник аудио (audio_input)
- Новый тип компонента `src/app/lib/component/audio_stream/` по образцу
  beats_stream: base (каналы, по образцу beats_stream/base/component.py) +
  реализация-источник. `ComponentType.AUDIO_STREAM` в
  src/app/lib/dto/component/component_type.py.
- Захват аудио — абстракция `AudioSource` (interface + реализации
  per-platform, компонент не знает про ОС):
  - Linux: PulseAudio/PipeWire monitor source (захват выходного микса — то,
    что играет плеер) через `pulsectl` или субпроцесс `parec`;
  - Windows (wine-сборка): WASAPI loopback.
- Поток: захват и подготовка PCM — в worker-потоке (QThread/QIODevice;
  threading в проекте не используется — завести по образцу
  SlidePixmapCache/AsyncTask из app/lib/util/slide_pixmap_cache.py);
  компонент в GUI-потоке получает готовые RMS/спектр-буферы через
  queued-сигналы, тяжёлая обработка не в главном потоке.
- Приёмка: юнит-тест AudioSource на фейковом источнике (синтетический PCM —
  клики известной частоты); интеграционный тест — компонент эмитит биты из
  файла/генератора без реального аудио-девайса (CI без звука).

### Этап 2. Анализ долей (beat analyzer)
- Детектор онсетов + оценка BPM и фазы. Варианты: `aubio` (лёгкий C-бинт,
  realtime onset/tempo — предпочтительно для realtime) или `librosa`
  (точнее, но тяжёлый, не realtime). Плюс своя постобработка: сглаживание
  темпа (медиана по оценкам интервалов), классификация сильная/слабая доля
  (по энергии онсета и метрической позиции из оценённого такта).
- предпочтительно для realtime для быстрой обработки. можно совместить данные механизмы. тяжелый запускать в фоне и    накапливать данные с одновременным легким анализом. потом сопоставлять результаты. но нужно учесть что во входной поток могут идти различные треки переключаясь в плейлисте. поэтому более тяжелый анализ должен увеличивать точность попадания бита в биты снятые из входногоо потока.
- Выход — существующий DTO Beat (src/app/lib/dto/component/beats_stream/beat.py):
  `pattern_id`/`pattern_name` — синтетический («audio»), `pattern_part` —
  фаза внутри оценённого такта (Fraction 0..1), `pattern_accent` — сила
  онсета. Сначала пробуем выразить силу доли через PatternAccent (Fraction
  ограничен 0..1 — нормализованная энергия онсета ложится). Поле `strength`
  в Beat добавляем только если PatternAccent не хватает, и осознанно:
  dataclass slots=True, marshmallow-схема strict («Unknown field» на лишних
  ключах) — DTO и схему менять атомарно, одним коммитом.
- Приёмка: тесты анализатора на синтетических сигналах (клик-трек 120 BPM →
  измеренный BPM 120±1, акценты на сильных долях); бенчмарк latency
  (детекция быстрее полтакта при 120 BPM).

### Этап 3. Интеграция в beats_stream
- Протоколы (src/app/lib/dto/connection/protocol.py): предпочтительно НЕ
  добавлять AUDIO_STREAM-канал — компонент наследует BaseBeatsStreamComponent
  (beats_stream/base/component.py) и эмитит signal_beat в существующий
  BeatsStreamChannel → слайдстрим и остальное работают без изменений.
  Добавить только `AUDIO_CONTROL` (выбор источника захвата,
  чувствительность/громкость); start/stop, возможно, переиспользуют
  BeatsStreamControlChannel.
- Режим sync с Timeline: флаг follow_bpm — timeline слушает измеренный BPM
  (set_bpm от аудио-компонента через control-канал). Отдельный пункт после
  базовой работы.
- Приёмка: интеграционный тест audio-компонент → slides_stream (хук по биту
  переключает слайд), изменения только в источнике.

### Этап 4. Конфиг и UI
- marshmallow-схема `src/app/lib/config/component/audio_stream/base/schema.py`
  по образцу TimelineComponentConfigSchema (config/component/beats_stream/
  timeline/schema.py): device/source, sample_rate, sensitivity, follow_bpm,
  hooks (свой список hook-имён, если анализатору нужны хуки). Зарегистрировать
  в ComponentConfigSchema._config_schema_map (config/component/schema.py) —
  тогда dump и load согласованы автоматически (dump_component берёт схему из
  той же карты).
- Редактор: TYPE_COLORS (ui/config_editor/node.py) + _DEFAULT_FIELDS +
  подпись типа (ui/config_editor/dialogs.py) — как для любого нового типа.
- Приёмка: тест схемы (load/dump roundtrip, лишний ключ → Unknown field),
  Qt-тест: ComponentEditDialog нового типа, поля по умолчанию.

### Этап 5. Финализация и открытые вопросы (согласовать ДО старта этапа 1)
1. Библиотека анализа: aubio (pip-пакет с C-расширением — проверить сборку
   под wine/PyInstaller на этапе 1; scripts/build.py, hiddenimports при
   необходимости) или своя упрощённая реализация онсетов на numpy
   (полностью контролируемая, но дольше в разработке)?
2. Первый этап Linux-only или сразу с Windows WASAPI loopback?
3. DTO Beat: хватает PatternAccent для силы доли или добавляем strength —
   решить по итогам этапа 2.
- Финализация: pylint-гейты, pytest, PyInstaller smoke linux+wine, docs
  (README/архитектура; mermaid-диаграмма линков — новый источник), убрать
  пункт из приоритетов.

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

## Известные устаревшие пункты (старый TODO, проверять при воспроизведении)
- Несколько листов слайдов в слайдстриме (сортировка по тегам + хуки).
- Добавление метаданных слайда для выбранного слайдстрима.
- Прогрессбар для выбранного битстрима.
- Панель выбора активного битстрима.
- Панель выбора активного слайдстрима.
  (Предупреждение: пункты старого анализа могли уже устареть после рефакторингов — воспроизводить перед исправлением.)
