from .stop_process import StopProcessData
from .host_ready import HostReadyData
from .create_component import CreateComponentData
from .register_component import RegisterComponentData
from .connect import ConnectData

from .redirect import RedirectData
from .print import PrintData
from .beat import BeatData
from .slides_source import (
    SlidesSourceReadyData,
    SlidesSourceSlidesRequestData,
    SlidesSourceSlidesResponseData,
)
from .slide import SlideData
from .send_retry import SendRetryData

from .beats_stream_control import (
    BeatsStreamControlStatusUpdatedData,
    BeatsStreamControlActionData,
    BeatsStreamControlSetBpmData,
    BeatsStreamControlBpmUpdatedData,
    BeatsStreamControlGetStateData,
    BeatsStreamControlStateData,
)
from .slides_stream_control import (
    SlidesStreamControlActionData,
    SlidesStreamControlGetStateData,
    SlidesStreamControlStateData,
)

MessageData = (
    StopProcessData
    | HostReadyData
    | CreateComponentData
    | RegisterComponentData
    | ConnectData
    | RedirectData
    | PrintData
    | BeatData
    | SlidesSourceReadyData
    | SlidesSourceSlidesRequestData
    | SlidesSourceSlidesResponseData
    | SlideData
    | SendRetryData
    | BeatsStreamControlStatusUpdatedData
    | BeatsStreamControlActionData
    | BeatsStreamControlSetBpmData
    | BeatsStreamControlBpmUpdatedData
    | BeatsStreamControlGetStateData
    | BeatsStreamControlStateData
    | SlidesStreamControlActionData
    | SlidesStreamControlGetStateData
    | SlidesStreamControlStateData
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
    "SlidesSourceReadyData",
    "SlidesSourceSlidesRequestData",
    "SlidesSourceSlidesResponseData",
    "SlideData",
    "SendRetryData",
    "MessageData",
    "BeatsStreamControlStatusUpdatedData",
    "BeatsStreamControlActionData",
    "BeatsStreamControlSetBpmData",
    "BeatsStreamControlBpmUpdatedData",
    "BeatsStreamControlGetStateData",
    "BeatsStreamControlStateData",
    "SlidesStreamControlActionData",
    "SlidesStreamControlGetStateData",
    "SlidesStreamControlStateData",
]
