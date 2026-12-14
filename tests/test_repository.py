import hashlib
import json
import re
import time
from types import SimpleNamespace

import pytest

import lib.repository
from lib.github import GitHubApiError
from lib.utils import HTTPResponseError
from lib.platform.definitions import Platform
from lib.repository import (
    AddonNotFound, AssetNotFound, InvalidSchemaError, ReleaseAssetNotFound, Repository, TagMatchPredicate, TagParser)

LINUX_X64 = Platform("linux", "6.0", "x64")


class FakeResponse(object):
    def __init__(self, content=b"", status_code=200):
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPResponseError("HTTP {}".format(self.status_code), self)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        pass


class FakeGitHubRepo(object):
    """
    State of one fake GitHub repository. ``None`` for a field makes the matching API call fail with
    HTTP 404, and an exception makes it raise that exception.
    """

    def __init__(self):
        self.latest_release = None
        self.tags = []
        self.default_branch = None
        self.releases = {}
        self.contents = {}
        self.delay = 0
        self.calls = []


class FakeGitHub(object):
    def __init__(self):
        self.repos = {}
        self.requests = []
        test = self

        class Api(object):
            def __init__(self, username, repository, token=None):
                self.key = (username, repository)
                self.token = token

            @property
            def state(self):
                return test.repo(*self.key)

            def get_latest_release(self):
                if self.state.latest_release is None:
                    raise GitHubApiError("no release", 404)
                if isinstance(self.state.latest_release, Exception):
                    raise self.state.latest_release
                return SimpleNamespace(tag_name=self.state.latest_release)

            def get_refs_tags(self):
                # Like GitHub, list tags sorted by name
                return [SimpleNamespace(ref="refs/tags/" + tag) for tag in sorted(self.state.tags)]

            def get_repository_info(self):
                if self.state.default_branch is None:
                    raise GitHubApiError("no info", 404)
                return SimpleNamespace(default_branch=self.state.default_branch)

            def get_release_by_tag(self, tag):
                self.state.calls.append(("release", tag))
                if tag not in self.state.releases:
                    raise GitHubApiError("no release", 404)
                assets = self.state.releases[tag]
                return SimpleNamespace(assets=[SimpleNamespace(name=n, id=i) for n, i in assets])

            def get_release_asset(self, asset_id):
                self.state.calls.append(("release_asset", asset_id, self.token))
                return FakeResponse(b"release-asset")

            def get_zip(self, ref=None):
                self.state.calls.append(("zip", ref, self.token))
                return FakeResponse(b"zip")

            def get_contents(self, path, ref=None):
                self.state.calls.append(("contents", path, ref, self.token))
                time.sleep(self.state.delay)
                content = self.state.contents.get(path)
                if isinstance(content, Exception):
                    raise content
                return FakeResponse(content or b"", 200 if content is not None else 404)

            def __eq__(self, other):
                return self.key == other.key and self.token == other.token

            def __hash__(self):
                return hash((self.key, self.token))

        self.Api = Api

    def repo(self, username, repository):
        return self.repos.setdefault((username, repository), FakeGitHubRepo())

    def request(self, url, **kwargs):
        self.requests.append(url)
        return FakeResponse(b"http")


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(lib.repository, "GitHubRepositoryApi", fake.Api)
    monkeypatch.setattr(lib.repository, "request", fake.request)
    return fake


@pytest.fixture
def make_repository(tmp_path):
    path = tmp_path / "entries.json"

    def make(entries, **kwargs):
        path.write_text(json.dumps(entries))
        kwargs.setdefault("platform", LINUX_X64)
        return Repository(files=(str(path),), **kwargs)

    make.path = path
    return make


def addon_xml(addon_id, version="1.0.0"):
    return '<addon id="{}" version="{}"/>'.format(addon_id, version).encode("utf-8")


def ids_in(addons_xml):
    return re.findall(r'id="([^"]+)"', addons_xml.decode("utf-8"))


# Entries loading


def test_skips_addons_for_other_platforms(github, make_repository):
    for addon_id in ("a", "b", "c"):
        github.repo("user", addon_id).contents["addon.xml"] = addon_xml(addon_id)
    repository = make_repository([
        {"id": "a", "username": "user"},
        {"id": "b", "username": "user", "platforms": ["windows-x64"]},
        {"id": "c", "username": "user", "platforms": ["linux-x64", "linux-x86"]},
    ])
    assert ids_in(repository.get_addons_xml()) == ["a", "c"]
    with pytest.raises(AddonNotFound):
        repository.get_asset("b", "addon.xml")


def test_update_reloads_entries(github, make_repository):
    repository = make_repository([{"id": "a", "username": "user"}])
    make_repository.path.write_text(json.dumps([{"id": "b", "username": "user"}]))

    repository.update()
    with pytest.raises(AddonNotFound):
        repository.get_asset("a", "addon.xml")
    repository.get_asset("b", "addon.xml")


