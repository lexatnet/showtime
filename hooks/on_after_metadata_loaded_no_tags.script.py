log("on_after_metadata_loaded_no_tags SCRIPT BEGIN")

# слайды с любым из этих тегов не попадают в плейлист
EXCLUDE_TAGS = ["bad"]

var_slides = []
for var_slide in get_slides():
    var_tags = get_slide_tags(var_slide)
    if not var_tags:
        var_slides = var_slides + [var_slide]
        continue

    var_excluded = False
    for var_tag in var_tags:
        if var_tag in EXCLUDE_TAGS:
            var_excluded = True
            break

    if not var_excluded:
        var_slides = var_slides + [var_slide]

var_slides = shuffling(var_slides)
set_slides(var_slides)


log("on_after_metadata_loaded_no_tags SCRIPT END")
