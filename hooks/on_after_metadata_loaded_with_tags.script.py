log("on_after_metadata_loaded_with_tags SCRIPT BEGIN")

# слайд попадает в плейлист только если у него есть хотя бы один из этих тегов
REQUIRED_TAGS = ["good"]

var_slides = []
for var_slide in get_slides():
    var_tags = get_slide_tags(var_slide)
    if not var_tags:
        continue

    for var_tag in var_tags:
        if var_tag in REQUIRED_TAGS:
            var_slides = var_slides + [var_slide]
            break

var_slides = shuffling(var_slides)
set_slides(var_slides)


log("on_after_metadata_loaded_with_tags SCRIPT END")
