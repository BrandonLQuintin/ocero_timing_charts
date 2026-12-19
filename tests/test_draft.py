import json

from gui import draft


def test_no_file_means_an_empty_draft(tmp_path):
    value = draft.load(tmp_path / "draft.json")
    assert value.is_empty()
    assert value == draft.Draft()


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "cache" / "draft.json"
    value = draft.Draft(kind=draft.KIND_FIX, target="timingchart_x", request="変える",
                        code="def chart(): ...", description="", name="")
    draft.save(path, value)
    assert draft.load(path) == value
    assert not value.is_empty()


def test_unreadable_file_is_an_empty_draft(tmp_path):
    path = tmp_path / "draft.json"
    path.write_text("not json", encoding="utf-8")
    assert draft.load(path) == draft.Draft()
    path.write_text(json.dumps(["not", "a", "dict"]), encoding="utf-8")
    assert draft.load(path) == draft.Draft()


def test_unknown_fields_are_ignored_and_values_are_text(tmp_path):
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({"description": 12, "surprise": True}), encoding="utf-8")
    value = draft.load(path)
    assert value.description == "12" and value.is_empty() is False


def test_clear_removes_the_file(tmp_path):
    path = tmp_path / "draft.json"
    draft.save(path, draft.Draft(description="x"))
    draft.clear(path)
    assert not path.exists()
    draft.clear(path)   # clearing twice is fine
