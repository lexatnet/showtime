from .stop_process import StopProcessData
from .host_ready import HostReadyData
from .create_component import CreateComponentData
from .register_component import RegisterComponentData

from .redirect import RedirectData
from .print import PrintData

MessageData = (
    StopProcessData
    | HostReadyData
    | CreateComponentData
    | RegisterComponentData
    | RedirectData
    | PrintData
)

__all__ = [
    "StopProcessData",
    "HostReadyData",
    "CreateComponentData",
    "RegisterComponentData",
    "RedirectData",
    "PrintData",
    "MessageData",
]
