[Select Language](index.md)
[Руководство пользователя](../../../../index-ru.md) >
[Конфигурация](../../../index-ru.md) >
[Компоненты](../../index-ru.md) >
[metadata](../index-ru.md) >
[Компонент  `metadata_json`](index-ru.md)

# Компонент  `metadata_json`

Представляет собой простой источник метаданных, размещенных в файловой системе.


```json
{
  "type": "metadata_json",
  "name": "<component-name>",
  "path": "<path-to-metadata-file>"
}
```

## `type`

Тип компонента. Общее поле для настройки всех компонентов, указывающее тип компонента. Для данного типа компонента: `metadata_json` 

## `name`

Уникальное имя настраиваемого компонента. Используется в секции настройки связей между компонентами.

## `path`

Путь до `JSON`-файла, содержащего метаданные слайдов.

## Формат файла метаданных

Файл метаданных представляет собой `JSON`-массив объектов слайдов. Каждый объект описывает один слайд и определяется его идентификатором (`id` - путь до файла слайда).

```json
[
  {
    "id": "<path-to-slide-file>",
    "tags": ["<tag-1>", "<tag-2>"],
    "rate": <rate>
  }
]
```

Поля объекта:
- `id` - путь до файла слайда, которому принадлежат метаданные;
- `tags` - список тегов слайда (необязательное поле);
- `rate` - числовая оценка слайда (необязательное поле).

Файл метаданных используется компонентами `slides_stream` (для чтения при построении очереди слайдов) и `ui_main` (для отображения и редактирования тегов и оценок).

Жизненный цикл метаданных слайда:

```mermaid
flowchart LR
    FILE["showtime-metadata.json<br/>(--metadata)"] -->|загрузка| MD["metadata_json"]
    MD -->|metadata_control: get| SLS["slides_stream<br/>очередь: rate-взвешивание"]
    MD -->|metadata_control: get/set| UI["ui_main<br/>теги и оценка (V, T)"]
    UI -->|"push_slide_metadata:<br/>set → запись в файл"| MD
    MD -.->|сохранение| FILE
```

Схема связей (по протоколу `metadata_control` провайдер — объект контроля, потребители — источники запросов):

```mermaid
flowchart LR
    MD["metadata_json<br/>провайдер метаданных (target)"]

    SLS["slides_stream (source)"] ---|metadata_control: запрос/ответ| MD
    UI["ui_main (source)"] ---|metadata_control: запрос/ответ| MD
```

По умолчанию путь к файлу метаданных задается аргументом командной строки `--metadata` (см. [аргументы командной строки](../../../../cmd-args/index-ru.md)).

## Пример конфигурации:

```json
{
  "type": "metadata_json",
  "name": "my-metadata",
  "path": "/home/someuser/showtime-metadata.json"
}
```