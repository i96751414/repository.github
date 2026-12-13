#!/usr/bin/env python3
"""End-to-end smoke test of the virtual repository against the real GitHub.

Starts ``standalone.py`` (port 8080, entries from resources/repository.json), exercises every
endpoint for each entry that applies to this machine's platform, prints a report and stops the
server. Exit code is 0 when every check passed.

Usage: python smoke_test.py [--addon ID ...] [--skip-zips] [--keep-log]
"""
import argparse
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from xml.etree import ElementTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", ".."))
HOST, PORT = "127.0.0.1", 8080
BASE_URL = "http://{}:{}".format(HOST, PORT)


class Report(object):
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append((name, bool(ok), detail))
        print("{} {}{}".format("PASS" if ok else "FAIL", name, " - " + detail if detail else ""), flush=True)
        return ok

    @property
    def failed(self):
        return [r for r in self.rows if not r[1]]


def get(path, timeout):
    try:
        with urlopen(BASE_URL + path, timeout=timeout) as r:
            return r.status, r.read()
    except HTTPError as e:
        return e.code, e.read()
    except (URLError, socket.timeout) as e:
        return None, str(e).encode()


def port_in_use():
    with socket.socket() as s:
        return s.connect_ex((HOST, PORT)) == 0


def wait_for_server(process, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        if port_in_use():
            return True
        time.sleep(0.2)
    return False


def expected_addon_ids(only):
    sys.path.insert(0, ROOT)
    from lib.platform.os_platform import get_platform
    platform_name = get_platform().name()
    with open(os.path.join(ROOT, "resources", "repository.json")) as f:
        entries = json.load(f)
    ids = [e["id"] for e in entries if not e.get("platforms") or platform_name in e["platforms"]]
    return platform_name, [i for i in ids if not only or i in only]


def run_checks(report, only, skip_zips):
    platform_name, expected = expected_addon_ids(only)
    print("Platform: {}; entries under test: {}".format(platform_name, ", ".join(expected)), flush=True)

    status, addons_xml = get("/addons.xml", timeout=180)
    if not report.check("GET /addons.xml", status == 200, "HTTP {}".format(status)):
        return
    try:
        root = ElementTree.fromstring(addons_xml)
    except ElementTree.ParseError as e:
        report.check("addons.xml is valid XML", False, str(e))
        return
    addons = {a.attrib["id"]: a for a in root.findall("addon")}
    missing = [i for i in expected if i not in addons]
    report.check("addons.xml lists every entry", not missing, "missing: " + ", ".join(missing) if missing else "")

    status, md5 = get("/addons.xml.md5", timeout=30)
    report.check("GET /addons.xml.md5 matches addons.xml",
                 status == 200 and md5.decode().strip() == hashlib.md5(addons_xml).hexdigest(),
                 "HTTP {}".format(status))

    for addon_id in expected:
        addon = addons.get(addon_id)
        if addon is None:
            continue
        version = addon.attrib.get("version")

        status, body = get("/{}/addon.xml".format(addon_id), timeout=60)
        ok = status == 200
        if ok:
            try:
                ok = ElementTree.fromstring(body).attrib.get("id") == addon_id
            except ElementTree.ParseError:
                ok = False
        report.check("{} addon.xml".format(addon_id), ok, "HTTP {}".format(status))

        for icon in addon.findall("./extension[@point='xbmc.addon.metadata']/assets/icon"):
            status, body = get("/{}/{}".format(addon_id, icon.text.strip()), timeout=60)
            report.check("{} {}".format(addon_id, icon.text.strip()), status == 200 and body,
                         "HTTP {}, {} bytes".format(status, len(body)))

        if not skip_zips:
            path = "/{0}/{0}-{1}.zip".format(addon_id, version)
            status, body = get(path, timeout=300)
            valid = status == 200 and zipfile.is_zipfile(io.BytesIO(body))
            report.check("{} zip v{}".format(addon_id, version), valid,
                         "HTTP {}, {} bytes".format(status, len(body)))

    status, _ = get("/no.such.addon/addon.xml", timeout=30)
    report.check("unknown add-on returns 404", status == 404, "HTTP {}".format(status))

    status, _ = get("/update", timeout=60)
    report.check("GET /update", status == 200, "HTTP {}".format(status))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--addon", action="append", default=[], help="only test this add-on id (repeatable)")
    parser.add_argument("--skip-zips", action="store_true", help="do not download add-on zips")
    parser.add_argument("--keep-log", action="store_true", help="keep the server log file")
    args = parser.parse_args()

    if port_in_use():
        print("Port {} is already in use; stop whatever is listening there first.".format(PORT))
        return 2

    log = tempfile.NamedTemporaryFile(prefix="standalone-", suffix=".log", delete=False)
    process = subprocess.Popen([sys.executable, "standalone.py"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    report = Report()
    try:
        if not wait_for_server(process):
            report.check("server starts", False, "see " + log.name)
        else:
            run_checks(report, set(args.addon), args.skip_zips)
    finally:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()

    print("\n{} checks, {} failed".format(len(report.rows), len(report.failed)))
    if report.failed or args.keep_log:
        print("Server log: " + log.name)
        if report.failed:
            with open(log.name) as f:
                lines = f.readlines()
            errors = [line for line in lines if " ERROR " in line or "Traceback" in line or "Error" in line]
            print("".join((errors or lines)[-40:]))
    else:
        os.unlink(log.name)
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
