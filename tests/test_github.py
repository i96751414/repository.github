import pytest

from lib.github import _Dict


def test_json_objects_expose_keys_as_attributes():
    value = _Dict(name="v1.0")
    assert value.name == "v1.0"
    assert getattr(value, "missing", None) is None
    with pytest.raises(AttributeError):
        value.missing
