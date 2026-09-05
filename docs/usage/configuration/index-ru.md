[Select Language](index.md)

## Конфигурация

Конфигурационный файл хранит настройки приложения и реализован на базе формата `JSON`.

Вы можете хранить несколько конфигурационных файлов и запускать приложение с необходимыми настройками в зависимости от потребностей.

## Структура

на верхнем уровне конфигурация содержит 2 основные секции:
- `components` - содержащая настройки компонентов
- `connections` - содержащая описание связей между компонентами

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
  ]
}
```

### Настройки коммонентов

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

- [`slides_source_folder`](components/slides_source/folder/index-ru.md)
- [`metadata_json`](components/metadata/json/index-ru.md)
- [`beats_stream_timeline`](components/beats_stream/timeline/index-ru.md)
- [`slides_stream_random`](components/slides_stream/random/index-ru.md)
- [`ui_main`](components/ui/main/index-ru.md)
- [`monitor_logger`](components/monitor/logger/index-ru.md)

### Настройки связей

В общем виде конфигурация каждого компонента представляет объект, и содержит 3 обязательных поля

- `protocols` - список протоколов
- `sources` - список имён компонентов из которых исходят связи
- `targets` - список имён компонентов в которые входят связи

остальные поля зависят от типа компонента

```json
{
  "protocols": ["<protocol>", ...],
  "sources": ["<component-name>", ...],
  "targets": ["<component-name>", ...]
}
```

Доступные протоколы(`<protocol>`):

- [`beats_stream`](index-ru.md)
- [`beats_stream_control`](index-ru.md)
- [`slides_source`](index-ru.md)
- [`metadata`](index-ru.md)
- [`slides_stream`](index-ru.md)
- [`slides_stream_control`](index-ru.md)