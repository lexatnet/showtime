[Select Language](index.md)

# Компонент  `slides_stream`

Представляет собой компонент, предоставляющий поток слайдов, управляемый битами.

Компонент не содержит собственных настроек слайдов и битов, а получает их от связанных компонентов. Поэтому он должен быть связан в секции `connections` с компонентами:

- [`beats_stream`](../../beats_stream/index-ru.md) - источник битов, по которым переключаются слайды;
- [`slides_source`](../../slides_source/index-ru.md) - источник списка слайдов;
- [`metadata`](../../metadata/index-ru.md) - источник метаданных слайдов (для хуков и построения очереди).

Поток слайдов передается в [`ui_main`](../../ui/main/index-ru.md) по протоколу `slides_stream`, а управление (следующий/предыдущий слайд) принимается по протоколу `slides_stream_control`.

Схема связей:

```mermaid
flowchart LR
    SSS["slides_source_folder"] --|slides_source| SL[slides_stream]
    BT["beats_stream_timeline"] --|beats_stream| SL
    MD["metadata_json"] ---|metadata_control: запрос/ответ| SL

    SL --|slides_stream| UI[ui_main]
    UI --|slides_stream_control| SL
```


```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_after_metadata_loaded": "<path-to-script>.py",
    "on_recept_beat": "<path-to-script>.py"
  }
}
```

## `type`

Тип компонента. Общее поле для настройки всех компонентов, указывающее тип компонента. Для данного типа компонента: `slides_stream` 

## `name`

Уникальное имя настраиваемого компонента. Используется в секции настройки связей между компонентами.

## Поведение по умолчанию

При отсутствии хука `on_recept_beat` на каждый принятый бит происходит переход к следующему слайду и его передача в `ui_main`.

## `hooks`

Секция, содержащая настройки скриптов, позволяющая вмешиваться в процесс функционирования компонента на различных этапах его жизненного цикла.

Хуки представляют собой пути к Python-скриптам (`.py`). Скрипты выполняются с ограниченным контекстом: доступны только имена из контекста выполнения и пустые `__builtins__`.

Для собственных (локальных/промежуточных) переменных внутри скрипта используйте префикс `var_`. Это ограничивает доступ к произвольным конструкциям языка — в скрипте можно пользоваться только функциями, переданными в контекст (см. список ниже), а собственные переменные объявляются через `var_`, что даёт необходимую гибкость: любые имена с префиксом `var_` разрешены и не требуют передачи в контекст.

Доступные функции контекста скриптов:

- `load_from_context(name)` - получить значение из контекста хука (например `beat.pattern_accent`);
- `get_slides()` - получить текущий список слайдов;
- `set_slides(slides)` - установить список слайдов;
- `get_slide_metadata(slide)` - получить метаданные слайда;
- `get_slide_rate(slide)` - получить оценку слайда;
- `get_slide_tags(slide)` - получить теги слайда;
- `shuffling(sequence)` - перемешать последовательность;
- `set_next_slide()` - перейти к следующему слайду;
- `emit_current_slide()` - передать текущий слайд в `ui_main`;
- `log(data)` - записать сообщение в лог.

### `on_after_metadata_loaded`

Вызывается после загрузки метаданных. Может быть использован для изменения очереди слайдов.

пример:
```python
var_slides = []
for var_slide in get_slides():
    var_rate = get_slide_rate(var_slide)
    var_ext = [var_slide]
    if var_rate:
        var_ext = var_ext * var_rate

    var_slides = var_slides + var_ext

var_slides = shuffling(var_slides)
set_slides(var_slides)
```

### `on_recept_beat`

Вызывается при получении `Beat`. Может быть использован для изменения поведения при получении `Beat`.

В контексте дополнительно доступны значения бита: `beat.pattern_id`, `beat.pattern_name`, `beat.pattern_part` (доля позиции бита в паттерне, дробь в диапазоне `(0, 1]`), `beat.pattern_accent` (нормированная сила акцента бита, дробь в диапазоне `(0, 1]`).


Например, для выдачи слайдов не на каждый бит, а только на сильную долю:


```python
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa < 1:
    log(f"Beat skipped beat.pattern_accent = {var_bpa}")
    pass
else:
    set_next_slide()
    emit_current_slide()
```