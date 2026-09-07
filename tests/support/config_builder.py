import json
from types import SimpleNamespace

from app.lib.args.logging_level import LoggingLevel


def make_args(config_file_path):
    return SimpleNamespace(
        config_file_path=config_file_path,
        logging_level=LoggingLevel.ERROR,
        gui=False,
    )


def write_config(tmp_path, components, connections):
    cfg = {"components": components, "connections": connections}
    path = tmp_path / "showtime-config.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    return str(path)
