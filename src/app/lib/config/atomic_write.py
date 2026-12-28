"""Атомарная запись JSON-конфигурации.

Обрыв записи (питание, kill, диск) не должен оставлять пользователю
полузаписанный конфиг: файл либо старый целиком, либо новый целиком.
Поэтому запись идёт в temp-файл рядом с целевым, с `fsync` перед
подменой и `os.replace` в конце; temp удаляется при любой ошибке.
"""

import json
import os
import tempfile
from pathlib import Path


def write_json_atomic(path: str | os.PathLike[str], data: object) -> None:
    """Записать `data` как JSON в `path` атомарно.

    Args:
        path: целевой файл; каталог должен существовать.
        data: сериализуемый объект (пишется с `indent=2`, `ensure_ascii=False`).

    Raises:
        OSError: каталог недоступен для записи, диск полон и т. п.
        TypeError: `data` не сериализуется в JSON.
    """
    target = Path(path)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            # mkstemp создаёт файл 0600 — сохраняем права исходного конфига
            os.chmod(tmp_path, target.stat().st_mode & 0o777)
        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


__all__ = ["write_json_atomic"]
