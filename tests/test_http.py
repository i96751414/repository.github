import io
import threading

import pytest

from lib.httpserver import HTTPRequestHandler, threaded_http_server
from lib.repository import AddonNotFound
from lib.routes import add_repository_routes
from lib.utils import request


@pytest.mark.parametrize("pattern, path, groups", [
    ("/addons.xml", "/addons.xml", ()),
    ("/addons.xml", "/addonsXxml", None),
    ("/addons.xml", "/addons.xml/extra", None),
    ("/{w}/{p}", "/plugin.a/resources/icon.png", ("plugin.a", "resources/icon.png")),
    ("/{w}/{p}", "/plugin.a", None),
    ("//{w}\\{p}", "/plugin.a/addon.xml", ("plugin.a", "addon.xml")),
])
def test_route_patterns(pattern, path, groups):
    match = HTTPRequestHandler.generate_pattern(pattern).match(path)
    if groups is None:
        assert match is None
    else:
        assert match is not None and match.groups() == groups


class FakeAssetResponse(object):
    def __init__(self, data, headers):
        self.raw = io.BytesIO(data)
        self.status_code = 200
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        pass


class FakeRepository(object):
    ADDONS_XML = b'<addons><addon id="plugin.a" version="1.0"/></addons>'

    def __init__(self):
        self.updates = 0
        self.cache_clears = 0
        self.assets = {}

    def get_addons_xml(self):
        return self.ADDONS_XML

    def get_addons_xml_md5(self):
        return b"d41d8cd98f00b204e9800998ecf8427e"

    def get_asset(self, addon_id, asset):
        if addon_id == "plugin.fails":
            raise RuntimeError("boom")
        try:
            data, headers = self.assets[(addon_id, asset)]
        except KeyError:
            raise AddonNotFound(addon_id)
        return FakeAssetResponse(data, headers)

    def update(self):
        self.updates += 1

    def clear_cache(self):
        self.cache_clears += 1


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(HTTPRequestHandler, "get_routes", [])
    repository = FakeRepository()
    add_repository_routes(repository)

    httpd = threaded_http_server("127.0.0.1", 0)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.daemon = True
    thread.start()
    try:
        yield repository, "http://127.0.0.1:{}".format(httpd.server_address[1])
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)


def get(url):
    with request(url, timeout=5) as r:
        return r.status_code, r.headers, r.content


def test_addons_xml(server):
    repository, base = server
    status, headers, body = get(base + "/addons.xml")
    assert status == 200
    assert headers["Content-Type"] == "application/xml"
    assert headers["Connection"] == "close"
    assert body == repository.ADDONS_XML


def test_addons_xml_md5(server):
    _, base = server
    status, headers, body = get(base + "/addons.xml.md5")
    assert status == 200
    assert headers["Content-Type"] == "text/plain"
    assert body == b"d41d8cd98f00b204e9800998ecf8427e"


def test_asset_with_content_length(server):
    repository, base = server
    repository.assets[("plugin.a", "resources/icon.png")] = (
        b"png-bytes", {"Content-Length": "9", "Content-Type": "image/png"})
    status, headers, body = get(base + "/plugin.a/resources/icon.png")
    assert status == 200
    assert headers["Content-Length"] == "9"
    assert headers["Content-Type"] == "image/png"
    assert body == b"png-bytes"


def test_asset_without_content_length_is_chunked(server):
    repository, base = server
    data = b"x" * (40 * 1024 + 3)
    repository.assets[("plugin.a", "plugin.a-1.0.zip")] = (
        data, {"Content-Disposition": "attachment; filename=plugin.a-1.0.zip"})
    status, headers, body = get(base + "/plugin.a/plugin.a-1.0.zip")
    assert status == 200
    assert headers["Transfer-Encoding"] == "chunked"
    assert headers["Content-Disposition"] == "attachment; filename=plugin.a-1.0.zip"
    assert body == data


def test_unknown_addon_is_404(server):
    _, base = server
    assert get(base + "/plugin.missing/addon.xml")[0] == 404


def test_unknown_route_is_404(server):
    _, base = server
    assert get(base + "/nothing")[0] == 404


def test_handler_error_is_500(server):
    _, base = server
    assert get(base + "/plugin.fails/addon.xml")[0] == 500


def test_update_reloads_entries_and_clears_cache(server):
    repository, base = server
    assert get(base + "/update")[0] == 200
    assert (repository.updates, repository.cache_clears) == (1, 1)