@pytest.mark.parametrize("content", [
    "not json",
    json.dumps([{"id": "b"}]),
    json.dumps([{"id": "b", "username": "user", "tag_pattern": "v("}]),
])
def test_update_skips_files_that_fail_to_load(github, tmp_path, content):
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps([{"id": "a", "username": "user"}]))
    bad.write_text(content)
    repository = Repository(files=(str(bad), str(good), str(tmp_path / "missing.json")), platform=LINUX_X64)

    repository.get_asset("a", "addon.xml")
    with pytest.raises(AddonNotFound):
        repository.get_asset("b", "addon.xml")


def test_unknown_addon(github, make_repository):
    repository = make_repository([])
    with pytest.raises(AddonNotFound):
        repository.get_asset("missing", "addon.xml")


# Ref resolution


def contents_ref(github, addon_id="a"):
    return github.repo("user", addon_id).calls[-1][2]


def test_ref_uses_branch_when_defined(github, make_repository):
    github.repo("user", "a").latest_release = "v9"
    repository = make_repository([{"id": "a", "username": "user", "branch": "dev"}])
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "dev"


def test_ref_prefers_latest_release(github, make_repository):
    state = github.repo("user", "a")
    state.latest_release = "v2"
    state.tags = ["v1", "v2", "v3"]
    repository = make_repository([{"id": "a", "username": "user"}])
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "v2"


def test_ref_falls_back_to_highest_tag(github, make_repository):
    github.repo("user", "a").tags = ["v1.9.0", "v1.10.0", "v1.10.1-beta", "latest"]
    repository = make_repository([{"id": "a", "username": "user"}])
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "v1.10.1-beta"


@pytest.mark.parametrize("tag_pattern, tags, expected", [
    ("^stable-", ["stable-9", "stable-10", "nightly"], "stable-10"),
    (r"^stable-(.+)$", ["stable-1.9", "stable-1.10", "v2.0"], "stable-1.10"),
    (r"^(?P<channel>\w+)-(?P<version>.+)$", ["beta-1.10", "stable-1.9"], "beta-1.10"),
])
def test_ref_with_tag_pattern_prefers_highest_matching_tag(github, make_repository, tag_pattern, tags, expected):
    state = github.repo("user", "a")
    state.latest_release = "nightly"
    state.tags = tags
    repository = make_repository([{"id": "a", "username": "user", "tag_pattern": tag_pattern}])
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == expected


def test_ref_falls_back_to_default_branch(github, make_repository):
    github.repo("user", "a").default_branch = "develop"
    repository = make_repository([{"id": "a", "username": "user"}])
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "develop"


def test_ref_falls_back_to_repository_default(github, make_repository):
    repository = make_repository([{"id": "a", "username": "user"}], default_branch="trunk")
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "trunk"


def test_ref_lookup_errors_are_not_cached(github, make_repository):
    state = github.repo("user", "a")
    state.latest_release = GitHubApiError("rate limited", 403)
    repository = make_repository([{"id": "a", "username": "user"}])
    with pytest.raises(GitHubApiError):
        repository.get_asset("a", "addon.xml")

    state.latest_release = "v2"
    repository.get_asset("a", "addon.xml")
    assert contents_ref(github) == "v2"


# Asset resolution


def test_asset_from_repository_contents(github, make_repository):
    github.repo("user", "a").latest_release = "v1"
    repository = make_repository([{"id": "a", "username": "user", "asset_prefix": "src/{id}/"}])
    repository.get_asset("a", "resources/icon.png")
    assert github.repo("user", "a").calls[-1] == ("contents", "src/a/resources/icon.png", "v1", None)


def test_asset_from_http_prefix(github, make_repository):
    github.repo("user", "repo").latest_release = "v1"
    repository = make_repository([{
        "id": "a", "username": "user", "repository": "repo",
        "asset_prefix": "https://raw.example.com/{username}/{repository}/{ref}/"}])
    repository.get_asset("a", "icon.png")
    assert github.requests == ["https://raw.example.com/user/repo/v1/icon.png"]


def test_explicit_asset_overrides_prefix(github, make_repository):
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main", "asset_prefix": "https://ignored/",
        "assets": {"icon.png": "resources/media/{id}.png"}}])
    repository.get_asset("a", "icon.png")
    assert github.repo("user", "a").calls[-1] == ("contents", "resources/media/a.png", "main", None)


def test_zip_asset_template(github, make_repository):
    repository = make_repository([{
        "id": "plugin.a", "username": "user", "branch": "main",
        "assets": {"zip": "https://dl.example.com/{id}-{version}.{system}_{arch}.zip"}}])
    repository.get_asset("plugin.a", "plugin.a-1.2.3.zip")
    assert github.requests == ["https://dl.example.com/plugin.a-1.2.3.linux_x64.zip"]


