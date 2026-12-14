import lib.utils
from lib.utils import DEFAULT_TIMEOUT, request


class FakeHTTPResponse(object):
    def getcode(self):
        return 200


def test_request_has_a_default_timeout(monkeypatch):
    timeouts = []

    def urlopen(req, timeout):
        timeouts.append(timeout)
        return FakeHTTPResponse()

    monkeypatch.setattr(lib.utils, "urlopen", urlopen)
    request("http://example.com")
    request("http://example.com", timeout=2)
    assert timeouts == [DEFAULT_TIMEOUT, 2]
