import importlib
import sys
import types

import pytest


class FakeDialog(object):
    multiselect_result = None

    def __init__(self):
        self.notifications = []

    def __call__(self):
        return self

    def multiselect(self, heading, options):
        return self.multiselect_result

    def notification(self, heading, message, *args):
        self.notifications.append(message)


@pytest.fixture
def dialog():
    return FakeDialog()


@pytest.fixture
def entries(fake_kodi_modules, dialog, monkeypatch, tmp_path):
    """Import ``lib.entries`` against fake Kodi modules, with the add-on profile in ``tmp_path``."""
    for level in ("LOGFATAL", "LOGERROR", "LOGWARNING", "LOGINFO", "LOGDEBUG", "LOGNONE"):
        setattr(fake_kodi_modules, level, level)
    fake_kodi_modules.log = lambda message, level: None

    addon = types.SimpleNamespace(
        getAddonInfo={"profile": str(tmp_path), "path": str(tmp_path)}.get,
        getLocalizedString=str,
        getSetting=lambda key: "61234")
    xbmcaddon = types.ModuleType("xbmcaddon")
    xbmcaddon.Addon = lambda: addon
    xbmcgui = types.ModuleType("xbmcgui")
    xbmcgui.Dialog = dialog
    monkeypatch.setitem(sys.modules, "xbmcaddon", xbmcaddon)
    monkeypatch.setitem(sys.modules, "xbmcgui", xbmcgui)
    for name in ("lib.kodi", "lib.entries", "lib.platform.core"):
        monkeypatch.delitem(sys.modules, name, raising=False)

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
