"""Qt-free модель редактора схемы компонентов.

Работает с сырыми JSON-словарями (как они лежат в конфиг-файле):
это гарантирует сохранность неизвестных/сложных секций при
редактировании и последующем сохранении. Валидация выполняется
схемой конфига (ConfigDataSchema) при сохранении, а не здесь.
"""

from dataclasses import dataclass

from app.lib.channel.roles import protocols_for_link
from app.lib.dto.component.component_type import ComponentType

__all__ = [
    "EditorModelError",
    "EditorModel",
    "ConnectionModel",
]


class EditorModelError(Exception):
    """Ошибка операции над моделью редактора (неизвестное имя и т.п.)."""


@dataclass
class ConnectionModel:
    """Одна запись секции connections (сырьё из конфига)."""

    protocols: list[str]
    sources: list[str]
    targets: list[str]

    def __post_init__(self) -> None:
        self.protocols = list(self.protocols)
        self.sources = list(self.sources)
        self.targets = list(self.targets)


def _component_type_of(component: dict) -> str:
    ctype = component.get("type", "")
    try:
        return ComponentType(ctype).value
    except ValueError:
        return str(ctype)


class EditorModel:
    """Компоненты + связи, операции редактирования, сериализация.

    Компоненты хранятся как сырые dict'ы; модель не пытается
    интерпретировать их секции, кроме name/type (используются
    для графа и каскадных операций).
    """

    def __init__(
        self,
        components: list[dict] | None = None,
        connections: list[ConnectionModel] | None = None,
        editor: dict | None = None,
    ) -> None:
        self._components: list[dict] = list(components or [])
        self._connections: list[ConnectionModel] = list(connections or [])
        # позиции блоков: {name: {x: float, y: float}}
        self._editor_nodes: dict[str, dict] = dict((editor or {}).get("nodes") or {})
        # тема редактора ('dark'|'light'); применяется при старте (main.py)
        self._editor_theme: str = str((editor or {}).get("theme") or "dark")

    @property
    def editor_theme(self) -> str:
        """Тема из секции editor ('dark'|'light')."""
        return self._editor_theme

    # ---------------------------- компоненты ----------------------------

    @property
    def components(self) -> list[dict]:
        return list(self._components)

    def component_names(self) -> list[str]:
        return [
            component["name"] for component in self._components if "name" in component
        ]

    def component_type(self, name: str) -> str | None:
        for component in self._components:
            if component.get("name") == name:
                return _component_type_of(component)
        return None

    def find_component(self, name: str) -> dict:
        for component in self._components:
            if component.get("name") == name:
                return component
        raise EditorModelError(f"Unknown component: {name}")

    def component_exists(self, name: str) -> bool:
        return name in self.component_names()

    def add_component(self, component: dict) -> None:
        """Добавить компонент (сырой dict с полями name/type)."""
        name = component.get("name")
        if not name:
            raise EditorModelError("Component requires a 'name'")
        if self.component_exists(name):
            raise EditorModelError(f"Component already exists: {name}")
        self._components.append(dict(component))

    def rename_component(self, old_name: str, new_name: str) -> None:
        """Переименовать компонент, обновив ссылки в связях."""
        if new_name == old_name:
            return
        if not new_name:
            raise EditorModelError("New name must not be empty")
        if self.component_exists(new_name):
            raise EditorModelError(f"Component already exists: {new_name}")
        component = self.find_component(old_name)
        component["name"] = new_name
        for connection in self._connections:
            connection.sources = [
                new_name if source == old_name else source
                for source in connection.sources
            ]
            connection.targets = [
                new_name if target == old_name else target
                for target in connection.targets
            ]

    def remove_component(self, name: str) -> None:
        """Удалить компонент каскадно: убрать его из всех связей.

        Связь без источников или без приёмников удаляется целиком.
        """
        self.find_component(name)
        self._components = [
            component for component in self._components if component.get("name") != name
        ]
        for connection in list(self._connections):
            connection.sources = [s for s in connection.sources if s != name]
            connection.targets = [t for t in connection.targets if t != name]
            if not connection.sources or not connection.targets:
                self._connections.remove(connection)

    # ------------------------------ связи -------------------------------

    @property
    def connections(self) -> list[ConnectionModel]:
        return list(self._connections)

    def connections_between(self, source: str, target: str) -> list[ConnectionModel]:
        """Записи connections, связывающие пару.

        Учет direction-less не выполняется: источник и приёмник различаются.
        """
        return [
            connection
            for connection in self._connections
            if source in connection.sources and target in connection.targets
        ]

    def update_component(self, name: str, component: dict) -> None:
        """Заменить содержимое компонента (кроме имени — через rename)."""
        self.find_component(name)
        stored = dict(component)
        stored["name"] = name
        index = next(i for i, c in enumerate(self._components) if c.get("name") == name)
        self._components[index] = stored

    def add_connection(
        self, protocols: list[str], sources: list[str], targets: list[str]
    ) -> ConnectionModel:
        """Добавить запись связи с проверкой существования компонентов."""
        for name in sources + targets:
            self.find_component(name)
        connection = ConnectionModel(
            protocols=list(protocols), sources=list(sources), targets=list(targets)
        )
        self._connections.append(connection)
        return connection

    def remove_connection(self, connection: ConnectionModel) -> None:
        self._connections.remove(connection)

    def links(self) -> list[tuple[str, str, list[str]]]:
        """Плоский список рёбер графа (source, target, protocols).

        Развёрнутый так же, как это делает Linker.
        """
        edges: list[tuple[str, str, list[str]]] = []
        for connection in self._connections:
            for source in connection.sources:
                for target in connection.targets:
                    edges.append((source, target, connection.protocols))
        return edges

    def add_link(
        self, source: str, target: str, protocols: list[str]
    ) -> ConnectionModel:
        """Создать связь пары как отдельную запись connections."""
        return self.add_connection(protocols, [source], [target])

    def allowed_protocols(self, source: str, target: str) -> list[str]:
        """Протоколы, допустимые для пары source -> target в этом направлении.

        Роли компонентов берутся из ``channel/roles`` — того же источника,
        по которому валидируется конфиг и работают компоненты, поэтому
        диалог связи не предлагает заведомо нерабочих протоколов.
        """
        source_type = _component_type_of(self.find_component(source))
        target_type = _component_type_of(self.find_component(target))
        return [
            protocol.value for protocol in protocols_for_link(source_type, target_type)
        ]

    def connection_for_link(self, source: str, target: str) -> ConnectionModel | None:
        """Первая запись connections, содержащая пару (для редактирования)."""
        matching = self.connections_between(source, target)
        return matching[0] if matching else None

    def set_link_protocols(
        self, source: str, target: str, protocols: list[str]
    ) -> None:
        """Задать протоколы связи пары.

        Меняет протоколы первой записи, содержащей пару; если запись
        разделяемая (несколько пар), её другие рёбра тоже изменятся —
        протоколы общие на запись connections.
        """
        connection = self.connection_for_link(source, target)
        if connection is None:
            raise EditorModelError(f"No link {source} -> {target}")
        connection.protocols = list(protocols)

    def remove_link(self, source: str, target: str) -> None:
        """Убрать связь пары.

        Записи, содержащие пару, раскладываются на пары (произведение
        sources × targets) и пересобираются без удалённой; пустые
        записи исчезают.
        """
        for connection in list(self._connections):
            if source not in connection.sources or target not in connection.targets:
                continue
            self._connections.remove(connection)
            for s in connection.sources:
                for t in connection.targets:
                    if (s, t) == (source, target):
                        continue
                    self._connections.append(
                        ConnectionModel(
                            protocols=connection.protocols,
                            sources=[s],
                            targets=[t],
                        )
                    )

    # --------------------------- раскладка ------------------------------

    def node_pos(self, name: str) -> dict | None:
        """Сохранённая позиция блока ({x, y}) или None."""
        return self._editor_nodes.get(name)

    def set_node_pos(self, name: str, x: float, y: float) -> None:
        """Запомнить позицию блока (вызывается сценой при перетаскивании)."""
        self._editor_nodes[name] = {"x": float(x), "y": float(y)}

    def auto_layout(self) -> None:
        """Автоматически упорядочить блоки по направлениям связей.

        Иерархическая раскладка: топологическая сортировка (циклы
        разрываются узлом с минимумом необработанных предшественников),
        слой = максимум слоёв предшественников; истоки — слева, приёмники
        — правее. Внутри слоя порядок подбирается barycenter-проходами
        (средний ряд предшественников/приёмников). Компоненты без связей
        не попадают в слои и расставляются после графа.
        """
        names = self.component_names()
        if not names:
            return
        edges = [
            (source, target)
            for source, target, _protocols in self.links()
            if source != target
        ]
        layer = self._layout_layers(names, edges)
        rows = self._minimize_crossings(names, edges, layer)

        # --- позиции: слой по x, строка по y
        h_gap = 290  # ширина блока 170 + отступ
        v_gap = 114  # высота блока 54 + отступ
        self._editor_nodes = dict(self._editor_nodes)  # copy-on-write
        for name, li in layer.items():
            self._editor_nodes[name] = {
                "x": float(li * h_gap),
                "y": float(rows[name] * v_gap),
            }
        # компоненты без связей — колонкой правее графа
        disconnected = sorted(n for n in names if n not in layer)
        for row, name in enumerate(disconnected):
            self._editor_nodes[name] = {
                "x": float(len(set(layer.values())) * h_gap),
                "y": float(row * v_gap),
            }

    def _layout_layers(
        self, names: list[str], edges: list[tuple[str, str]]
    ) -> dict[str, int]:
        """Слой каждого узла: топосортировка, слой = max(слои предшественников).

        Циклы разрываются узлом с минимумом необработанных предшественников.
        """
        incoming = {name: 0 for name in names}
        adjacency: dict[str, list[str]] = {name: [] for name in names}
        for source, target in edges:
            incoming[target] += 1
            adjacency[source].append(target)

        layer: dict[str, int] = {}
        queue = [n for n in names if incoming[n] == 0]
        for name in queue:
            layer[name] = 0
        remaining = dict(incoming)
        placed = set(queue)
        while True:
            while queue:
                name = queue.pop(0)
                for target in adjacency[name]:
                    if target in placed:
                        continue
                    layer[target] = max(layer.get(target, 0), layer[name] + 1)
                    remaining[target] -= 1
                    if remaining[target] == 0:
                        queue.append(target)
                        placed.add(target)
            rest = [n for n in names if n not in placed]
            if not rest:
                return layer

            # разрыв цикла: узел с минимумом необработанных предшественников
            def pending_preds(node: str) -> int:
                return sum(
                    1
                    for source, target in edges
                    if target == node and source not in placed
                )

            chosen = min(rest, key=pending_preds)
            layer[chosen] = max(
                [
                    layer[source] + 1
                    for source, target in edges
                    if target == chosen and source in placed
                ]
                or [0]
            )
            queue.append(chosen)
            placed.add(chosen)

    def _minimize_crossings(
        self,
        names: list[str],
        edges: list[tuple[str, str]],
        layer: dict[str, int],
    ) -> dict[str, int]:
        """Порядок строк внутри слоёв: barycenter-проходы + перестановки.

        Связанные блоки, дающие горизонтальные рёбра в одной строке
        (стрелки накладываются друг на друга и на блоки между ними),
        разносятся по разным строкам: после barycenter выполняется
        локальный поиск перестановками с функцией стоимости
        (перекрытия рёбер в строке, пересечения рёбер).
        Возвращает {имя: строка} для узлов из layer.
        """
        preds = {name: [s for s, t in edges if t == name] for name in names}
        succs = {name: [t for s, t in edges if s == name] for name in names}
        by_layer: dict[int, list[str]] = {}
        for name, num in layer.items():
            by_layer.setdefault(num, []).append(name)
        layers = [sorted(by_layer[num]) for num in sorted(by_layer)]
        row_of = {name: row for group in layers for row, name in enumerate(group)}

        def barycenter(name: str, neighbors: list[str]) -> float:
            rows = [row_of[x] for x in neighbors if x in row_of]
            return sum(rows) / len(rows) if rows else row_of[name]

        for _ in range(4):
            for li in range(1, len(layers)):
                layers[li].sort(key=lambda n: barycenter(n, preds[n]))
                for row, name in enumerate(layers[li]):
                    row_of[name] = row
            for li in range(len(layers) - 2, -1, -1):
                layers[li].sort(key=lambda n: barycenter(n, succs[n]))
                for row, name in enumerate(layers[li]):
                    row_of[name] = row
        self._reduce_row_overlaps(edges, layers, row_of)
        return row_of

    @staticmethod
    def _row_overlap_cost(
        edges: list[tuple[str, str]], row_of: dict[str, int]
    ) -> tuple[int, int]:
        """Стоимость раскладки строк.

        Возвращает пару (перекрытия рёбер в одной строке, пересечения рёбер).

        «Перекрытие» — обе связи горизонтальны (источник и приёмник в
        одной строке) и строки совпадают: стрелки сливаются или проходят
        через блоки между ними, даже если у рёбер есть общий узел.
        «Пересечение» — пара независимых рёбер меняется строками.
        """
        crossings = 0
        overlaps = 0
        for i, (s1, t1) in enumerate(edges):
            if s1 not in row_of or t1 not in row_of:
                continue
            for s2, t2 in edges[i + 1 :]:
                if s2 not in row_of or t2 not in row_of:
                    continue
                r1a, r1b = row_of[s1], row_of[t1]
                r2a, r2b = row_of[s2], row_of[t2]
                both_flat = r1a == r1b and r2a == r2b
                if both_flat and r1a == r2a:
                    # обе горизонтальны в одной строке — перекрытие
                    # (в т.ч. рёбра с общим узлом: их стрелки сливаются)
                    overlaps += 1
                    continue
                if len({s1, t1, s2, t2}) < 4:
                    continue
                if (r1a < r2a) != (r1b < r2b) and (r1a < r2b) != (r1b < r2a):
                    crossings += 1
        return overlaps, crossings

    def _reduce_row_overlaps(
        self,
        edges: list[tuple[str, str]],
        layers: list[list[str]],
        row_of: dict[str, int],
    ) -> None:
        """Локальный поиск: перестановки пар узлов внутри слоя.

        Меняет порядок строк, если это уменьшает стоимость
        (перекрытия рёбер в строке, затем пересечения рёбер).
        """
        best = self._row_overlap_cost(edges, row_of)
        for _ in range(8):
            improved = False
            for group in layers:
                if len(group) < 2:
                    continue
                for i, a in enumerate(group):
                    for b in group[i + 1 :]:
                        row_of[a], row_of[b] = row_of[b], row_of[a]
                        if self._row_overlap_cost(edges, row_of) < best:
                            best = self._row_overlap_cost(edges, row_of)
                            improved = True
                        else:
                            row_of[a], row_of[b] = row_of[b], row_of[a]
            # перенумеровываем строки внутри групп по текущему порядку
            for group in layers:
                group.sort(key=lambda n: row_of[n])
                for row, name in enumerate(group):
                    row_of[name] = row
            if not improved:
                break

    # -------------------------- сериализация ----------------------------

    def to_config_data(self) -> dict:
        """Собрать сырые данные конфига для валидации и сохранения."""
        # позиции убираем для удалённых компонентов
        names = set(self.component_names())
        nodes = {name: pos for name, pos in self._editor_nodes.items() if name in names}
        data: dict = {
            "components": [dict(component) for component in self._components],
            "connections": [
                {
                    "protocols": list(connection.protocols),
                    "sources": list(connection.sources),
                    "targets": list(connection.targets),
                }
                for connection in self._connections
            ],
        }
        if nodes or self._editor_theme != "dark":
            data["editor"] = {"nodes": nodes, "theme": self._editor_theme}
        return data

    @classmethod
    def from_config_data(cls, data: dict) -> "EditorModel":
        return cls(
            components=[dict(component) for component in data.get("components", [])],
            connections=[
                ConnectionModel(
                    protocols=list(connection.get("protocols", [])),
                    sources=list(connection.get("sources", [])),
                    targets=list(connection.get("targets", [])),
                )
                for connection in data.get("connections", [])
            ],
            editor=data.get("editor"),
        )
