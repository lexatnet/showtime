# TODO — план улучшения качества проекта

Выполнено (см. git-историю и docs): приоритеты 2026-09-14 (автоматизация, документация,
архитектура), блок «Производительность горячего пути» (logger-гварды, time-based тик
TickScheduler, worker-декод слайдов + LRU-кеш, предсказание слайда), фича audio_stream
(2026-09-15, вкл. follow_bpm и wine-сборку), редактор hook-скриптов (2026-09-15, все 5
этапов), дизайн-система (2026-09-15: тема/QSS-генератор из токенов, tokens.py, светлая
тема), виджет-осциллограмма audio_stream (2026-09-15, waveform_info). Детали закрытых
работ — в git-истории.

## План продолжения (приоритеты)

1. **Дружелюбный UI: dock-панели, редактор оверлея, режимы показа** (см. раздел ниже) —
   план детализирован 2026-09-16 (очередь по запросу пользователя): сначала главный экран
   ui/main (часть A: A1→A2→A2.5→A3→A4→A4.5→A5→A6→A7), затем редактор конфига (часть B).
   Старт не согласован.
2. **Зафиксировать wine 11 в scripts/setup-wine.sh** — рабочая связка уже есть на машине
   (~/wine110 = dpkg -x winehq .deb, префикс ~/wine110-prefix), но скрипт ставит системный
   wine 9: добавить установку wine 11 без sudo (скачивание .deb без sudo, dpkg -x в
   каталог) и использования его wineboot/wine/wineserver/winepath — воспроизводимость
   wine-сборки на чистой машине. См. docs (грабли 7–11) и коммит e6fa0c4.
3. **Микрооптимизации горячего пути** — только после профилирования (cProfile/pyinstrument
   на реальном показе). Реальный выигрыш уже получен time-based тиком и worker-декодом.
4. **Горячая перезагрузка конфига (hot reload)** — план есть (этапы 0–8: ConfigWatcher,
   безопасная загрузка, ConfigDiff, soft apply / relink, --reload), предлагать как
   отдельную фичу после п.1, если актуально. Естественно продолжит dock/overlay-план:
   правки раскладки в приложении уже пишутся в конфиг (A5), reload даст применение
   правок другими способами (вручную/редактором) на живом приложении.
5. **Отложено (не планировать без реальной потребности):** WASAPI loopback (Windows),
   тяжёлый фоновый анализ темпа (переключение треков с меняющимся BPM).

## Дружелюбный UI: настраиваемые панели (dock-панели с drag-and-drop)

Статус: план детализирован 2026-09-16 (старый 4-этапный план 2026-09-15 расширен:
панели не только перетаскиваются, но и редактируются — добавление/удаление
виджетов и форм в панелях на лету; очередь изменена — сначала главный экран).
Старт не согласован.

Цель: инфо-виджеты и формы можно размещать в оверлее ИЛИ на панелях.
Оверлей ВСЕГДА только над основным дисплеем (статус-кво) и его секции можно
редактировать прямо в приложении: добавлять/удалять/переименовывать секции,
перетаскивать виджеты между секциями — раскладка виджетов в оверлее целиком
по желанию пользователя. Панели (QDockWidget) перетаскиваются мышью,
прикрепляются к сторонам окна, группируются (вкладки/рядом) и открепляются
в плавающее окно. Формы, не помещённые ни в панель, ни в оверлей, открываются
МОДАЛЬНО (как сейчас диалоги тегов/оценки). Полноэкранный режим раздваивается:
«полный экран с панелями» и «чистый показ» (только дисплей + оверлей, доки
скрыты). Оверлей можно отключать (меню/шорткат, скрыть/показать). Раскладка
(оверлей + панели) сохраняется в конфиг и восстанавливается при запуске.

Два контекста: ЧАСТЬ A — главный экран (ui/main), ЧАСТЬ B — редактор конфига
(config_editor). Сначала A (запрос пользователя), затем B.

Механизм: нативные Qt, свой drag-and-drop не пишем — `QDockWidget`
(docking/вкладки/плавающие панели, customizable dock-areas через
`setDockNestingEnabled`), `QToolBar` (movable + allowed areas, только
редактор). Раскладка — `QMainWindow.saveState()/restoreState()`
(QByteArray → base64-строка в конфиге). Тултипы панелей собирают
существующие QWidget'ы, состояний-пробросов не касаемся.

Проверенные факты по коду (2026-09-16):
- MainWindow (`ui/main/main_window.py:104-136`): `init_main_view` строит
  центральный QStackedLayout (Display + Overlay). Registry виджетов —
  OverlayFactory.widget_registry (ключ = type.value), MainWindow читает его
  в cast-поля (main_window.py:127-134). Проброс состояний идёт через эти
  поля (on_beat/on_bpm_updated/on_signal_slides_stream_control_state/
  on_signal_audio_waveform → component.py:173-177) — в dock-режиме
  достаточно класть те же виджеты в реестр, пробросы не меняются.
- Оверлей — AreasLayout (areas_layout.py:182-187): addWidget(widget,
  area_name) находит area по имени. Виджет-типы: spacer/beat_info/bpm_info/
  slides_stream_info/waveform_info (MainUIWidgetType, config.py:16-21;
  OverlayFactory._create_widget, overlay_factory.py:48-68).
- Конфиг: `main_window.overlay` (MainUIMainWindowOverlayConfigSchema,
  schema.py:207-215); MainUIMainWindowConfigSchema (schema.py:242-256) —
  новые опциональные поля добавлять сюда (strict-схема, старые конфиги
  без новых ключей продолжают работать). Кросс-валидация area-ссылок —
  `_validate_ui_widgets` (data.py:138-192).
- Запись раскладки в конфиг-файл: редактор уже умеет писать служебную
  секцию `editor` (ConfigDataSchema.load_editor/dump_editor,
  data.py:47-88) поверх сырого JSON; конфиг у ui_main лежит рядом
  (args.config_file_path, main.py:66-82). UI-main-раскладку логично
  хранить В САМОЙ секции ui_main-компонента (`main_window.docks.dock_state`),
  а не в `editor` — `editor` принадлежит редактору схемы.
- Полноэкранный режим: FullscreenController — showFullScreen. При
  showFullScreen QDockWidget'ы window-state-флагом скрываются самим Qt
  (проверить на этапе A2.5) — это основа для варианта «чистый показ»;
  вариант «полный экран с панелями» потребует принудительного показа доков
  (или не-fullscreen maximized окна без рамки — FramelessWindowHint).
- Overlay отключение: Overlay — виджет в QStackedLayout (StackAll),
  скрытие через setVisible(False) не трогает Display (индекс стека остаётся).
- Шорткаты: новые действия окна добавлять в ShortcutEngine.ALLOWED_ACTIONS
  (shortcut_engine.py:191-212) + синхронно в таблицы доков ru+en (проверяет
  check-docs.py).
- Полный главный экран = окно без центрального виджета-доки? Нет: Display
  остаётся setCentralWidget, доки добавляются В ОКРУЖЕНИЕ центрального
  виджета (QMainWindow это поддерживает нативно).

### ЧАСТЬ A. Главный экран (ui/main)

