from app.lib.component.slides_source.folder.get_files import get_files


def test_filter_extensions(tmp_path):
    (tmp_path / "a.jpg").write_text("", encoding="utf-8")
    (tmp_path / "b.png").write_text("", encoding="utf-8")
    (tmp_path / "c.txt").write_text("", encoding="utf-8")
    files = get_files(str(tmp_path), ["jpg"])
    assert len(files) == 1
    assert files[0].endswith("a.jpg")


def test_no_filter_returns_all(tmp_path):
    (tmp_path / "a.txt").write_text("", encoding="utf-8")
    (tmp_path / "b.png").write_text("", encoding="utf-8")
    files = get_files(str(tmp_path), [])
    assert len(files) == 2


def test_recursive_walk(tmp_path):
    sub = tmp_path / "nested"
    sub.mkdir()
    (tmp_path / "root.jpg").write_text("", encoding="utf-8")
    (sub / "deep.png").write_text("", encoding="utf-8")
    files = get_files(str(tmp_path), ["jpg", "png"])
    assert len(files) == 2
