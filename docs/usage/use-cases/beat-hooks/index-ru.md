[Select Language](index.md)
[Руководство пользователя](../../index-ru.md) >
[Сценарии использования](../index-ru.md) >
[Реакция на биты: скрипты-хуки](index-ru.md)


# Реакция на биты: скрипты-хуки

Цель: менять поведение показа при получении битов — например, переключать
слайды только на сильную долю.

По умолчанию (без хука) `slides_stream` переходит к следующему слайду на
каждый принятый бит. Хук `on_recept_beat` позволяет это поведение
переназначить: скрипт сам решает, переключать ли слайд и когда.

## Хук `on_recept_beat`

В конфигурации компонента `slides_stream`:

```json
{
  "type": "slides_stream",
  "name": "main-slide-stream",
  "hooks": {
    "on_recept_beat": "</home/user/bin/showtime/on_recept_beat.script.py>"
  }
}
```

Содержимое скрипта — только на сильную долю таймлайна:

```python
log("on_recept_beat SCRIPT BEGIN")

var_origin = load_from_context("beat.origin")
var_source = load_from_context("beat.source")
var_accent = load_from_context("beat.pattern_accent")

# Решение — по виду и источнику бита, а не по акценту: у распознанного бита
# нет паттерна, а его pattern_accent — энергия онсета (клампится в 1 и
# проходит проверку accent == 1). Сильная доля по-прежнему accent == 1.
if var_origin != "timeline":
    log("Beat skipped: origin=" + var_origin + ", source=" + var_source)
elif var_accent < 1:
    log("Beat skipped: weak part, source=" + var_source)
else:
    log("Strong beat: source=" + var_source)
    set_next_slide()
    emit_current_slide()

log("on_recept_beat SCRIPT END")
```

(это рабочий пример из комплекта — `on_recept_beat.script.py` в репозитории).

Проверка `var_origin != "timeline"` здесь не лишняя даже при `react_to`:
фильтр компонента отсекает источники целиком, а хук решает про каждый бит —
и распознанный бит с энергией онсета 1.0 иначе прошёл бы как «сильная доля».
При нескольких таймлайнах `origin` у них одинаковый, и различить их можно
только по `beat.source`.

В контексте скрипта доступны значения принятого бита: `beat.pattern_id`,
`beat.pattern_name`, `beat.pattern_part` (доля позиции бита в паттерне),
`beat.pattern_accent` (нормированная сила акцента, `(0, 1]`), `beat.origin`
(вид бита: `timeline` — бит сетки, `audio` — распознанный удар) и
`beat.source` (имя компонента-источника). Полный список
функций (`get_slides`, `set_slides`, `display_next_slide`, ...) и другие хуки
(`on_after_metadata_loaded`, `on_prediction`) описаны на странице компонента
[`slides_stream`](../../configuration/components/slides_stream/base/index-ru.md).

Какие источники вообще доходят до хука, задаёт поле `react_to` компонента
`slides_stream`: по умолчанию — все подключённые, списком имён — только
выбранные, `[]` — ни один (хук тогда не вызывается вовсе).

## Песочница

Скрипты исполняются в песочнице с ограниченным контекстом:

- запрещены f-строки, доступ к атрибутам (`x.y`) и имена вне контекста;
- локальные переменные объявляются с префиксом `var_`;
- скрипт — прямолинейный код: `def` запрещён, циклы и `if` разрешены.

Редактировать хуки удобно прямо в редакторе схемы: форма компонента
открывает редактор скрипта с подсветкой и живой проверкой
([Редактор конфигурации](../../config-editor/index-ru.md)).

## Хук `on_prediction` — предсказание следующего слайда

`on_prediction` вызывается после показа очередного слайда и позволяет
подсказать кандидатов на следующий показ — UI заранее декодирует их в
фоновом потоке, и переключение происходит мгновенно:

```python
var_slides = get_slides()
var_bpa = load_from_context("beat.pattern_accent")
if var_bpa > 0.5:
    predict([var_slides[1], var_slides[2]])
else:
    predict([var_slides[0]])
```

Без хука предсказывается следующий слайд плейлиста.

## Что должно произойти

1. На слабые биты в лог пишется `Beat skipped`, слайд не меняется.
2. На сильную долю слайд переключается и передаётся в окно.
3. Ошибка в скрипте (например, запрещённая конструкция) видна в логе
   и в живой проверке редактора — показ не падает.
