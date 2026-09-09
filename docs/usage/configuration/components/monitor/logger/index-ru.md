[Select Language](index.md)
[Руководство пользователя](../../../../index-ru.md) >
[Конфигурация](../../../index-ru.md) >
[Компоненты](../../index-ru.md) >
[monitor](../index-ru.md) >
[Компонент `monitor_logger`](index-ru.md)


# Компонент `monitor_logger`

Представляет собой компонент мониторинга: подписывается на сигналы связанных компонентов и записывает их в лог приложения.

Компонент не имеет параметров конфигурации. Подключается в секции `connections` как получатель(`target`) данных, например по протоколу `beats_stream`:

```json
{
  "type": "monitor_logger",
  "name": "beat-stream-monitor"
}
```

## `type`

Тип компонента. Общее поле для настройки всех компонентов, указывающее тип компонента. Для данного типа компонента: `monitor_logger`

## `name`

Уникальное имя настраиваемого компонента. Используется в секции настройки связей между компонентами.

## Схема связей

Монитор подключается как получатель(`target`) данных по всем потоковым протоколам:

```mermaid
flowchart LR
    BT["beats_stream_timeline"] -->|beats_stream| MON["monitor_logger"]
    SSS["slides_source_folder"] -->|slides_source| MON
    SLS["slides_stream"] -->|slides_stream| MON
```

## Пример конфигурации:

```json
{
  "type": "monitor_logger",
  "name": "beat-stream-monitor"
}
```