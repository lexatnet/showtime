import os


def get_files(path, extensions_filter=None):
    result = []
    ext_filter = [f".{ext}" for ext in (extensions_filter or [])]
    # pylint: disable-next=unused-variable
    for folder, sub_folders, filenames in os.walk(path):
        for filename in filenames:
            if len(ext_filter) > 0 and os.path.splitext(filename)[1] not in ext_filter:
                continue
            result.append(os.path.join(folder, filename))
    return result


__all__ = [
    "get_files",
]
