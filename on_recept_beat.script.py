log("on_recept_beat SCRIPT BEGIN")

var_bpa = load_from_context("beat.pattern_accent")
if var_bpa < 1:
    log("Beat skipped: beat.pattern_accent < 1")
    pass
else:
    set_next_slide()
    emit_current_slide()

log("on_recept_beat SCRIPT END")