def test_zip_without_template_uses_version_tag(github, make_repository):
    github.repo("user", "a").tags = ["v1.0.0", "v1.1.0", "v1.2.0"]
    repository = make_repository([{"id": "a", "username": "user"}])
    repository.get_asset("a", "a-1.1.0.zip")
    assert github.repo("user", "a").calls[-1] == ("zip", "v1.1.0", None)


def test_zip_without_template_respects_tag_pattern(github, make_repository):
    github.repo("user", "a").tags = ["release-1.0", "v1.0", "release-2.0"]
    repository = make_repository([{"id": "a", "username": "user", "tag_pattern": r"^release-(?P<version>.+)$"}])
    repository.get_asset("a", "a-1.0.zip")
    assert github.repo("user", "a").calls[-1] == ("zip", "release-1.0", None)


def test_zip_without_matching_tag_uses_resolved_ref(github, make_repository):
    state = github.repo("user", "a")
    state.latest_release = "v2.0"
    state.tags = ["v1.0", "v2.0"]
    repository = make_repository([{"id": "a", "username": "user"}])
    repository.get_asset("a", "a-3.0.zip")
    assert state.calls[-1] == ("zip", "v2.0", None)


def test_release_asset(github, make_repository):
    github.repo("user", "a").releases["v1.0"] = [("other.zip", 1), ("a-1.0.zip", 42)]
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main",
        "assets": {"zip": "release_asset://v{version}/{id}-{version}.zip"}}])
    repository.get_asset("a", "a-1.0.zip")
    assert github.repo("user", "a").calls[-1] == ("release_asset", 42, None)


def test_release_assets_are_cached(github, make_repository):
    state = github.repo("user", "a")
    state.releases["v1.0"] = [("a-1.0.zip", 42)]
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main",
        "assets": {"zip": "release_asset://v{version}/{id}-{version}.zip"}}])
    repository.get_asset("a", "a-1.0.zip")
    repository.get_asset("a", "a-1.0.zip")
    assert [call[0] for call in state.calls] == ["release", "release_asset", "release_asset"]


def test_missing_release_asset(github, make_repository):
    github.repo("user", "a").releases["v1.0"] = [("other.zip", 1)]
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main",
        "assets": {"zip": "release_asset://v{version}/{id}-{version}.zip"}}])
    with pytest.raises(ReleaseAssetNotFound):
        repository.get_asset("a", "a-1.0.zip")


def test_missing_release_is_cached(github, make_repository):
    state = github.repo("user", "a")
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main",
        "assets": {"zip": "release_asset://v{version}/{id}-{version}.zip"}}])
    for _ in range(2):
        with pytest.raises(ReleaseAssetNotFound):
            repository.get_asset("a", "a-1.0.zip")
    assert state.calls == [("release", "v1.0")]


def test_github_not_found_is_asset_not_found(github, make_repository):
    github.repo("user", "a").contents["icon.png"] = GitHubApiError("HTTP 404", 404)
    repository = make_repository([{"id": "a", "username": "user", "branch": "main"}])
    with pytest.raises(AssetNotFound):
        repository.get_asset("a", "icon.png")


def test_other_github_errors_propagate(github, make_repository):
    github.repo("user", "a").contents["icon.png"] = GitHubApiError("HTTP 403", 403)
    repository = make_repository([{"id": "a", "username": "user", "branch": "main"}])
    with pytest.raises(GitHubApiError):
        repository.get_asset("a", "icon.png")


@pytest.mark.parametrize("asset", ["release_asset://{id}-{version}.zip", "release_asset://v{version}/"])
def test_invalid_release_asset(github, make_repository, asset):
    repository = make_repository([{"id": "a", "username": "user", "branch": "main", "assets": {"zip": asset}}])
    with pytest.raises(InvalidSchemaError, match="Expected release_asset://<tag>/<asset>"):
        repository.get_asset("a", "a-1.0.zip")


def test_invalid_format_keyword(github, make_repository):
    repository = make_repository([{
        "id": "a", "username": "user", "branch": "main", "assets": {"icon.png": "{unknown}/icon.png"}}])
    with pytest.raises(InvalidSchemaError):
        repository.get_asset("a", "icon.png")


def test_entry_token_overrides_repository_token(github, make_repository):
    repository = make_repository([
        {"id": "a", "username": "user", "branch": "main", "token": "entry-token"},
        {"id": "b", "username": "user", "branch": "main"},
    ], token="global-token")
    repository.get_asset("a", "addon.xml")
    repository.get_asset("b", "addon.xml")
    assert github.repo("user", "a").calls[-1][-1] == "entry-token"
    assert github.repo("user", "b").calls[-1][-1] == "global-token"


