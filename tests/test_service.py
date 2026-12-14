import importlib
import socket

import pytest

from lib.httpserver import HTTPRequestHandler
from lib.utils import request


@pytest.fixture
def service(kodi_addon, monkeypatch):
    monkeypatch.setattr(HTTPRequestHandler, "get_routes", [])
    return importlib.import_module("lib.service")


def test_server_runner_serves_until_exited(service):
    with service.HTTPServerRunner(0) as runner:
        with request("http://127.0.0.1:{}/missing".format(runner.port), timeout=5) as response:
            assert response.status_code == 404
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", runner.port), timeout=5)


def test_run_notifies_when_the_port_is_unavailable(service, kodi_addon, monkeypatch):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        monkeypatch.setattr(service, "get_repository_port", lambda: busy.getsockname()[1])
        monkeypatch.setattr(service, "validate_repository_port", lambda port: True)
        service.run()
    assert kodi_addon.notifications == ["30022"]
