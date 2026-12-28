"""Тесты плейлиста слайдов: курсор, навигация, замена списка."""

from app.lib.component.slides_stream.base.playlist import Playlist
from app.lib.dto.component.slides_source.slide import Slide


def make_slides(*paths: str) -> list[Slide]:
    return [Slide(path=path) for path in paths]


def test_empty_playlist_current_is_none():
    playlist = Playlist()
    assert playlist.current is None
    assert len(playlist) == 0
    assert playlist.current_index == 0


def test_next_on_empty_playlist_is_noop():
    playlist = Playlist()
    assert playlist.next() is None
    assert playlist.current_index == 0


def test_previous_on_empty_playlist_is_noop():
    playlist = Playlist()
    assert playlist.previous() is None
    assert playlist.current_index == 0


def test_initial_current_is_first_slide():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    assert playlist.current is a
    assert playlist.current_index == 0


def test_next_wraps_around():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    assert playlist.next() is b
    assert playlist.next() is a
    assert playlist.current_index == 0


def test_previous_wraps_around():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    assert playlist.previous() is b
    assert playlist.current_index == 1


def test_replace_slides_resets_cursor():
    a, b, c = make_slides("a", "b", "c")
    playlist = Playlist([a, b])
    playlist.next()
    playlist.next()
    playlist.slides = [c]
    assert playlist.current is c
    assert playlist.current_index == 0


def test_set_slides_keeps_current_by_path():
    a, b, c = make_slides("a", "b", "c")
    playlist = Playlist([a, b])
    playlist.next()  # b
    playlist.slides = [c, b, a]
    assert playlist.current.path == "b"
    assert playlist.current_index == 1


def test_set_slides_unchanged_list_keeps_cursor():
    a, b, c = make_slides("a", "b", "c")
    playlist = Playlist([a, b, c])
    playlist.set_current(2)
    playlist.slides = [a, b, c]
    assert playlist.current_index == 2


def test_set_slides_missing_current_resets_to_start():
    a, b, c = make_slides("a", "b", "c")
    playlist = Playlist([a, b])
    playlist.next()  # b
    playlist.slides = [c, a]
    assert playlist.current.path == "c"
    assert playlist.current_index == 0


def test_reset_cursor_explicit():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    playlist.set_current(1)
    playlist.reset_cursor()
    assert playlist.current_index == 0


def test_set_current_valid_index():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    playlist.set_current(1)
    assert playlist.current is b


def test_set_current_out_of_range_keeps_current():
    a, b = make_slides("a", "b")
    playlist = Playlist([a, b])
    playlist.set_current(5)
    assert playlist.current is a
    playlist.set_current(-1)
    assert playlist.current is a