### Этап A1. Конфиг: секция docks + DockFactory — ВЫПОЛНЕН 2026-09-16
- DTO: MainUIDockArea, MainUIDockFullscreenDefault, MainUIDockWidgetConfig
  (type/area/tab_with/floating/size), MainUIDocksConfig (widgets,
  dock_state, fullscreen_default=clean, overlay_visible=True);
  поле docks в MainUIMainWindowConfig.
- Схема: MainUIDockWidgetConfigSchema + MainUIDocksConfigSchema,
  Nested-поле docks в MainUIMainWindowConfigSchema.
- `ui/main/dock_factory.py`: DockFactory (create_docks/add_dock/
  remove_dock/dock_widgets), реестр заголовков DOCK_TITLES_BY_TYPE;
  OverlayFactory получил публичный get_or_create_widget (реестр общий
  с оверлеем). Питфолл remove_dock: setWidget(другой) + removeDockWidget
  сносят C++ объект виджета (child дока) — перед снятием панели виджет
  перепарентится на окно и скрывается (повторное add_dock переиспользует).
- Приёмка выполнена: tests/test_dock_factory.py — 11 тестов (схема:
  docks опциональна/дефолты/невалидный area+type+fullscreen_default
  отклоняются/dump-load roundtrip с dock_state; фабрика: objectName/
  зона/реестр, tab_with табифицирует, floating, remove/re-add сохраняет
  виджет). Гейты: 514 passed, check-quality.sh OK, mypy 14
  предсуществующих.
- Критерий закрытия достигнут: конфиг с docks валиден и строит доки,
  конфиг без — идёт старым путём.

### (исходный план этапа A1, для истории)
1. DTO (`dto/component/ui/main/config.py`):
   - `MainUIDockArea` (StrEnum): left/right/top/bottom (+ позжe float —
     только если понадобится);
   - `MainUIDockWidgetConfig` (dataclass): type (MainUIWidgetType),
     area (MainUIDockArea), tab_with (str|None — имя типа, с которым
     стартовать вкладкой в одной зоне), floating (bool|None — стартовое
     положение), size (int|None — стартовая ширина/высота зоны);
   - `MainUIDocksConfig`: widgets (list[MainUIDockWidgetConfig]),
     dock_state (str|None — base64 saveState, приоритет над widget-списком),
     fullscreen_default (clean|panels, load_default clean),
     overlay_visible (bool, load_default True);
   - поле `docks: MainUIDocksConfig | None = None` в MainUIMainWindowConfig.
2. Marshmallow (`config/component/ui/main/schema.py`):
   MainUIDockWidgetConfigSchema + MainUIDocksConfigSchema (+ post_load
   _to_obj), Nested-поле `docks` в MainUIMainWindowConfigSchema.
   `dock_state` — String (base64, валидация при restore).
3. `ui/main/dock_factory.py` (создание доков из DTO):
   - реестр панелей `DOCK_PANEL_TYPES`: словарь type -> фабрика контента.
     Расширяется один раз при появлении нового инфо-виджета (это же место
     для будущих форм-панелей);
   - DockFactory.create_docks(window, config) -> dict[str, QDockWidget]:
     QDockWidget(objectName="dock/<type>"), title по-русски, содержимое —
     существующий виджет из OverlayFactory._create_widget (переиспользуем
     фабрику виджетов, registry MainWindow пополняется теми же ключами —
     проброс состояний работает без изменений);
     setFeatures (drag/float/close), стартовые
     area/floating/tab_with/size из конфига, setDockNestingEnabled(True)
     на окне (вкладки/ряды доков).
4. Приёмка: schema-тесты (docks опциональна, дефолт None = старое поведение;
   невалидный area/type отклоняется; roundtrip dump/load с dock_state);
   offscreen-тест DockFactory (доки созданы, objectName/area/floating
   соответствуют конфигу, виджеты в реестре MainWindow).
   Критерий закрытия: конфиг с docks валиден и строит доки, конфиг без —
   идёт старым путём.

### Этап A2. MainWindow: dock-режим — ВЫПОЛНЕН 2026-09-16
- `main_window.py init_main_view`: ветка docks ПОСЛЕ оверлея — DockFactory
  строит доки вокруг central; Display остаётся в стеке с оверлеем (StackAll,
  layout.widget(0)=display.view, widget(1)=overlay), оверлей и доки живут
  одновременно. Реестр виджетов читается ЕДИНОЖДЫ после обеих веток —
  cast-поля проброса заполняются из оверлея ИЛИ из доков (ключи общие).
- Питфолл порядка инициализации: DockFactory создаётся ПОСЛЕ
  OverlayFactory (нужен его реестр) — перепутанный порядок даёт
  AttributeError при создании окна.
- Приёмка выполнена: tests/test_main_window_docks.py — 8 тестов
  (структура: display/overlay в стеке, доки созданы с зонами, cast-поля
  из доков; legacy без docks — прежняя структура; END STATE: бит и BPM
  доезжают до панели в доке; UI-компонент с dock-конфигом). Гейты:
  513 passed (без флаки-lru), check-quality OK, mypy 14 предсуществующих.
- Критерий закрытия достигнут: dock-режим собирается (оверлей + доки
  совместно), состояния виджетов работают, старый режим не сломан.

### (исходный план этапа A2, для истории)
1. `main_window.py init_main_view`: если config.docks задана — DockFactory
   строит доки вокруг central. Display ОСТАЁТСЯ setCentralWidget, оверлей
   (если задан в конфиге) ОСТАЁТСЯ в стеке над Display — оверлей и доки
   живут одновременно (dock-режим не отключает оверлей). Если docks нет —
   структура как сейчас (старый режим).
2. Registry: DockFactory кладёт созданные виджеты в тот же
   widget_registry-паттерн (MainWindow.dock_widgets: dict[str, QWidget] +
   существующие cast-поля читают из него) — on_beat/on_bpm_updated/... и
   компонентный проброс не меняются вовсе. Виджет, указанный И в оверлее,
   И в docks — запрещён кросс-валидацией (одно место размещения).
3. QGraphicsOpacityEffect на док-панелях не применяется (эффект гасит
   render в QImage; у оверлея остаётся как есть).
4. Приёмка: offscreen-тесты (окно с docks: central = Display.view, доки
   существуют, оверлей на месте, beat_info_widget непуст; окно без docks:
   структура как раньше — существующие тесты зелёные); END STATE-проба
   «биты доходят до панели в доке» (аналог test_waveform_info Host-теста).
   Критерий закрытия: dock-режим собирается (оверлей + доки совместно),
   состояния виджетов работают, старый режим не сломан.

### Этап A2.5. Полноэкранные режимы (2 варианта) и переключатель оверлея — ВЫПОЛНЕН 2026-09-16
- Факт пробы под xvfb: Qt НЕ скрывает доки при showFullScreen — видимость
  переключается вручную. FullscreenController переписан: FullscreenMode
  (CLEAN/PANELS), _enter(mode) с возвратом спрятанных доков при смене
  варианта из clean, список _hidden_docks для восстановления; делегаты
  окна enter_fullscreen_clean()/enter_fullscreen_panels();
  enter_fullscreen/toggle_fullscreen выбирают вариант из
  docks.fullscreen_default (clean по умолчанию, legacy-окно без docks
  тоже работает).
- toggle_overlay() в окне: overlay.setVisible(not visible), поле
  overlay_visible обновляется; стартовое состояние из
  docks.overlay_visible применяется в init_main_view (после реестра);
  без оверлея в конфиге — no-op с debug-логом.
