import pytest

from lib.version import DebianVersion, Version, try_parse_version, version_sort_key


@pytest.mark.parametrize("lower, higher", [
    ("1.2.9", "1.2.10"),
    ("0.0.9", "0.1"),
    ("1.0.0-alpha", "1.0.0-beta"),
    ("1.0.0-beta", "1.0.0"),
    ("1.0.0-rc2", "1.0.0-rc10"),
    ("1.0.0", "1.0.1-rc1"),
])
def test_version_ordering(lower, higher):
    assert Version(lower) < Version(higher)
    assert Version(higher) > Version(lower)


@pytest.mark.parametrize("a, b", [
    ("1.2", "1.2.0"),
    ("v1.2.0", "1.2"),
    ("1.0.0+build.5", "1.0.0"),
    ("1.0.0-RC1", "1.0.0-rc1"),
])
def test_version_equality(a, b):
    assert Version(a) == Version(b)


@pytest.mark.parametrize("value", ["", "latest", "release-1.0", "x1.0"])
def test_invalid_version(value):
    with pytest.raises(ValueError):
        Version(value)
    assert try_parse_version(value) is None
    assert try_parse_version(value, default="x") == "x"


@pytest.mark.parametrize("lower, higher", [
    ("19.5", "20.0"),
    ("20.0~rc1", "20.0"),
    ("20.0~alpha", "20.0~beta"),
    ("20.0", "20.0.1"),
    ("2.9", "2.10"),
])
def test_debian_version_ordering(lower, higher):
    assert DebianVersion(lower) < DebianVersion(higher)
    assert not DebianVersion(higher) < DebianVersion(lower)


def test_version_sort_key():
    values = ["v1.10.0", "stable-10", "v1.0.0", "v1.9.0", "stable-9", "v1.0.0-beta", "latest"]
    assert sorted(values, key=version_sort_key) == [
        "latest", "stable-9", "stable-10", "v1.0.0-beta", "v1.0.0", "v1.9.0", "v1.10.0"]


def test_versions_are_hashable():
    assert len({Version("1.2"), Version("v1.2.0"), Version("1.3")}) == 2
    assert len({DebianVersion("20.0~rc1"), DebianVersion("20.0~rc1"), DebianVersion("20.0")}) == 2


@pytest.mark.parametrize("value", [Version("1.0"), DebianVersion("1.0")])
def test_versions_do_not_equal_other_types(value):
    assert value != "1.0"
    assert value != None  # noqa: E711
    with pytest.raises(TypeError):
        value < "1.0"
