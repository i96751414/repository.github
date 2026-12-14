import json
import os

import pytest

from lib.platform.definitions import Arch, Platform, System
from lib.repository import InvalidSchemaError, _entry_schema, validate_schema
from tests import ROOT

REPOSITORY_JSON = os.path.join(ROOT, "resources", "repository.json")
REPOSITORY_SCHEMA = os.path.join(ROOT, "resources", "repository-schema.json")


def _load(path):
    with open(path) as f:
        return json.load(f)


def test_minimal_entry_is_valid():
    validate_schema([{"id": "plugin.video.example", "username": "someone"}])


def test_full_entry_is_valid():
    validate_schema([{
        "id": "plugin.video.example",
        "username": "someone",
        "branch": "main",
        "assets": {"zip": "https://example.com/{id}-{version}.zip"},
        "asset_prefix": "https://raw.githubusercontent.com/{username}/{repository}/{ref}/",
        "repository": "example",
        "tag_pattern": r"v(?P<version>.+)",
        "token": "secret",
        "platforms": ["linux-x64"],
    }])


@pytest.mark.parametrize("data, message", [
    ({"id": "a", "username": "b"}, "Expecting list/tuple"),
    (["a"], "Expecting dictionary"),
    ([{"username": "b"}], "'id' is required"),
    ([{"id": "a"}], "'username' is required"),
    ([{"id": "a", "username": "b", "unknown": "c"}], "'unknown' is not valid"),
    ([{"id": 1, "username": "b"}], "Expected str for 'id'"),
    ([{"id": "a", "username": "b", "assets": {"zip": 1}}], "Expected dict[str, str] for 'assets'"),
    ([{"id": "a", "username": "b", "assets": ["zip"]}], "Expected dict[str, str] for 'assets'"),
    ([{"id": "a", "username": "b", "platforms": "linux-x64"}], "Expected list[str] for 'platforms'"),
    ([{"id": "a", "username": "b", "tag_pattern": 1}], "Expected str for 'tag_pattern'"),
    ([{"id": "a", "username": "b", "tag_pattern": "v("}], "Invalid regular expression for 'tag_pattern'"),
])
def test_invalid_entries(data, message):
    with pytest.raises(InvalidSchemaError, match=message.replace("[", r"\[").replace("]", r"\]")):
        validate_schema(data)


def test_bundled_repository_json_is_valid():
    data = _load(REPOSITORY_JSON)
    validate_schema(data)
    ids = [entry["id"] for entry in data]
    assert len(ids) == len(set(ids)), "duplicate add-on ids in repository.json"


def test_bundled_repository_json_uses_known_platforms():
    known = {Platform(system, "", arch).name() for system in System.values() for arch in Arch.values()}
    for entry in _load(REPOSITORY_JSON):
        unknown = set(entry.get("platforms", ())) - known
        assert not unknown, "{} has unknown platforms: {}".format(entry["id"], sorted(unknown))


def test_json_schema_matches_python_validators():
    schema = _load(REPOSITORY_SCHEMA)["items"]
    assert set(schema["properties"]) == set(_entry_schema.validators)
    assert set(schema["required"]) == set(_entry_schema.required)