- ALLOWED_ACTIONS: +enter_fullscreen_clean/enter_fullscreen_panels/
  toggle_overlay; таблицы hotkeys ru+en дополнены в том же проходе.
- Приёмка выполнена: tests/test_fullscreen_modes.py — 11 тестов
  (Qt-проба, hide/show в clean, panels, переключение вариантов
  туда-обратно без потери доков, дефолт из конфига, legacy-окно,
  toggle hide/show + Display не затронут, старт скрытым из конфига,
  no-op без оверлея, whitelist + парсинг триггеров). Живая проба под
  xvfb: все 4 перехода (normal→fs-clean→fs-panels→restored→overlay
  off/on) — END STATE корректен. Гейты: pytest 523 passed (1 тайминговый
  флаки test_timeline_time_based — соло проходит), check-quality OK,
  mypy 14 предсуществующих, check-docs OK.
- Критерий закрытия достигнут: «чистый показ» скрывает панели, «с
  панелями» показывает, оверлей отключается/включается, раскладка не
  сбивается.

### (исходный план этапа A2.5, для истории)
1. FullscreenController расширяется: два режима — fullscreen_with_panels
   (полный экран, доки видимы) и fullscreen_clean (чистый показ: только
   дисплей + оверлей, доки скрыты). Механика: Qt скрывает доки при
   showFullScreen (проверить фактическое поведение под xvfb! если не
   скрывает — hide()/show() доков вручную по смене режима). Переключение
   между режимами: restore-dock-visibility по запомненному списку.
2. Команды окна: enter_fullscreen_clean(), enter_fullscreen_panels() —
   делегаты контроллера; в ALLOWED_ACTIONS + таблицы шорткатов ru+en в
   том же проходе (check-docs синхронизирует). Старые toggle_fullscreen/
   enter_fullscreen сохраняют смысл (по умолчанию из конфига —
   docks.fullscreen_default).
3. Toggle оверлея: toggle_overlay() — overlay.setVisible(False/True);
   команда в окно + ALLOWED_ACTIONS + меню «Вид» (чекбокс «Оверлей»).
   Стартовое состояние — docks.overlay_visible из конфига; при закрытии
   окна значение сохраняется (этап A5).
4. Приёмка: offscreen-тесты (toggle_fullscreen_clean скрывает доки,
   обратно показывает; toggle_overlay скрывает оверлей, Display остаётся
   видимым; шорткат-триггеры парсятся); visual smoke под xvfb → vision
   (оба полноэкранных варианта).
   Критерий закрытия: «чистый показ» без панелей и оверлея по команде,
   «полный экран с панелями» показывает доки поверх дисплея, оверлей
   отключается/включается, раскладка не сбивается переключениями.

### Этап A3. Drag-and-drop и сохранение раскладки — ВЫПОЛНЕН 2026-09-16
- Факт пробы: saveState/restoreState roundtrip работает; мусорный
  dock_state -> restoreState False (раскладка не ломается). Плавающие
  панели (setFloating(True)) корректно восстанавливаются в состояние
  floating (restoreDockWidget не понадобился — restoreState сам
  подхватывает доки по objectName).
- MainWindow: _restore_dock_state() — восстановление при построении окна
  СТРОГО после создания всех доков; base64-декодирование с validate=True
  + binascii.Error guard (мусорный base64 -> warning, дефолтная
  раскладка); collect_dock_state() -> base64 saveState (None без docks).
- closeEvent: dock_state + overlay_visible пишутся в self.config.docks
  (DTO); запись конфиг-файла — этап A5 (компонент по signal_exit).
- Приёмка выполнена: tests/test_dock_state.py — 7 тестов (save base64,
  save без docks -> None, roundtrip с плавающими панелями, восстановление
  из конфига при старте, мусорный dock_state -> дефолт, closeEvent пишет
  в DTO, close без docks no-op). Живая xvfb-проба: close -> dock_state
  записан. Гейты: 528 passed, check-quality OK, mypy 14
  предсуществующих, check-docs OK.
- Критерий закрытия достигнут: раскладка переживает перезапуск (base64 в
  конфиге), мусор не ломает конфиг, старые конфиги работают.
- Осталось рукам/позже: мышинное перетаскивание доков проверяется вручную
  (нативный QDockWidget), scripted-mouse-тест не даёт добавки к
  roundtrip-тестам.

### (исходный план этапа A3, для истории)
1. Dock-панели уже перетаскиваются нативно (QDockWidget features). Проверить
   руками + scripted-mouse-тест: dock → другая зона (прикрепление), dock →
   в плавающее окно, dock на другой док (вкладки).
2. Автосохранение раскладки: в MainWindow.closeEvent —
   `self.docks.dock_state = base64(saveState().toBytes())` и сохранение в
   конфиг-файл (механизм записи — этап A5; сначала просто хранить в окне).
3. Восстановление при старте: после создания ВСЕХ доков (важно — restoreState
   до создания доков теряет их) restoreState(unbase64(dock_state)).
   Восстановление плавающих позиций: restoreDockWidget — учесть.
4. Приёмка: roundtrip-тест (save → restore на новом окне: area/floating/
   вкладки совпадают), тест «dock_state нет → дефолтная раскладка из
   widget-списка», visual smoke под xvfb → vision.
   Критерий закрытия: перетаскивание панелей работает, раскладка переживает
   перезапуск (base64 в конфиге), старые конфиги без docks работают как
   раньше.

### Этап A4. Меню панелей: добавить/удалить панель на лету — ВЫПОЛНЕН 2026-09-16
- MainWindow: build_docks_menu() в initUI (только при docks в конфиге) —
  чекбокс на каждый тип DOCK_TITLES_BY_TYPE (objectName
  docks_menu/<type>), toggled -> toggle_dock(add, type).
- toggle_dock: добавление использует существующую запись docks.widgets
  или создаёт её (зона right по умолчанию); удаление убирает запись
  из конфига и снимает панель (виджет остаётся в реестре фабрики).
  _sync_registry_fields после каждого изменения: проброс поля
  (beat/bpm/slides/waveform_info_widget) теперь РАЗЛИЧАЕТ «размещён»
  (в панели или в оверлее — общий реестр) и «убран» (None) — питфолл:
  реестр переживает удаление панели, naive-копия реестра давала висящий
  проброс в отвязанный виджет.
- Контракт набора панелей (питфолл расхождения): состав = docks.widgets
  (обновляется toggle_dock), dock_state = расположение; при рестарте
  оба передаются согласованными (closeEvent записывает оба).
- Приёмка выполнена: tests/test_docks_menu.py — 7 тестов (меню построено
  с чекбоксами, нет меню без docks, remove+re-add с переиспользованием
  виджета и пробросом состояний после, add без записи в конфиге создаёт
  запись right, add существующего no-op, рестарт с изменённым набором
  через dock_state). Гейты: 535 passed, check-quality OK, mypy 14
  предсуществующих, check-docs OK.
- Критерий закрытия достигнут: панели добавляются/удаляются из меню,
  набор переживает перезапуск через dock_state.

### (исходный план этапа A4, для истории)
1. Меню «Панели» в MainWindow (QMenuBar): для каждого DOCK_PANEL_TYPES —
   QAction с чекбоксом (отмечен = панель есть; выбор = добавить/убрать).
   QAction toggled → DockFactory.add_dock(type)/remove_dock(type).
