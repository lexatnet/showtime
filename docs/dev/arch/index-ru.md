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
- **`Components`** — создаёт компоненты по `config.components` (тип → класс через `Components._map`), разрешает имена.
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

## Внутреннее устройство ui_main

- `MainWindow` владеет состоянием окна (отображение, статус, метаданные слайда — единственный источник); `MainUIComponent` читает/пишет метаданные напрямую через окно, без дублирующего хранилища.
- Диалоги тегов и оценки, подсказки тегов и геометрия диалогов вынесены в `TagsController` (`tags_controller.py`); чистая логика подсказок — Qt-free `TagsSuggestionsStore` (`tags/suggestions.py`).
- Построение оверлея из конфига — `OverlayFactory`, горячие клавиши — `ShortcutEngine` с белым списком `ALLOWED_ACTIONS`: `action` из конфига резолвится через `getattr` только среди разрешённых методов окна, имя вне списка — warning и пропуск.