# addons.xml


def test_addons_xml_keeps_entry_order_and_skips_broken_addons(github, make_repository):
    github.repo("user", "z").contents["addon.xml"] = addon_xml("z")
    github.repo("user", "broken").contents["addon.xml"] = b"<addon"
    github.repo("user", "a").contents["addon.xml"] = addon_xml("a")
    repository = make_repository([
        {"id": "z", "username": "user", "branch": "main"},
        {"id": "broken", "username": "user", "branch": "main"},
        {"id": "a", "username": "user", "branch": "main"},
    ])
    xml = repository.get_addons_xml()
    assert xml.startswith(b"<addons>") or xml.startswith(b"<?xml")
    assert ids_in(xml) == ["z", "a"]
    assert repository.get_addons_xml_md5() == hashlib.md5(xml).hexdigest().encode("utf-8")


def test_addons_xml_keeps_entry_order_when_fetched_concurrently(github, make_repository):
    ids = ["first", "second", "third", "fourth"]
    for addon_id in ids:
        github.repo("user", addon_id).contents["addon.xml"] = addon_xml(addon_id)
    github.repo("user", "first").delay = 0.2  # finishes last
    repository = make_repository([{"id": i, "username": "user", "branch": "main"} for i in ids], max_threads=4)
    assert ids_in(repository.get_addons_xml()) == ids


def test_addons_xml_skips_addons_that_fail_to_load(github, make_repository):
    github.repo("user", "a").contents["addon.xml"] = addon_xml("a")
    github.repo("user", "api-error").contents["addon.xml"] = GitHubApiError("HTTP 404", 404)
    github.repo("user", "b").contents["addon.xml"] = addon_xml("b")
    repository = make_repository([
        {"id": "a", "username": "user", "branch": "main"},
        {"id": "api-error", "username": "user", "branch": "main"},
        {"id": "http-error", "username": "user", "branch": "main"},  # no addon.xml: HTTP 404 response
        {"id": "b", "username": "user", "branch": "main"},
    ])
    assert ids_in(repository.get_addons_xml()) == ["a", "b"]


def test_addons_xml_fails_on_temporary_errors(github, make_repository):
    # A partial addons.xml would make Kodi drop the missing add-ons until its next update
    github.repo("user", "a").contents["addon.xml"] = addon_xml("a")
    github.repo("user", "b").contents["addon.xml"] = GitHubApiError("HTTP 500", 500)
    repository = make_repository([
        {"id": "a", "username": "user", "branch": "main"},
        {"id": "b", "username": "user", "branch": "main"},
    ])
    with pytest.raises(GitHubApiError):
        repository.get_addons_xml()

    github.repo("user", "b").contents["addon.xml"] = addon_xml("b")
    assert ids_in(repository.get_addons_xml()) == ["a", "b"]


def test_addons_xml_is_cached_until_cleared(github, make_repository):
    state = github.repo("user", "a")
    state.contents["addon.xml"] = addon_xml("a", "1.0.0")
    repository = make_repository([{"id": "a", "username": "user", "branch": "main"}])
    assert b'version="1.0.0"' in repository.get_addons_xml()

    state.contents["addon.xml"] = addon_xml("a", "2.0.0")
    assert b'version="1.0.0"' in repository.get_addons_xml()

    repository.clear_cache()
    assert b'version="2.0.0"' in repository.get_addons_xml()


# Tag matching


@pytest.mark.parametrize("version, tag_pattern, tag, expected", [
    ("1.0", None, "1.0", True),
    ("1.0", None, "v1.0", True),
    ("1.0", None, "v1.0.0", True),
    ("1.0", None, "v1.1", False),
    ("1.0", r"^release-(.+)$", "release-1.0", True),
    ("1.0", r"^release-(.+)$", "v1.0", False),
    ("1.0", r"^(?P<prefix>\w+)-(?P<version>.+)$", "stable-1.0", True),
    ("1.0", r"^v", "v1.0", True),
])
def test_tag_match_predicate(version, tag_pattern, tag, expected):
    pattern = re.compile(tag_pattern) if tag_pattern else None
    assert bool(TagMatchPredicate(version, tag_pattern=pattern)(tag)) is expected


@pytest.mark.parametrize("tag_pattern, tag, expected", [
    (None, "v1.0", "v1.0"),
    (r"^v", "v1.0", "v1.0"),
    (r"^v", "release-1.0", None),
    (r"^release-(.+)$", "release-1.0", "1.0"),
    (r"^(?P<channel>\w+)-(?P<version>.+)$", "stable-1.0", "1.0"),
])
def test_tag_parser(tag_pattern, tag, expected):
    pattern = re.compile(tag_pattern) if tag_pattern else None
    assert TagParser(pattern).get_version(tag) == expected
