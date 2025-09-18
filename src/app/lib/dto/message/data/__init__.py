from .stop_process import StopProcessData
from .host_ready import HostReadyData
from .create_component import CreateComponentData
from .register_component import RegisterComponentData
from .connect import ConnectData

from .redirect import RedirectData
from .print import PrintData
from .beat import BeatData
from .slide_source import (
    SlideSourceReadyData,
    SlideSourceSlidesRequestData,
    SlideSourceSlidesResponseData,
)
from .slide import SlideData
from .send_retry import SendRetryData

MessageData = (
    StopProcessData
    | HostReadyData
    | CreateComponentData
    | RegisterComponentData
    | ConnectData
    | RedirectData
    | PrintData
    | BeatData
    | SlideSourceReadyData
    | SlideSourceSlidesRequestData
    | SlideSourceSlidesResponseData
    | SlideData
    | SendRetryData
)

__all__ = [
    "StopProcessData",
    "HostReadyData",
    "CreateComponentData",
    "RegisterComponentData",
    "ConnectData",
    "RedirectData",
    "PrintData",
    "BeatData",
    "SlideSourceReadyData",
    "SlideSourceSlidesRequestData",
    "SlideSourceSlidesResponseData",
    "SlideData",
    "SendRetryData",
    "MessageData",
]