2. Удалённые панели: removeDockWidget (не deleteLater — конфиг-строку
   widget'а из docks.widgets убираем, но виджет остаётся в памяти для
   повторного добавления в этой сессии).
3. Новые панели после add_dock: dock_state уже не соответствует текущей
   конфигурации — при следующем saveState оно перезапишется (порядок:
   add_dock → сессия → closeEvent → dock_state сохранён с новой панелью).
4. Приёмка: offscreen-тесты (add_dock добавляет панель и registry-запись,
   remove_dock убирает, toggle через QAction меняет набор доков), тест
   «перезапуск с изменённым набором: набор восстанавливается из нового
   dock_state».
   Критерий закрытия: панели добавляются/удаляются из меню, набор
   переживает перезапуск через dock_state.

### Этап A4.5. Редактор оверлея: секции и виджеты в приложении — ВЫПОЛНЕН 2026-09-16
- `ui/main/overlay_editor.py`: OverlayEditorModel (Qt-free: move/add/
  remove_widget по area-ссылкам, add_section (vbox|hbox|grid, вложенная в
  секцию, grid-родитель получает row=len(areas)/column=0), remove_section
  (запрещено при виджетах), rename_section (обновляет ссылки виджетов),
  iter_area_refs рекурсивно; ExceptionOverlayEditor на неизвестные
  имена) + OverlayEditorController (QObject: enter/commit/cancel,
  working-copy deepcopy DTO, eventFilter — MouseButtonPress на виджете
  -> QDrag с MIME application/x-showtime-overlay-widget, Drop на секции
  -> move_widget; рамки: area.debug=True + AcceptDrops в edit mode).
- MainWindow: rebuild_overlay(overlay_config) — снятие старого оверлея со
  стека (без удаления, виджеты в реестре фабрики), построение нового,
  _sync_registry_fields; apply_overlay_config (DTO + rebuild).
  Контроллер хранится как window._overlay_editor (создаётся в тестах/позже
  — пункт меню «Редактировать оверлей» встраивается в UI на этапе A7/A6).
- Питфоллы dump: OverlayConfigSchema.dump отдаёт styles/sizing: null —
  строгая схема при load отвергает null; сериализация обязана прогонять
  через ComponentConfigSchema._drop_none (используется в commit).
  Питфолл commit: пересборка окна — ДО _stop, только с DTO (dict не имеет
  .layout — AttributeError).
- Приёмка выполнена: tests/test_overlay_editor.py — 19 тестов (модель:
  move/add/remove widget, неизвестные секции -> ошибка, add_section
  vbox/hbox + дубликаты, rename обновляет ссылки, remove с виджетами
  запрещён, dump->load roundtrip, deepcopy-изоляция; контроллер:
  рамки+AcceptDrops в режиме, drop переставляет виджет, cancel
  восстанавливает исходник и снимает рамки, commit обновляет DTO окна
  и даёт валидный dict). Живая xvfb-проба: enter -> drop -> commit,
  DTO окна обновлён. Гейты: 554 passed, check-quality OK, mypy 14
  предсуществующих.
- Критерий закрытия: состав секций и положение виджетов оверлея меняются
  в приложении (модель+контроллер проверены), сериализация в конфиг
  готова (commit -> dict); вход из меню — вместе с записью в файл (A5)
  и пунктами меню (A6/A7 финализация).
- НЕ вошло (сознательно, минимальный срез): тулбар-ручки на виджетах
  (удаление/добавление через меню секции) — меню действий редактора
  добавляется следующим этапом вместе с пунктом входа; drag только
  внутри оверлея (как в плане).

### (исходный план этапа A4.5, для истории)
1. Режим редактирования оверлея (edit mode): вход из меню «Вид» →
   «Редактировать оверлей» (или шорткат). В режиме:
   - секции оверлея подсвечиваются рамкой (debug-режим AreasLayout уже
     рисует рамки — переиспользовать);
   - каждый виджет показывает тулбар-ручки: перетащить (в другую секцию),
     удалить из секции, меню секции (добавить виджет / добавить вложенную
     секцию vbox|hbox|grid / удалить секцию / переименовать).
2. Модель оверлея = конфиг MainUILayoutConfig (уже декларативный: areas,
   вложенные layout'ы). Правки в режиме применяются К DTO-копии; кнопка
   «Готово» → сериализация в конфиг (этап A5 — общий механизм записи),
   «Отмена» → откат к исходной раскладке (пересоздание оверлея из
   неснятого DTO).
3. Drag виджета между секциями: Qt-носители не нужны (AreasLayout не
   QDockWidget) — свой мини-DnD: QDrag с type-идентификатором виджета,
   drop-зоны — секции (AcceptDrops на AreasLayout в edit mode). Движение
   только ВНУТРИ оверлея (в доки и обратно — НЕ в этой итерации; чтобы
   перетащить в панель — удалить из оверлея и добавить в dock через меню
   «Панели», и наоборот).
4. Реализация: `ui/main/overlay_editor.py` — контроллер режима (по
   образцу TagsController/FullscreenController): держит edit-флаг,
   working-copy DTO, методы add_section/remove_section/move_widget/
   add_widget_to_section. MainWindow делегирует; Overlay/AreasLayout
   получает флаг edit_mode (AcceptDrops + рамки) — production-рендер
   оверлея не меняется, когда флаг снят.
5. Приёмка: Qt-free unit-тесты working-copy (add/move/remove на DTO,
   сериализация roundtrip), offscreen-тесты (edit mode: рамки секций
   отрисованы, drop виджета в другую секцию переставляет area-ссылку,
   откат восстанавливает исходную раскладку), visual smoke → vision.
   Критерий закрытия: пользователь в запущенном приложении меняет состав
   секций и положение виджетов оверлея, результат сохраняется в конфиг
   (после A5) и восстанавливается при перезапуске.

### Этап A5. Автосохранение раскладки в конфиг-файл — ВЫПОЛНЕН 2026-09-16
- `config/config.py`: Config хранит config_file_path; метод
  save_docks_layout(component_name, dock_state, overlay_visible) —
  правка ТОЛЬКО секции main_window.docks указанного компонента в сыром
  JSON (json.load -> setdefault-правка -> ConfigDataSchema().load
  валидация -> json.dump); все ошибки (OSError/JSONDecodeError/
  ValidationError/прочее) логируются warning'ом и НЕ роняют выход.
- `component.py` (MainUIComponent): поля config_path (str|None) и
  _layout_save_config (Config|None) — по умолчанию None; метод
  save_layout_to_config() (guard'ы: нет пути/нет docks/нет Config ->
  тихий возврат; dock_state берётся из window.config.docks, записанного
  closeEvent'ом окна).
- `host/components.py`: create_component пробрасывает config_path и
  _layout_save_config компоненту с атрибутом config_path
  (duck-typing hasattr — без привязки к классу).
- `host/host.py`: on_exit (aboutToQuit + signal_exit) после stop()
  вызывает save_layout_to_config у компонентов, где он есть
  (broad-except с логированием — выход не роняется).
- Приёмка выполнена: tests/test_config_layout_save.py — 7 тестов
  (END STATE: dock_state/overlay_visible в JSON после сохранения, файл
  валиден; правится только указанный компонент; ошибка валидации
  (monkeypatch ConfigDataSchema.load) — файл не тронут; отсутствующий
  файл — без падения; Host-путь: closeEvent -> save_layout_to_config
  -> dock_state в файле; без config_path — no-op). Живая xvfb-проба:
  Components(host) -> window.close -> save -> JSON валиден.
  Гейты: 561 passed, check-quality OK, mypy 14 предсуществующих,
  check-docs OK.
- Критерий закрытия достигнут: раскладка (панели + видимость оверлея)
  переживает перезапуск; правки редактора оверлея (A4.5 commit) идут в
  конфиг при закрытии окна; конфиг валиден; старые конфиги не тронуты.
- Питфолл тестов: components[1] (metadata_json) требует path —
  минимальный конфиг без него невалиден (Missing data for required
  field); «неизвестные секции» на уровне components строгая схема
  отвергает — неизменность сторонних секций проверяется на чужом
  компоненте/нижних уровнях.

### (исходный план этапа A5, для истории)
1. Запись конфига из запущенного приложения: место записи — сам файл
   config_file_path (args.config_file_path). Варианты:
   а) Config/Host не знает о файле → пробросить путь в MainUIComponent
   (конфиг уже хранит имя компонента; путь к файлу — в DTO? Или как
   init-параметр Config → Host → компоненту);
   б) минимально: MainUIComponent хранит путь к конфигу (Config кладёт
   `args.config_file_path` в component.config или отдельное поле) —
   простой механизм.
