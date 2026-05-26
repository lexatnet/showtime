# Компонент  `slides_stream`

Предтавляет собой компонент предосталяющий поток слайдов.
зависит от компонентов и должен быть связан с компонентами:

[`beats_stream`](../../beats_stream/index-ru.md)
[`slides_source`](../../slides_source/index-ru.md)



```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_after_metadata_loaded": "/home/user/bin/showtime/on_after_metadata_loaded.py",
    "on_recept_beat": "/home/user/bin/showtime/on_recept_beat.script.py"
  }
},
```

## `type`

Тип компонента. Общее поле для настройки всех компонентов указывающее тип компонента. Для данного типа компонента: `slides_stream` 

## `name`

Уникальное имя настраиваемого компонента. Используется в секции настройки связей между компонентами.

## `path`

Путь до директории содержащей файлы слайдов.


## `slides_extensions`

настройка указывающая файлы с каким расширением следует использовать. Все остальные файлы будут игнорироваться компонентом.

список расширений слайдов по умолчанию: 
```json
["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]
```


## `hooks`

Секция содержащая настройки скриптов позволяющая вмешиваться в процесс функционирования компонента на различных этапах его жизненного цикла.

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

Вызвается при получении `Beat`. Может быть использован для изменения поведения при получении `Beat`. 


Например для выдачи слайдов не на каждый бит а только на сильную долю.


```python
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa < 1:
    log(f"Beat skipped beat.pattern_accent = {var_bpa}")
    pass
else:
    set_next_slide()
    emit_current_slide()
```