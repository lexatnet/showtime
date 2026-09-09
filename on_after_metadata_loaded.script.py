log("on_after_metadata_loaded SCRIPT BEGIN")

var_slides = []
for var_slide in get_slides():
    var_rate = get_slide_rate(var_slide)
    var_ext = [var_slide]
    if var_rate:
        var_ext = var_ext * var_rate

    var_slides = var_slides + var_ext

var_slides = shuffling(var_slides)
set_slides(var_slides)


log("on_after_metadata_loaded SCRIPT BEGIN")