2. Сериализация: обновить в сыром JSON ТОЛЬКО секцию ui_main-компонента
   (json.load → правка → ConfigDataSchema().load(валидация) → json.dump) —
   не пересобирать весь конфиг типизированно (потеря неизвестных секций).
   Сохраняется: docks.dock_state (base64 saveState), docks.overlay_visible
   (bool), редактированный оверлей (layout/widgets из A4.5 — вместо
   старого оверлея в main_window).
3. Тайминг сохранения: closeEvent окна → сигнал → компонент → запись файла
   (до signal_exit/host shutdown); или QTimer debounce при move/resize дока —
   решаем минимально: только на закрытие окна; выход из edit mode оверлея
   («Готово») сохраняет сразу.
4. Приёмка: END STATE-тест (запустили с docks, передвинули панель,
   закрыли — в JSON-файле dock_state изменился; файл остаётся валидным
   конфигом — ConfigDataSchema().load проходит; мусорный dock_state →
   restoreState False → дефолтная раскладка, конфиг не ломается; после
   A4.5: правка оверлея → в JSON изменился layout ui_main).
   Критерий закрытия: раскладка (панели + оверлей) переживает перезапуск,
   конфиг валиден, старые конфиги не тронуты.

### Этап A6. Формы в панелях и модальные формы — ВЫПОЛНЕН 2026-09-16
- `ui/main/form_panels.py`: SlideMetadataForm (BaseLayoutWidget) —
  теги (editable QComboBox, «a, b  z» -> ["a","b","z"]) + оценка
  (QComboBox «—»/1..10, None не меняет поле) + «Сохранить» через
  set_save_callback (окно подключает push_slide_metadata);
  on_slide_metadata(None) очищает форму. Реестры FORM_PANEL_TYPES/
  FORM_TITLES — точка расширения новыми формами.
- Конфиг: MainUIWidgetType.SLIDE_METADATA_FORM (панель/оверлей/модально
  — место показа определяется конфигом), заголовок панели «Метаданные
  слайда» в DOCK_TITLES_BY_TYPE; OverlayFactory — ветка создания.
- MainWindow: slide_metadata_form_widget (cast-поле), set_save_callback
  в init_main_view и _sync_registry_fields (после rebuild_overlay тоже),
  slide_metadata.setter пробрасывает метаданные в форму;
  _form_shows_tags() — панель XOR оверлей (подъём по parentWidget-цепочке:
  форма в секции оверлея парентится к AreasLayout, не к Overlay — питфолл
  naive parent()-проверки); show_tags_dialog подавляет модальный путь,
  когда форма размещена (панель или оверлей).
- Приёмка выполнена: tests/test_form_panels.py — 10 тестов (форма:
  заполнение, apply с сохранением тегов+оценки, no-op без метаданных/
  колбэка; размещение: панель (спай сигнала signal_set_slide_metadata),
  оверлей (цепочка родителей), модальный fallback, подавление модального
  из панели и оверлея, rebuild_overlay пересинхронизирует форму).
  Гейты: 571 passed, check-quality OK, mypy 14 предсуществующих,
  check-docs OK.
- Критерий закрытия достигнут: form-панель работает в dock/оверлее и
  сохраняется в dock_state как обычная панель; неразмещённые формы
  работают модально как раньше.

### (исходный план этапа A6, для истории)
1. Реестр DOCK_PANEL_TYPES расширяем: form-панель (QPlainTextEdit JSON
   текущего слайда / теги / оценка — пока ЕДИНСТВЕННАЯ form-панель, не
   фреймворк). Кандидаты: «метаданные слайда» (editable JSON/ключ-значение
   текущего slide_metadata), «оценка слайда» (кнопки-рейтинг).
2. Каждая form-панель — QDockWidget с существующими/новыми виджетами;
   запись через существующие каналы (push_slide_metadata уже есть,
   vote-диалог → панель).
3. МОДАЛЬНЫЙ режим форм: форма, не помещённая ни в dock-панель, ни в
   оверлей, открывается как сейчас — модальный диалог (диалоги тегов/
   оценки: tags_input_dialog, geometry_memo). Механизм: у каждой формы
   есть место показа по умолчанию «modal»; dock-панель и оверлей —
   явные альтернативы. Выбор места: место в docks.widgets / overlay.widgets
   (панель/оверлей) → встраивается; отсутствует в обоих → существующий
   модальный вызов (show_tags_dialog/vote_slide не меняются, если форма
   не размещена).
4. Приёмка: offscreen-тесты (панель отражает slide_metadata, правка →
   push_slide_metadata уходит в канал — spy на сигнал компонента; форма
   без размещения → вызывается модальный путь — spy на диалог; форма с
   размещением → модальный путь НЕ вызывается); visual smoke.
   Критерий закрытия: хотя бы одна form-панель работает и сохраняется
   в dock_state как обычная панель; неразмещённые формы работают модально
   как раньше.

### Этап A7. Документация и финализация части A — ВЫПОЛНЕН 2026-09-16
1. docs/usage/configuration/components/ui/main (ru+en):
   - новая подсекция `docks`: поля widgets (type/area/tab_with/floating/
     size), dock_state (base64 saveState, приоритет над widgets, мусор
     игнорируется), fullscreen_default (clean|panels), overlay_visible;
     меню «Панели», действия шорткатов, формы в панелях/модально;
   - таблица виджетов + секция `slide_metadata_form` (панель/оверлей/
     модально, линк metadata_control);
   - таблица действий: +enter_fullscreen_clean/enter_fullscreen_panels/
     toggle_overlay, enter_fullscreen — вариант из fullscreen_default.
2. Гейт: check-docs OK, audit-en-docs (ui/main en FULL 441/459 — полный
   перевод), pytest 571 passed, mypy 14 предсуществующих,
   check-quality OK.
Критерий закрытия: доки описаны ru+en, гейты чисто.

