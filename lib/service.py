import logging
import os
import socket
import threading
from xml.etree import ElementTree  # nosec

try:
    import urlparse
except ImportError:
    import urllib.parse as urlparse

import xbmc

from lib.entries import ENTRIES_PATH
from lib.httpserver import threaded_http_server
from lib.kodi import ADDON_PATH, get_repository_port, set_logger, notification, translate
from lib.repository import Repository
from lib.routes import add_repository_routes

REPO_DIR_XPATH = "extension[@point='xbmc.addon.repository']/dir"
REPO_INFO_XPATH = "info"
REPO_CHECKSUM_XPATH = "checksum"
REPO_DATADIR_XPATH = "datadir"

set_logger()
add_repository_routes(Repository(
    files=(os.path.join(ADDON_PATH, "resources", "repository.json"), ENTRIES_PATH)))


def update_repository_port(port, xml_path=os.path.join(ADDON_PATH, "addon.xml")):
    base_url = "http://127.0.0.1:{}/".format(port)
    tree = ElementTree.parse(xml_path)
    dir_element = tree.find(REPO_DIR_XPATH)
    dir_element.find(REPO_INFO_XPATH).text = base_url + "addons.xml"
    dir_element.find(REPO_CHECKSUM_XPATH).text = base_url + "addons.xml.md5"
    dir_element.find(REPO_DATADIR_XPATH).text = base_url
    tree.write(xml_path, encoding="UTF-8", xml_declaration=True)


def validate_repository_port(port, xml_path=os.path.join(ADDON_PATH, "addon.xml")):
    dir_element = ElementTree.parse(xml_path).find(REPO_DIR_XPATH)
    ports = (urlparse.urlparse(dir_element.find(m).text).port for m in
             (REPO_DATADIR_XPATH, REPO_INFO_XPATH, REPO_CHECKSUM_XPATH))
    return all(port == p for p in ports)


class ServiceMonitor(xbmc.Monitor):
    def __init__(self, port):
        super(ServiceMonitor, self).__init__()
        self._port = port

    def onSettingsChanged(self):
        port = get_repository_port()
        if port != self._port:
            notification(translate(30021))
            update_repository_port(port)
            self._port = port


class HTTPServerRunner(object):
    """Serves HTTP requests in a background thread while used as a context manager"""

    def __init__(self, port):
        # Bound here rather than in the thread, so binding errors reach the caller
        self._server = threaded_http_server("127.0.0.1", port)
        self._thread = threading.Thread(target=self._server.serve_forever)

    @property
    def port(self):
        return self._server.server_address[1]

    def __enter__(self):
        self._thread.start()
        logging.debug("Server started at port %d", self.port)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        logging.debug("Closing server")
        self._server.shutdown()
        self._thread.join()
        self._server.server_close()
        logging.debug("Server terminated")
        return False


def run():
    port = get_repository_port()
    if not validate_repository_port(port):
        notification(translate(30020))
        update_repository_port(port)

    monitor = ServiceMonitor(port)
    try:
        server = HTTPServerRunner(port)
    except socket.error as e:
        logging.error("Unable to start the server at port %d: %s", port, e)
        notification(translate(30022).format(port))
        # Keep monitoring the settings, so changing the port still updates addon.xml
        monitor.waitForAbort()
    else:
        with server:
            monitor.waitForAbort()
