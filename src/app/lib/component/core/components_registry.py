from typing import NamedTuple


class ComponentRegistryRec(NamedTuple):
    host: str
    component: str


class ComponentsRegistry:
    def __init__(self):
        self._registry: list[ComponentRegistryRec] = []
        self._hosts_map: dict[str, str] = {}

    def register_component(self, host: str, component: str):
        self._registry.append(ComponentRegistryRec(host=host, component=component))
        self._hosts_map[component] = host

    def get_component_host(self, component: str) -> str | None:
        return self._hosts_map.get(component)

    def __str__(self):
        return f"ComponentsRegistry(registry={self._registry})"

    def __repr__(self):
        return str(self)