### (исходный план этапа A7, для истории)
1. docs/usage/components/ui/main (ru+en): секция docks — схема конфига
   (MainUIDockWidgetConfig поля, fullscreen_default, overlay_visible),
   поведение (перетаскивание/вкладки/плавающие), dock_state (base64,
   приоритет, когда перезаписывается), меню «Панели» и «Вид», ДВА
   полноэкранных режима, отключение оверлея, редактор оверлея (edit mode),
   формы: панель vs оверлей vs модально.
2. Шорткаты: enter_fullscreen_clean/enter_fullscreen_panels/toggle_overlay/
   edit_overlay — в ALLOWED_ACTIONS + таблицы ru+en в том же проходе
   (check-docs сверяет автоматически).
3. Гейт: check-docs.py, полный pytest/mypy/pylint E/W.
Критерий закрытия: доки описаны в документации ru+en, гейты чисто.

### ЧАСТЬ B. Редактор конфига (после части A)

### Этап A8. Контекстное меню, окно конфигурации из приложения, «Применить» — ВЫПОЛНЕН 2026-09-16
- `ui/main/context_menu.py`: build_context_menu — Панели (чекбоксы,
  общий toggle_dock), Режим показа (fullscreen clean/panels, exit,
  оверлей-чекбокс, «Редактировать оверлей…» — edit mode A4.5),
  «Открыть конфигурацию…». MainWindow: CustomContextMenuPolicy +
  customContextMenuRequested -> show_context_menu (правая кнопка на
  окне/дисплее).
- open_config_editor(): немодальный ConfigEditorWindow поверх главного
  (лениво, повторный вызов — raise+activate); модель мягко из файла
  (битый конфиг — пустая схема + warning, как в run_config_editor);
  default_save_path = config_path; тайтл «(запущено приложение)».
- «Применить к приложению»: ConfigEditorWindow.apply_to_window
  (динамический атрибут, standalone-редактор кнопки не имеет) ->
  MainWindow.apply_config(data): ConfigDataSchema().load -> поиск
  ui_main-компонента -> apply display (set_display_config),
  overlay (apply_overlay_config), docks (снос текущих + создание по
  widgets + restore dock_state + overlay_visible), shortcuts
  (ShortcutEngine._config = новый, create_shortcuts пересобирает
  дерево — питфолл: повторный вызов без сброса _roots плодил дубли).
  Связи и другие компоненты не трогаются (hot reload — бэклог).
  Применение НЕ пишет файл (запись — Save; автосохранение при закрытии
  окна запишет dock_state поверх — раскладка новее, это корректно).
- Питфоллы: (1) StrEnum ComponentType после load приходит как str —
  сравнение str(component.type) != "ui_main", не .value; (2) виджет из
  снятого оверлея мог быть удалён C++ — _registry_or_none ловит
  RuntimeError от parentWidget; (3) mypy на динамические атрибуты
  ConfigEditorWindow (apply_to_window) — type: ignore[assignment] в
  месте установки.
- Шорткат open_config_editor в ALLOWED_ACTIONS + таблицы hotkeys ru+en
  (немодальное окно конфигурации; контекстное меню дублирует действия).
- Приёмка выполнена: tests/test_context_menu_config.py — 11 тестов
  (меню собирается с пунктами, чекбоксы отражают набор доков,
  пункт редактора оверлея; окно конфигурации из модели файла — кнопка
  «Применить» есть, переиспользование окна, битый конфиг — мягко,
  standalone без кнопки; apply: docks+overlay обновлены, шорткаты
  пересобраны, файл не пишется, dump roundtrip). Живая xvfb-проба:
  меню, окно редактора, Применить меняет docks. Гейты: 581 passed,
  check-quality OK, mypy 14 предсуществующих, check-docs OK.
- ФИКС A8 от 2026-09-16 (по traceback из живого запуска на pics-конфиге,
  где секции `docks` нет вовсе — только display/shortcuts/overlay):
  (1) меню «Панели» не строилось (build_docks_menu выходил при
  docks is None), а пункт контекстного меню «Панели → …» падал на
  `assert self.config.docks is not None` в toggle_dock — исключение
  в Qt-слоте тонет в stderr, пункт выглядел просто мёртвым. Секция
  теперь создаётся лениво: `MainWindow.ensure_docks_config()`
  (MainUIDocksConfig + `self.docks = self._dock_factory.docks` +
  setDockNestingEnabled; None — если у окна нет main_window-конфига,
  тогда no-op с debug-логом), меню-бар строится при наличии
  main_window-конфига, контекстное меню без него панели не предлагает.
  (2) `_restore_dock_state` читал `self.config` — при «Применить» это
  СТАРЫЙ DTO (`self.config = main_window` присваивается позже), поэтому
  apply с docks на окно без docks падал, а при наличии старой секции
  восстанавливал СТАРЫЙ dock_state (проба: старый = панель плавающая,
  новый = прикреплённая — после apply оставалась плавающей). Теперь
  секция передаётся аргументом. (3) Семантика «секции docks нет в новом
  конфиге» = панели и их запись не меняются (apply переносит старую
  секцию в новый DTO — иначе живой набор панелей остался бы без
  конфиг-записи и A5 не сохранил бы раскладку). Тесты:
  tests/test_docks_lazy_config.py (11), в test_docks_menu.py контракт
  «без docks меню не строится» заменён на «меню строится, чекбоксы
  сняты». Живая xvfb-проба на showtime-config.pics.json: панель BPM из
  контекстного меню создана и видна, секция docks с записью появилась,
  dock_state записан при закрытии окна.

### Этап A9. Панель-контейнер: панели с вкладками (QTabWidget) — ВЫПОЛНЕН 2026-09-16
- DTO: MainUIDockPanelConfig (id/title/area/tab_with/floating/size,
  tabs — типы вкладок); MainUIDocksConfig.panels (widgets остался как
  легаси-вход). tab_with теперь ссылка на id панели — решено сохранить
  ОБА механизма: dock-вкладки МЕЖДУ панелями (tabifyDockWidget) и
  внутрипанельные вкладки (QTabWidget, «панель = контейнер»).
- Схема: MainUIDockPanelConfigSchema + panels (load_default=list);
  post_load: миграция легаси widgets -> панели (id = type.value, tabs =
  [type], tab_with переносится — id синтезированной панели = type.value,
  старые ссылки и СТАРЫЙ dock_state валидны без миграции конфигов);
  валидация: уникальность id, tabs не пуст, тип не дублируется между
  панелями. Кросс-валидация overlay vs docks.panels/widgets (один тип
  не может жить и в оверлее, и в панели) — data.py
  _validate_widget_placement (строгая схема отвергает весь конфиг).
- DockFactory переписан: panels (id -> QDockWidget) + docks
  (type.value -> панель-хозяин, ключи = реестр фабрики виджетов —
  window.docks и меню продолжают работать по типам); add_panel/
  remove_panel/add_tab/remove_tab (последняя вкладка = панель удалена),
  panel_id_for_type; dock_widgets из реестра по ключам docks.
  Питфоллы: (1) remove_panel обязан МУТИРОВАТЬ self.docks (window.docks —
  та же ссылка, переприсваивание оставляло окно со старым набором);
  (2) вкладки QTabWidget — child внутреннего stack: removeTab/снятие
  панели требуют setParent(window)+hide ДО замены содержимого дока,
  иначе C++ сносит виджет, нужный повторному добавлению.
