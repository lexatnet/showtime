log("?????????????")

var_bpa = load_from_context("beat.pattern_accent")
if var_bpa < 1:
    log(f"Beat skipped beat.pattern_accent = {var_bpa}")
    pass
else:
    set_next_slide()
    emit_current_slide()
