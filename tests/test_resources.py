"""Consistency checks between settings.xml, the language files and the code that uses them."""
import ast
import glob
import os
import re
from xml.etree import ElementTree

import pytest

from tests import ROOT

LANGUAGE_DIR = os.path.join(ROOT, "resources", "language")
DEFAULT_LANGUAGE = os.path.join(LANGUAGE_DIR, "resource.language.en_gb", "strings.po")
LANGUAGE_FILES = sorted(glob.glob(os.path.join(LANGUAGE_DIR, "*", "strings.po")))
SETTINGS_XML = os.path.join(ROOT, "resources", "settings.xml")


def string_ids(path):
    with open(path, encoding="utf-8") as f:
        return [int(i) for i in re.findall(r'^msgctxt "#(\d+)"$', f.read(), re.MULTILINE)]


def settings():
    return ElementTree.parse(SETTINGS_XML).getroot()


@pytest.mark.parametrize("path", LANGUAGE_FILES, ids=lambda p: os.path.basename(os.path.dirname(p)))
def test_languages_define_the_same_strings(path):
    ids = string_ids(path)
    assert len(ids) == len(set(ids)), "duplicate ids"
    assert ids == string_ids(DEFAULT_LANGUAGE)


def test_settings_labels_are_defined():
    defined = set(string_ids(DEFAULT_LANGUAGE))
    labels = {int(e.attrib["label"]) for e in settings().iter() if "label" in e.attrib}
    assert labels and labels <= defined, "undefined: {}".format(sorted(labels - defined))


def test_translated_ids_used_in_code_are_defined():
    defined = set(string_ids(DEFAULT_LANGUAGE))
    used = set()
    for path in glob.glob(os.path.join(ROOT, "lib", "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as f:
            source = f.read()
        used.update(int(i) for i in re.findall(r"translate\((\d+)\)", source))
        for a, b in re.findall(r"translate\((\d+) if .+? else (\d+)\)", source):
            used.update((int(a), int(b)))
    assert used and used <= defined, "undefined: {}".format(sorted(used - defined))


def _entries_run_methods():
    with open(os.path.join(ROOT, "lib", "entries.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    run = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run")
    assign = next(n for n in run.body if isinstance(n, ast.Assign) and n.targets[0].id == "methods")
    return [ast.literal_eval(e) for e in assign.value.elts]


def test_settings_actions_match_entries_menu():
    # entries.run() labels its menu with translate(30002 + i), in the same order as these setting actions
    actions = [e for e in settings().iter("setting") if e.attrib.get("type") == "action"]
    scripts = [re.match(r"RunScript\(repository\.github, (\w+)\)$", e.attrib["action"]).group(1) for e in actions]
    labels = [int(e.attrib["label"]) for e in actions]
    methods = _entries_run_methods()
    assert scripts == methods
    assert labels == [30002 + i for i in range(len(methods))]