- MainWindow: toggle_dock — ленивое создание панели (id = type.value,
  1 вкладка, зона right), добавление типа, числящегося за панелью
  конфига, возвращает вкладку в неё; снятие чистит tabs панели в DTO
  (пустая панель удаляется из конфига). _apply_docks_config сносит
  панели по списку factory.panels. remove_dock/add_dock/
  available_widget_configs удалены (не использовались).
- Приёмка: tests/test_dock_panels.py — 12 (схема: load/roundtrip/миграция/
  миграция пропускается при заданных panels; валидация (а)(в)+id; overlay
  vs docks — panels и легаси-widgets, разъезд проходит). Обновлены
  test_dock_factory (панельный API, мульти-вкладка, add/remove_tab,
  легаси dock_state restore), test_docks_menu/test_docks_lazy_config
  (контракт на panels), test_form_panels/test_main_window_docks
  (реестр вместо dock.widget()). Живая xvfb-проба на pics-конфиге:
  легаси-панели + toggle, dock_state при закрытии; панель-контейнер
  2->3 вкладки, снятие, dock_state roundtrip. Гейты: 626 passed
  (1 тайминговый флаки test_timeline_time_based), check-quality OK,
  mypy 14 предсуществующих, check-docs OK.
- Критерий закрытия достигнут: конфиг с panels строит панели-контейнеры
  с вкладками; старые конфиги (widgets) работают без правки, старый
  dock_state восстанавливается.

### (исходный план этапа A9, для истории)
Согласовано 2026-09-16: (1) панели — самостоятельные сущности с id
(вариант «панель = контейнер»); (2) раскладка внутри панели — вкладки
(QTabWidget); (3) уникальность «один экземпляр на тип» сохраняется
(тип живёт не более чем в одной панели или одной секции оверлея;
реестр фабрики и проброс состояний не меняются).
1. DTO (`dto/component/ui/main/config.py`): `MainUIDockPanelConfig`
   (id: str, title: str | None — дефолт из заголовков вкладок,
   area: MainUIDockArea, tab_with: str | None — id панели, с которой
   стартовать dock-вкладкой, floating: bool | None, size: int | None,
   tabs: list[MainUIWidgetType]); `MainUIDocksConfig.panels:
   list[MainUIDockPanelConfig] = []` — старое `widgets` остаётся в DTO
   и схеме (только как вход для миграции).
   Решено: ОБА механизма вкладок живут вместе — dock-вкладки панелей
   (tab_with, tabifyDockWidget) и внутрипанельные вкладки (QTabWidget,
   «панель = контейнер нескольких виджетов»).
2. Схема (`config/component/ui/main/schema.py`):
   MainUIDockPanelConfigSchema + Nested-список `panels` в
   MainUIDocksConfigSchema (load_default=list). Легаси-миграция на load
   (post_load docks-схемы): если panels пуст и widgets не пуст — синтез
   панелей по одному на запись widgets (id = type.value, title/area/
   tab_with/floating/size переносятся, tabs = [type]). tab_with ссылался
   на type.value, а id синтезированной панели = type.value — старые
   ссылки остаются валидными. Внутрипанельные вкладки — QTabWidget,
   синтез строго «1 запись widgets = 1 панель с 1 вкладкой».
   Следствие: objectName панели `dock/<id>` совпадает со старым
   `dock/<type>` — СТАРЫЙ dock_state восстанавливается без миграции
   (главный критерий совместимости).
   Валидация: (а) тип встречается не более одного раза во всех tabs;
   (б) тип из panels.tabs не присутствует и в overlay.widgets —
   расширение `_validate_ui_widgets` (data.py); (в) tabs не пуст
   (пустая панель не имеет смысла — QDockWidget с пустым QTabWidget).
3. DockFactory: `create_docks` строит панели из `panels` (widgets
   больше не читается — миграция на load схемы). Панель = QDockWidget
   с QTabWidget (tabsClosable НЕТ — закрытие вкладки через меню, не
   крестиком; movable вкладок — False до появления DnD).
   API: add_panel(panel_config), remove_panel(id),
   add_tab(panel_id, widget_type), remove_tab(panel_id, widget_type)
   (снятие последней вкладки = remove_panel). dock_widgets() и
   _registry_or_none переосмыслить: «виджет размещён в доке» = тип
   входит в tabs какой-либо живой панели (индекс type -> panel_id).
4. MainWindow: build_docks_menu/toggle_dock/ensure_docks_config
   переписываются на панельную семантику (детали — этап A10); в A9
   минимально: меню чекбоксами по вкладкам работает как раньше
   (панель на тип, синтезированная), dock_state/restore/save по
   objectName `dock/<id>`.
5. Приёмка: схема-тесты (roundtrip panels; legacy-конфиг с widgets →
   синтез; dock_state старого формата restore по objectName; валидация
   (а)-(в) отклоняет), offscreen-тесты фабрики (панель с двумя
   вкладками, add/remove_tab, снятие последней → панель исчезла,
   виджет пережил удаление панели — питфолл remove_dock), живая
   xvfb-проба на pics-конфиге (панель BPM старым конфигом, dock_state
   восстановлен). Критерий закрытия: конфиг с panels строит панели с
   вкладками; старые конфиги (widgets) работают без правки.

### Этап A10. Меню панелей: добавление/удаление панелей и вкладок — ВЫПОЛНЕН 2026-09-16
- `ui/main/docks_menu.py`: fill_panels_menu — общий строитель меню-бара и
  контекстного меню: подменю на каждую живую панель (objectName
  `docks_panel/<id>` на menuAction!) с чекбоксами всех типов виджетов
  (отмечен = вкладка в панели; toggled -> add_tab_to_panel/toggle_dock off)
  и пунктом «Убрать панель» (docks_panel_remove/<id> -> remove_dock_panel);
  ниже — плоские чекбоксы ещё не размещённых типов (toggle_dock лениво
  создаёт панель с одной вкладкой). Питфоллы: (1) setObjectName вешается
  на sub.menuAction(), не на QMenu — иначе поиск по objectName не находит
  подменю; (2) состояние чекбокса ставится ДО подключения toggled, иначе
  программный setChecked триггерит добавление/удаление.
- MainWindow.build_docks_menu: меню строится один раз, содержимое
  пересобирается на aboutToShow (чекбоксы всегда отражают текущий набор;
  два места правки меню сведены к одному).
- MainWindow: add_tab_to_panel(panel_id, type) — вкладка в панель +
  синхронно в docks.panels[i].tabs; remove_dock_panel(panel_id) — панель
  целиком + чистка конфига (виджеты остаются в реестре). apply_config
  (A8) уже работает по панелям (переписан в A9).
- Доки ru+en (ui/main docks): panels (id/tabs/title/area/tab_with —
  вкладки МЕЖДУ панелями vs вкладки ВНУТРИ панели), widgets объявлен
  устаревшим форматом с автопереходом; меню панелей; форма-размещение
  ссылается на docks.panels[*].tabs. check-docs OK.
