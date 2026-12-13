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
