[Select Language](index.md)
[Руководство пользователя](../index-ru.md) >
[Конфигурация](index-ru.md)


- [Компоненты / Components](components/index-ru.md) — каталог компонентов и их настройки

## Конфигурация

Конфигурационный файл хранит настройки приложения и реализован на базе формата `JSON`.

Вы можете хранить несколько конфигурационных файлов и запускать приложение с необходимыми настройками в зависимости от потребностей.

## Структура

на верхнем уровне конфигурация содержит 2 основные секции:
- `components` - содержащая настройки компонентов
- `connections` - содержащая описание связей между компонентами

Необязательные служебные секции:
- `editor` - служебные данные редактора схемы (позиции блоков, тема);
- `ui` - настройки интерфейса приложения (язык).

```json
{
  "components": [
    {
      ...
    },
    ...
    {
      ...
    }
  ],
  "connections": [
    {
      ...
    },
    ...
    {
      ...
    }
  ],
  "ui": { "language": "ru" }
}
```

### Язык интерфейса

Секция `ui.language` задаёт язык интерфейса приложения и редактора схемы:

- `"en"` — английский, **дефолт** (секция отсутствует или поле пусто); английские тексты зашиты в код;
- `"ru"` — русский (переводы в комплекте, `locale/ru/...`).

Другое значение — ошибка валидации конфигурации. Язык применяется при запуске (переключение на живом приложении не предусмотрено — измените конфиг и перезапустите приложение).

### Настройки компонентов

В общем виде конфигурация каждого компонента представляет объект, и содержит 2 обязательных поля

- `type` - тип компонента
- `name` - уникальное имя компонента

остальные поля зависят от типа компонента

```json
{
  "type": "<component-type>",
  "name": "<component-name>",
  ...
}
```

Доступные типы компонентов(`<component-type>`):

- [`slides_source_folder`](components/slides_source/folder/index-ru.md) - источник слайдов из папки на диске
- [`metadata_json`](components/metadata/json/index-ru.md) - источник метаданных слайдов из `json`-файла
- [`beats_stream_timeline`](components/beats_stream/timeline/index-ru.md) - поток битов на основе таймлайна
- [`slides_stream`](components/slides_stream/base/index-ru.md) - поток слайдов, управляемый битами
- [`audio_stream`](components/audio_stream/index-ru.md) - биты из захваченного аудио (BPM, акценты, огибающая)
- [`ui_main`](components/ui/main/index-ru.md) - графический интерфейс приложения
- [`monitor_logger`](components/monitor/logger/index-ru.md) - мониторинг, записывающий события в лог

### Настройки связей

В общем виде конфигурация каждой связи представляет объект, и содержит 3 обязательных поля

- `protocols` - список протоколов передачи данных
- `sources` - список имён компонентов из которых исходят связи
- `targets` - список имён компонентов в которые входят связи

```json
{
  "protocols": ["<protocol>", ...],
  "sources": ["<component-name>", ...],
  "targets": ["<component-name>", ...]
}
```

По протоколу каждый компонент может выступать как источник(`source`) данных, как получатель(`target`) данных, либо в зависимости от протокола и тем и другим. Это определяется реализацией компонента.

Направление проверяется при загрузке конфигурации и в редакторе схемы: если компонент поставлен не в ту сторону, конфиг не загрузится, а ошибка укажет запись и протокол. Например, для `audio_control` источник — всегда UI, а `audio_stream` — приёмник:

```
connections[9].protocols.audio_control: 'main-audio-stream' can only be a target of 'audio_control'; move it to targets
```

Редактор схемы предлагает в диалоге связи только протоколы, допустимые для выбранной пары и направления.

Доступные протоколы(`<protocol>`):

| протокол | источник → получатель | назначение |
|---|---|---|
| `beats_stream` | битстрим → слайдстрим, UI, монитор | поток битов |
| `beats_stream_control` | UI → битстрим | управление: запуск/остановка, установка BPM |
| `beats_stream_timeline_control` | UI → битстрим | управление таймлайном: переключение битов и паттернов, сброс прогресса |
| `slides_source` | слайдстрим ← источник слайдов | передача списка слайдов |
| `slides_stream` | слайдстрим → UI | поток слайдов |
| `slides_stream_control` | UI → слайдстрим | управление: следующий/предыдущий слайд |
| `metadata_control` | слайдстрим, UI → метаданные | чтение/запись метаданных слайдов |
| `audio_control` | UI → audio_stream | управление аудиозахватом: start/stop, источник, чувствительность, огибающая |
| `host` | хост приложения | служебный протокол |

### Схема типовых связей

На примере связей из `showtime-config.example.json` взаимодействие компонентов выглядит так:

```mermaid
flowchart LR
    subgraph Sources["Источники данных"]
        SS["slides_source_folder<br/>main-slides-source"]
        MD["metadata_json<br/>main-metadata"]
        BT["beats_stream_timeline<br/>main-beats-stream"]
    end

    subgraph Core["Обработка"]
        SLS["slides_stream<br/>main-slide-stream"]
    end

    subgraph Consumers["Потребители"]
        UI["ui_main<br/>main-ui"]
        MON["monitor_logger<br/>beat-stream-monitor"]
    end

    SS -->|slides_source| SLS
    BT -->|beats_stream| SLS
    BT -->|beats_stream| UI
    BT -->|beats_stream| MON

    SLS -->|slides_stream| UI
    SLS -->|slides_stream| MON

    UI -->|slides_stream_control| SLS
    UI -->|beats_stream_control| BT
    UI -->|beats_stream_timeline_control| BT

    UI -->|metadata_control: запрос/ответ| MD
    SLS -->|metadata_control: запрос/ответ| MD
```

Так, для работы схемы из примера конфигурации слайдстрим (`main-slide-stream`) должен быть связан как получатель с компонентами-источниками слайдов (`slides_source`), битов (`beats_stream`) и метаданных (`metadata`), а также передавать поток слайдов (`slides_stream`) в `ui_main`. Интерфейс (`main-ui`) в свою очередь отправляет управление в слайдстрим и битстрим по управляющим протоколам.

## Визуальное редактирование схемы

Настраивать компоненты и связи можно визуально — в [редакторе схемы](../config-editor/index-ru.md) (режим запуска `-e` / `--edit`).