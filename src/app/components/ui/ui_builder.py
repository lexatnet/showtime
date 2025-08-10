from app.components.component_builder import ComponentBuilder
from app.config.components.ui.params import UIType
from .main.main import MainUI


class UIBuilder(ComponentBuilder[UIType]):

    def types_map(self):
        return {
            UIType.MAIN: MainUI,
        }


__all__ = [
    "UIBuilder",
]
