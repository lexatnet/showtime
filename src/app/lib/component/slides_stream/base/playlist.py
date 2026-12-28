"""Плейлист слайдов: список и курсор текущего слайда.

Чистый класс без Qt — легко покрывается юнит-тестами. Компонент
slides_stream делегирует ему хранение слайдов и навигацию.
"""

from app.lib.dto.component.slides_source.slide import Slide


class Playlist:
    """Циклический плейлист: слайды + индекс текущего слайда."""

    def __init__(self, slides: list[Slide] | None = None) -> None:
        """Создать плейлист; курсор указывает на первый слайд."""
        self._slides: list[Slide] = slides or []
        self._current_index = 0

    @property
    def slides(self) -> list[Slide]:
        """Текущий список слайдов."""
        return self._slides

    @slides.setter
    def slides(self, slides: list[Slide]) -> None:
        """Заменить список слайдов, сохранив текущий слайд по пути.

        Если текущего слайда в новом списке нет (или список задаётся
        впервые), курсор сбрасывается в начало. Явный сброс — отдельный
        :meth:`reset_cursor`.
        """
        current = self.current
        self._slides = slides
        self._current_index = 0
        if current is not None:
            for index, slide in enumerate(slides):
                if slide.path == current.path:
                    self._current_index = index
                    break

    def reset_cursor(self) -> None:
        """Явно сбросить курсор на первый слайд."""
        self._current_index = 0

    def __len__(self) -> int:
        """Количество слайдов в плейлисте."""
        return len(self._slides)

    @property
    def current_index(self) -> int:
        """Индекс текущего слайда."""
        return self._current_index

    @property
    def current(self) -> Slide | None:
        """Текущий слайд или None, если плейлист пуст."""
        if not self._slides:
            return None
        return self._slides[self._current_index]

    def next(self) -> Slide | None:
        """Переключиться на следующий слайд (циклически) и вернуть его."""
        if not self._slides:
            return None
        self._current_index = (self._current_index + 1) % len(self._slides)
        return self.current

    def previous(self) -> Slide | None:
        """Переключиться на предыдущий слайд (циклически) и вернуть его."""
        if not self._slides:
            return None
        self._current_index = (len(self._slides) + self._current_index - 1) % len(
            self._slides
        )
        return self.current

    def set_current(self, index: int) -> Slide | None:
        """Сделать текущим слайд с индексом ``index`` (вне диапазона — без изменений)."""
        if 0 <= index < len(self._slides):
            self._current_index = index
        return self.current


__all__ = ["Playlist"]
