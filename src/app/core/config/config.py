from dataclasses import dataclass
from marshmallow import Schema, fields, post_load

config = {
    "source": "/home/aromanov/Telegram Desktop/ChatExport_2025-01-29/photos/",
    "default_extensions": [
        "jpg",
        "jpeg",
        "png",
        "gif",
        "bmp",
        "tiff",
        "tif",
    ],
    "tick_delta": 0.1,
    "bpm": 60,
    "patterns": {
        "p1": [1, 0, 0],
        "p2": [1, 0, 0, 0],
        "p3": [1, 1, 0, 0],
        "p4": [1, 0, 1, 0],
    },
    "filter": {
        "expression": {
            "operator": ">",
            "arguments": [
                {
                    "operator": "load_from_context",
                    "arguments": ["beat.pattern_accent"],
                },
                0,
            ],
        }
    },
    "timeline": {"flow": ["p1", "p2", "p3", "p4"]},
}


class ConfigSchema(Schema):
    source = fields.String()

    @post_load
    def load_params(self, data, **kwargs):
        return Config(**data)


@dataclass
class Pattern:
    name: str
    structure: list[int]


@dataclass
class Config:
    source: str
    default_extensions: list[str]
    tick_delta: float
    bpm: float
    patterns: list[Pattern]