- Приёмка: tests/test_panels_menu.py — 7 (подменю отражает вкладки;
  добавление/снятие вкладки чекбоксом синхронно с конфигом; снятие
  последней вкладки удаляет панель из конфига; «Убрать панель»; aboutToShow
  пересборка; контекстное меню — тот же строитель). Обновлены
  test_docks_menu (подменю-структура + _open_panels_menu через
  aboutToShow.emit()), test_docks_lazy_config (emit перед поиском
  actions), test_context_menu_config (панельное подменю). Живая
  xvfb-проба: подменю панели, добавление вкладки чекбоксом (3 в QTabWidget,
  конфиг синхронен), пересборка меню, «Убрать панель», ленивая панель,
  dock_state при закрытии. Гейты: 633 passed (1 тайминговый флаки
  test_timeline_time_based), check-quality OK, mypy 14 предсуществующих,
  check-docs OK.
- Критерий закрытия достигнут: панель наполняется вкладками и удаляется
  из меню в запущенном приложении, состав сохраняется в конфиг (A5) и
  восстанавливается.

### (исходный план этапа A10, для истории)
1. Меню «Панели» (menu-бар + контекстное меню, context_menu.py):
   - подменю на каждую живую панель: чекбоксы по всем типам реестра
     (отмечен = вкладка в панели; выбор = add/remove_tab), пункт
     «Убрать панель»;
   - НЕТ «Новая панель…»: панель создаётся лениво — выбор
     не-размещённого типа создаёт панель «<заголовок типа>» с одной
     вкладкой (семантика прежнего toggle_dock, ничего нового для
     пользователя).
2. toggle/add-tab: добавление вкладки в существующую панель — правка
   docks.panels (tabs), перестроение ТОЛЬКО этой панели (remove_panel +
   add_panel — раскладка прочих панелей сохраняется; питфолл:
   restoreState после изменения набора objectName молча съедает
   раскладку — dock_state держать в DTO согласованным, при перестроении
   панели восстанавливать её положение из текущего saveState ДО снятия).
   Приёмка конфиг-записи: docks.panels.
3. apply_config (A8): _apply_docks_config сносит/строит по panels;
   семантика «секции docks нет в новом конфиге» — как в ФИКСЕ A8.
4. Доки ru+en (ui/main docks-секция: panels, вкладки, миграция
   widgets → панели) в том же проходе (check-docs).
5. Приёмка: тесты меню (подменю панелей, чекбоксы вкладок, добавление
   вкладки в существующую панель, снятие последней вкладки → панель
   исчезла, apply_config), живая xvfb-проба. Критерий закрытия: в
   запущенном приложении панель наполняется вкладками из меню,
   состав сохраняется в конфиг (A5) и восстанавливается.

### Этап B1. Тулбар movable + dock_state редактора
1. Тулбар (`editor_window.py:48-69`): setMovable(True) +
   setAllowedAreas (Top|Bottom|Left|Right), objectName у тулбара
   (обязателен для saveState), вынести в `toolbar.py` (редактор 217 строк
   — не раздувать), тулбары тоже попадают в saveState.
2. `editor.dock_state` в EditorSectionSchema (data.py:24-44, validate —
   строка/base64): сохранение через saveState() при закрытии редактора,
   восстановление restoreState() после создания всех доков; None =
   дефолтная раскладка. Секция editor — правильное место для раскладки
   редактора (служебная, рантайм не читает).
3. Приёмка: Qt-тесты offscreen (тулбар movable, allowedAreas, saveState/
   restoreState roundtrip через окно), visual smoke → vision.
   Критерий закрытия: тулбар перетаскивается мышью к сторонам, после
   перезапуска редактора позиция восстанавливается.

### Этап B2. Док-панель «Редактирование компонента»
1. Переиспользовать декларативные FIELD_SPECS из `component_form.py`:
   выделить Qt-free сборщик полей, чтобы диалог и док-панель строили
   ОДНУ форму (без копии логики; JSON-секция и patterns-редактор — те же
   правила блокировки accept/ошибок).
2. `component_dock.py`: QDockWidget с формой компонента, синхронизация с
   выделенным узлом сцены (сигнал selection_changed из EditorScene —
   проверить, есть ли; иначе добавить). Изменения применяются к модели
   по кнопке «Применить» (не на каждый keystroke), rebuild сцены.
   Модальный диалог остаётся как альтернатива (двойной клик/меню узла).
3. Панель добавляется в окно, участвует в saveState (objectName), доступна
   через меню «Панели» (как в A4 — тот же паттерн меню).
4. Приёмка: тесты (форма в доке строится по FIELD_SPECS, apply → модель
   изменилась, невалидные данные не применяются); visual smoke → vision.
   Критерий закрытия: панель прикрепляется к сторонам, склеивается с
   другими доками, открепляется в плавающее окно; правки через панель
   попадают в сцену и в сохранённый конфиг.

### Этап B3. Документация и финализация части B
1. docs/usage/config-editor (ru+en): раздел про панели и editor.dock_state.
2. check-docs.py, полный гейт (pytest/mypy/pylint E/W).
Критерий закрытия: гейты чисто, документация описывает editor.dock_state.

## Отложено / устаревшее (старый TODO, проверять при воспроизведении)
- сделать зеркало на github для того чтобы хостить сгенерированную документацию
  — ВЫПОЛНЕНО (mkdocs-material + GitHub Pages, scripts/build-docs.sh).
- прикрепить ранер для gitflic — ВЫПОЛНЕНО (docker-агент, gitflic-ci.yaml,
  docs/dev/howto/gitflic-runner).
- Несколько листов слайдов в слайдстриме (сортировка по тегам + хуки).
- Добавление метаданных слайда для выбранного слайдстрима.
- Прогрессбар для выбранного битстрима.
- Панель выбора активного битстрима.
- Панель выбора активного слайдстрима.
  (Предупреждение: пункты старого анализа могли уже устареть после рефакторингов —
  воспроизводить перед исправлением; часть перекрывается dock-панелями п.1.)
- WASAPI loopback (Windows) — не начат (согласовано: отложен; блокер —
  ucrtbase wine, см. docs сборки wine).
- ФИКС петли slides_source (2026-09-16): слайдстрим запрашивал `get_slides`
  на КАЖДОЕ состояние `READY`, а источник эмитит `READY` дважды с разным
  смыслом — как ответ на `get_state` и по завершении каждого обхода → петля
  `READY -> get_slides -> READY` (живая проба: 3909 обходов папки за 3 с,
  3908 доставок списка). Список теперь запрашивается один раз за сессию
  (`BaseSlidesStreamComponent._slides_requested`; перезапрос — публичный
  `request_slides()`), убран диагностический `logger.info("_load")` из
  folder-источника. Регрессия: `tests/test_slides_source_loop.py` — метрика
  END STATE по счётчику обходов `_load` и доставок `signal_slides` (с петлёй
  данные доезжали корректно, поэтому ловится только по числу обходов);
  доки `slides_source/folder` ru+en дополнены пунктом о единственном запросе.
- Гипотеза «скрипт on_after_metadata_loaded.script.py крутится в бесконечном
  цикле» — ОБЪЯСНЕНА и закрыта фиксом петли slides_source (2026-09-16, пункт
  выше): хук дёргается на каждую доставку списка слайдов
  (`on_signal_slides_source_slides` -> `load_metadata` -> ответ метаданных ->
  `on_after_metadata_loaded`), а список доставлялся на КАЖДЫЙ обход папки
  (проба: 3908 доставок за 3 с). После фикса — один запрос слайдов, один
  запрос метаданных, один вызов хука за те же 3 с (проба на pics-конфиге);
  скрипт при этом исполняется корректно, сам цикл к нему отношения не имел.
