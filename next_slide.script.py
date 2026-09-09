log("next_slide SCRIPT BEGIN")

reset_pattern_progress()
if get_status() != "in_progress":
    display_next_slide()

log("next_slide SCRIPT END")
