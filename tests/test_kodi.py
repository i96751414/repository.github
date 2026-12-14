import importlib
import logging

import pytest


@pytest.mark.parametrize("level, expected", [
    (logging.CRITICAL, "LOGFATAL"),
    (logging.ERROR, "LOGERROR"),
    (logging.WARNING + 5, "LOGWARNING"),
    (logging.INFO, "LOGINFO"),
    (logging.DEBUG, "LOGDEBUG"),
    (5, "LOGDEBUG"),
])
def test_log_handler_maps_levels(kodi_addon, fake_kodi_modules, level, expected):
    logs = []
    fake_kodi_modules.log = lambda message, kodi_level: logs.append((message, kodi_level))
    kodi = importlib.import_module("lib.kodi")
    kodi.KodiLogHandler().emit(logging.LogRecord("test", level, __file__, 1, "message", (), None))
    assert logs == [("[repository.github] message", expected)]


def test_log_handler_reports_errors_instead_of_raising(kodi_addon, fake_kodi_modules):
    fake_kodi_modules.log = lambda message, kodi_level: None
    kodi = importlib.import_module("lib.kodi")
    handler = kodi.KodiLogHandler()
    errors = []
    handler.handleError = errors.append
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "%d", ("not a number",), None)
    handler.emit(record)
    assert errors == [record]
