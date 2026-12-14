import importlib

import pytest


@pytest.fixture
def dialog(kodi_addon):
    return kodi_addon


@pytest.fixture
def entries(kodi_addon, monkeypatch):
    module = importlib.import_module("lib.entries")
    monkeypatch.setattr(module, "update_repository", lambda notify=False: None)
    return module


def save_entries(module, *ids):
    data = module.Entries()
    data.add_entries_from_data([{"id": i, "username": "user"} for i in ids])
    data.save()


def test_delete_entries_removes_the_selected_ids(entries, dialog):
    save_entries(entries, "a", "b", "c")
    dialog.multiselect_result = [0, 2]
    entries.delete_entries()
    assert entries.Entries().ids == ["b"]


def test_delete_entries_cancelled_keeps_entries(entries, dialog):
    save_entries(entries, "a", "b")
    entries.delete_entries()
    assert entries.Entries().ids == ["a", "b"]


def test_invalid_entries_file_is_ignored_and_replaced(entries, tmp_path):
    (tmp_path / "entries.json").write_text("not json")
    assert entries.Entries().length() == 0
    save_entries(entries, "a")
    assert entries.Entries().ids == ["a"]
