[Select Language](index.md)
[Руководство пользователя](../../index-ru.md) >
[Сценарии использования](../index-ru.md) >
[Слайд-шоу под музыку](index-ru.md)


# Слайд-шоу под музыку

Цель: слайды переключаются в ритме музыки, играющей в системе.
Добавляем к «быстрому старту» два компонента:

- [`audio_stream`](../../configuration/components/audio_stream/index-ru.md) — захватывает аудио
  (выходной микс системы) и выделяет из него биты и акценты;
- [`monitor_logger`](../../configuration/components/monitor/logger/index-ru.md) — необязательный,
  пишет поток битов в лог (удобно проверить, что биты вообще идут).

Потребители (`slides_stream`, `ui_main`) работают с `audio_stream` по тому же
протоколу `beats_stream`, что и с таймлайном — слайдстрим менять не нужно.

## Конфигурация

```json
{
  "components": [
    {
      "type": "slides_source_folder",
      "name": "main-slides-source",
      "path": "</home/user/photos/>"
    },
    {
      "type": "audio_stream",
      "name": "main-audio-stream",
      "source": "pulse",
      "device": null
    },
    {
      "type": "slides_stream",
      "name": "main-slide-stream"
    },
    {
      "type": "ui_main",
      "name": "main-ui",
      "main_window": {
        "shortcuts": [
          { "trigger": "Space", "action": "toggle_pause" },
          { "trigger": "Right", "action": "display_next_slide" }
        ],
        "overlay": {
          "widgets": [
            { "type": "beat_info", "area": "top-left" },
            { "type": "spacer", "area": "top-left" },
            { "type": "bpm_info", "area": "top-right", "sizing": { "horizontal": "maximum", "vertical": "maximum" } },
            { "type": "spacer", "area": "bottom-right" },
            { "type": "waveform_info", "area": "bottom-right", "sizing": { "horizontal": "maximum", "vertical": "maximum" } }
          ],
          "layout": {
            "type": "grid",
            "rows": [ { "row": 0, "stretch_factor": 1 }, { "row": 1, "stretch_factor": 3 } ],
            "columns": [ { "column": 0, "stretch_factor": 1 }, { "column": 1, "stretch_factor": 3 } ],
            "areas": [
              { "name": "top-left", "row": 0, "column": 0, "layout": { "type": "hbox" } },
              { "name": "top-right", "row": 0, "column": 1, "layout": { "type": "vbox", "nested": { "alignment": ["top","right"] } } },
              { "name": "bottom-right", "row": 1, "column": 1, "layout": { "type": "vbox", "nested": { "alignment": ["bottom","right"] } } }
            ]
          }
        }
      }
    }
  ],
  "connections": [
    { "protocols": ["slides_source"], "sources": ["main-slides-source"], "targets": ["main-slide-stream"] },
    { "protocols": ["beats_stream"], "sources": ["main-audio-stream"], "targets": ["main-slide-stream", "main-ui"] },
    { "protocols": ["slides_stream"], "sources": ["main-slide-stream"], "targets": ["main-ui"] },
    { "protocols": ["slides_stream_control"], "sources": ["main-ui"], "targets": ["main-slide-stream"] },
    { "protocols": ["beats_stream_control"], "sources": ["main-ui"], "targets": ["main-audio-stream"] }
  ]
}
```

По умолчанию (без хука) слайды переключаются на каждый бит. Хуком
`on_recept_beat` можно переключать реже — например, только на сильную долю:
см. [Реакция на биты: скрипты-хуки](../beat-hooks/index-ru.md).

## Что должно произойти

![Слайд и оверлей: биты, BPM, осциллограмма](../../../images/screenshot-main-window.png)

1. Запустите музыку в любом плеере системы — `audio_stream` анализирует
   выходной микс, отдельного входа в приложение не нужно.
2. Оверлей показывает биты (`beat_info`), измеренный BPM (`bpm_info`) и
   осциллограмму (`waveform_info`).
3. Нажмите `Space` (старт/пауза) — по каналу `beats_stream_control`
   включается и захват аудио.

## Если что-то не так

- Оверлей пуст, осциллограмма — прямая линия: никто не нажал `Space` —
  захват не стартует сам, его запускает `toggle_pause`.
- «Тишина» при играющей музыке: проверьте, что `device` указывает на
  monitor-порт (`null` — выходной микс sink'а по умолчанию; микрофон
  подойдёт только если поёт вслух вся комната). Список устройств:
  `pactl list short sources`; в редакторе конфигурации есть кнопки
  `Обновить` и `Проверить`.
- Хотите вместо живого звука фиксированный темп — используйте
  [`beats_stream_timeline`](../../configuration/components/beats_stream/timeline/index-ru.md)
  вместо `audio_stream` (пример в `showtime-config.example.json`).
