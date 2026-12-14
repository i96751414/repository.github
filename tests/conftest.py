import logging
import sys
import types

import pytest


@pytest.fixture
def fake_kodi_modules(monkeypatch):
    """Install minimal ``xbmc``/``xbmcvfs`` stand-ins so Kodi-bound modules can be imported without Kodi."""
    xbmc = types.ModuleType("xbmc")
    xbmc.executeJSONRPC = lambda cmd: '{"result": {"name": "Kodi"}}'
    xbmc.translatePath = lambda path: path
    xbmcvfs = types.ModuleType("xbmcvfs")
    xbmcvfs.translatePath = lambda path: path
    monkeypatch.setitem(sys.modules, "xbmc", xbmc)
    monkeypatch.setitem(sys.modules, "xbmcvfs", xbmcvfs)
    return xbmc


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


class FakeMonitor(object):
    def waitForAbort(self):
        return True


@pytest.fixture
def kodi_addon(fake_kodi_modules, monkeypatch, tmp_path):
    """
    Fake the Kodi add-on API on top of ``fake_kodi_modules``, with the add-on path and profile in
    ``tmp_path``, so ``lib.kodi`` and the modules using it can be imported. Returns the fake dialog.
    """
    for level in ("LOGFATAL", "LOGERROR", "LOGWARNING", "LOGINFO", "LOGDEBUG", "LOGNONE"):
        setattr(fake_kodi_modules, level, level)
    fake_kodi_modules.log = lambda message, level: None
    fake_kodi_modules.Monitor = FakeMonitor

    addon = types.SimpleNamespace(
        getAddonInfo={"id": "repository.github", "profile": str(tmp_path), "path": str(tmp_path)}.get,
        getLocalizedString=str,
        getSetting=lambda key: "61234")
    xbmcaddon = types.ModuleType("xbmcaddon")
    xbmcaddon.Addon = lambda: addon
    dialog = FakeDialog()
    xbmcgui = types.ModuleType("xbmcgui")
    xbmcgui.Dialog = dialog
    monkeypatch.setitem(sys.modules, "xbmcaddon", xbmcaddon)
    monkeypatch.setitem(sys.modules, "xbmcgui", xbmcgui)
    # Modules bound to the fakes at import time, imported again by each test
    for name in ("lib.kodi", "lib.entries", "lib.service", "lib.platform.core"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    # lib.service replaces the root logger handlers when imported
    monkeypatch.setattr(logging.root, "handlers", logging.root.handlers[:])
    monkeypatch.setattr(logging.root, "level", logging.root.level)
    return dialog
