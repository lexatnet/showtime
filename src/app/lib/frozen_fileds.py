from dataclasses import fields
import logging

logger = logging.getLogger(__name__)

_FROZEN_FIELDS = "__frozen_fields"
_FROZEN_FIELDS_INITIALIZED = "__frozen_fields_initialized"
_FROZEN_INSTANCE_INITIALIZED = "__frozen_instance_initialized"


class FrozenFields:
    def __post_init__(self):
        self.__init_frozen()

    def __init_frozen(self):
        if not hasattr(self.__class__, _FROZEN_FIELDS_INITIALIZED):
            setattr(
                self.__class__,
                _FROZEN_FIELDS,
                set(
                    (f.name for f in fields(self.__class__) if f.metadata.get("frozen"))
                ),
            )
            setattr(
                self.__class__,
                _FROZEN_FIELDS_INITIALIZED,
                True,
            )
        if not hasattr(self, _FROZEN_INSTANCE_INITIALIZED):
            setattr(
                self,
                _FROZEN_INSTANCE_INITIALIZED,
                True,
            )

    def __check_frozen(self, name):
        if hasattr(self, _FROZEN_INSTANCE_INITIALIZED) and hasattr(
            self.__class__, _FROZEN_FIELDS
        ):
            if name in getattr(self.__class__, _FROZEN_FIELDS):
                raise RuntimeError(f"Field '{name}' is frozen!")

    def __setattr__(self, name, value):
        self.__check_frozen(name)
        return super().__setattr__(name, value)

    def __delattr__(self, name):
        self.__check_frozen(name)
        return super().__delattr__(name)
