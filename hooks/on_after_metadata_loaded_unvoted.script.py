log("on_after_metadata_loaded_unvoted SCRIPT BEGIN")

var_slides = []
for var_slide in get_slides():
    var_rate = get_slide_rate(var_slide)
    # слайд считается непроголосованным, если оценки нет или она нулевая
    if not var_rate:
        var_slides = var_slides + [var_slide]

var_slides = shuffling(var_slides)
set_slides(var_slides)


log("on_after_metadata_loaded_unvoted SCRIPT END")
