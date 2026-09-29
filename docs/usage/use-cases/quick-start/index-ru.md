[Select Language](index.md)
[Руководство пользователя](../../index-ru.md) >
[Сценарии использования](../index-ru.md) >
[Быстрый старт](index-ru.md)


# Быстрый старт

Цель: показывать картинки из папки на весь экран с переключением клавишами.
Минимальный набор — три компонента:

- [`slides_source_folder`](../../configuration/components/slides_source/folder/index-ru.md) — читает слайды из папки;
- [`slides_stream`](../../configuration/components/slides_stream/base/index-ru.md) — управляет порядком и переключением;
- [`ui_main`](../../configuration/components/ui/main/index-ru.md) — окно отображения и горячие клавиши.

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
      "type": "slides_stream",
      "name": "main-slide-stream"
    },
    {
      "type": "ui_main",
      "name": "main-ui",
      "main_window": {
        "shortcuts": [
          { "trigger": "Right", "action": "display_next_slide" },
          { "trigger": "Left", "action": "display_previous_slide" },
          { "trigger": "Ctrl+F", "action": "toggle_fullscreen" },
          { "trigger": "Space", "action": "toggle_pause" }
        ]
      }
    }
  ],
  "connections": [
    { "protocols": ["slides_source"], "sources": ["main-slides-source"], "targets": ["main-slide-stream"] },
    { "protocols": ["slides_stream"], "sources": ["main-slide-stream"], "targets": ["main-ui"] },
    { "protocols": ["slides_stream_control"], "sources": ["main-ui"], "targets": ["main-slide-stream"] }
  ]
}
```

Значения в угловых скобках (`</home/user/photos/>`) — замените на свои пути.
Полный список действий горячих клавиш — в разделе
[Клавиши быстрого доступа](../../hotkeys/index-ru.md).

## Запуск

```bash
./run.sh -c my-config.json
```

(или другой способ запуска вашей установки; параметр `-c` описан в
[Аргументы командной строки](../../cmd-args/index-ru.md)).

## Что должно произойти

![Главное окно: слайд и оверлей](../../../images/screenshot-main-window.png)

1. Открывается окно с первым слайдом из папки.
2. `Right` / `Left` переключают слайды, `Space` ставит показ на паузу,
   `Ctrl+F` переключает полноэкранный режим.
3. Никаких ошибок в логе. Если окно пустое — проверьте, что `path`
   указывает на папку с изображениями и что связь `slides_source`
   соединила источник со слайдстримом.

## Что добавить дальше

- `metadata_json` — рейтинги и теги слайдов ([Конфигурация](../../configuration/index-ru.md));
- `beats_stream_timeline` — автоматическое переключение слайдов по битам
  ([Слайд-шоу под музыку](../slides-with-music/index-ru.md));
- оверлей-виджеты (`slides_stream_info`, счётчики) в `ui_main`
  ([Компонент `ui_main`](../../configuration/components/ui/main/index-ru.md)).
