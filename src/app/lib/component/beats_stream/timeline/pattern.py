from dataclasses import dataclass, field
from fractions import Fraction

from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart


@dataclass(slots=True)
class Pattern:
    id: str
    name: str
    structure: list[int]
    # имя компонента-источника: попадает в каждый бит паттерна (Beat.source)
    source: str = ""
    depth: int = field(init=False)
    length: int = field(init=False)
    accents: list[int] = field(init=False)

    def __post_init__(self) -> None:
        if not self.structure:
            raise ValueError(f"{self.__class__.__name__}: structure must not be empty")
        if any(v < 0 for v in self.structure):
            raise ValueError(
                f"{self.__class__.__name__}: structure values must not be negative"
            )
        self.length = len(self.structure)
        self.accents = list(set(self.structure))
        self.depth = len(self.accents)

    def __setattr__(self, prop, val) -> None:
        if prop == "length":
            self.validate_length(val)
        if prop == "depth":
            self.validate_depth(val)
        super(Pattern, self).__setattr__(prop, val)

    def validate_depth(self, value: int) -> None:
        """Depth не может быть отрицательным или больше length.

        При инициализации length ещё не установлен — проверка против
        length выполняется только когда тот существует (getattr).
        """
        if value < 0:
            raise ValueError(f"{self.__class__.__name__}: depth should greater then 0")
        if getattr(self, "length", None) is not None and value > self.length:
            raise ValueError(
                f"{self.__class__.__name__}: depth should be less or equal length"
            )

    def validate_length(self, value: int) -> None:
        """Length не может быть отрицательным или меньше depth.

        При инициализации depth ещё не установлен — проверка против
        depth выполняется только когда тот существует (getattr).
        """
        if value < 0:
            raise ValueError(f"{self.__class__.__name__}: length should greater then 0")
        if getattr(self, "depth", None) is not None and self.depth > value:
            raise ValueError(
                f"{self.__class__.__name__}: depth should be less or equal length"
            )

    def accent(self, beat_index: int) -> PatternAccent:
        return PatternAccent(
            value=Fraction(
                numerator=self.accents.index(self.structure[beat_index]) + 1,
                denominator=self.depth,
            ),
        )

    def part(self, beat_index: int) -> PatternPart:
        return PatternPart(
            value=Fraction(numerator=beat_index + 1, denominator=self.length)
        )

    def has_beat(self, beat_index: int) -> bool:
        return beat_index < self.length

    def beat(self, beat_index: int) -> Beat | None:
        # pprint(f"pattern get beat {beat_index}")
        if self.has_beat(beat_index):
            return Beat(
                pattern_id=self.id,
                pattern_name=self.name,
                pattern_part=self.part(beat_index=beat_index),
                pattern_accent=self.accent(beat_index=beat_index),
                source=self.source,
            )
        return None


__all__ = [
    "Pattern",
]
