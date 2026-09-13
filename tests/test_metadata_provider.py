from app.lib.component.metadata.json.metadata_provider import MetadataProvider
from app.lib.dto.component.metadata.metadata import Metadata


def test_set_get_roundtrip():
    p = MetadataProvider()
    p.set([Metadata(id="a", tags=["x"], rate=1)])
    got = p.get(["a"])
    assert len(got) == 1
    assert got[0].id == "a"
    assert got[0].rate == 1


def test_get_missing_id_omitted():
    p = MetadataProvider()
    p.set([Metadata(id="a", tags=[], rate=0)])
    assert p.get(["a", "missing"]) == [p.get(["a"])[0]]


def test_init_from_dicts():
    p = MetadataProvider(data=[{"id": "a", "tags": ["t"], "rate": 2}])
    assert p.get(["a"])[0].tags == ["t"]


def test_dump_returns_dicts():
    p = MetadataProvider()
    p.set([Metadata(id="b", tags=["t"], rate=0)])
    dumped = p.dump()
    assert dumped == [{"id": "b", "tags": ["t"], "rate": 0}]


def test_dump_skips_falsy_metadata():
    p = MetadataProvider()
    p.set([Metadata(id="b", tags=[], rate=0)])
    assert p.dump() == []


def test_all_tags_collects_all_without_duplicates():
    """all_tags собирает теги всех метаданных без дублей."""
    p = MetadataProvider(
        data=[
            {"id": "a", "tags": ["x", "y"], "rate": 0},
            {"id": "b", "tags": ["y", "z"], "rate": 1},
        ]
    )
    assert p.all_tags() == ["x", "y", "z"]


def test_all_tags_empty_storage():
    """Пустое хранилище — пустой список тегов."""
    assert MetadataProvider().all_tags() == []
