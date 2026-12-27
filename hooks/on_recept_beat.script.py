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
