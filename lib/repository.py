import json
import logging
import re
from collections import namedtuple, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from hashlib import md5
from xml.etree import ElementTree  # nosec

from lib.cache import LoadingCache
from lib.github import GitHubRepositoryApi, GitHubApiError
from lib.utils import HTTPResponseError, string_types, is_http_like, request, remove_prefix
from lib.version import try_parse_version, version_sort_key

Addon = namedtuple("Addon", (
    "id", "username", "branch", "assets", "asset_prefix", "repository", "tag_pattern", "token", "platforms"))
EntrySchema = namedtuple("EntrySchema", ("required", "validators"))


class InvalidSchemaError(Exception):
    pass


class InvalidFormatException(Exception):
    pass


class NotFoundException(Exception):
    pass


class AddonNotFound(NotFoundException):
    pass


class AssetNotFound(NotFoundException):
    pass


class ReleaseAssetNotFound(NotFoundException):
    pass


def validate_string(key, value):
    if not isinstance(value, string_types):
        raise InvalidSchemaError("Expected str for '{}'".format(key))


def validate_regex(key, value):
    validate_string(key, value)
    try:
        re.compile(value)
    except re.error as e:
        raise InvalidSchemaError("Invalid regular expression for '{}': {}".format(key, e))


def validate_string_map(key, value):
    if not (isinstance(value, dict)
            and all(isinstance(k, string_types) and isinstance(v, string_types) for k, v in value.items())):
        raise InvalidSchemaError("Expected dict[str, str] for '{}'".format(key))


def validate_string_list(key, value):
    if not (isinstance(value, list) and all(isinstance(v, string_types) for v in value)):
        raise InvalidSchemaError("Expected list[str] for '{}'".format(key))


_entry_schema = EntrySchema(required=("id", "username"), validators=dict(
    id=validate_string,
    username=validate_string,
    branch=validate_string,
    assets=validate_string_map,
    asset_prefix=validate_string,
    repository=validate_string,
    tag_pattern=validate_regex,
    token=validate_string,
    platforms=validate_string_list,
))


def validate_entry_schema(entry):
    if not isinstance(entry, dict):
        raise InvalidSchemaError("Expecting dictionary for entry")
    for key in _entry_schema.required:
        if key not in entry:
            raise InvalidSchemaError("Key '{}' is required".format(key))
    for key, value in entry.items():
        validator = _entry_schema.validators.get(key)
        if not validator:
            raise InvalidSchemaError("Key '{}' is not valid".format(key))
        validator(key, value)


def validate_schema(data):
    if not isinstance(data, (list, tuple)):
        raise InvalidSchemaError("Expecting list/tuple for data")
    for entry in data:
        validate_entry_schema(entry)


def on_not_found(default_factory=lambda: None):
    """
    Makes the decorated function return default_factory() when the resource does not exist (HTTP 404).
    Other errors (rate limiting, server errors...) are raised, so the caches don't keep them.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (GitHubApiError, HTTPResponseError) as e:
                if e.status_code != 404:
                    raise
                logging.debug("%s: not found: %s", func.__name__, e)
                return default_factory()
        return wrapper
    return decorator


class TagParser(object):
    """
    Extracts the version part of tags: their "version" group (or first group) in tag_pattern, or
    the whole tag if the pattern has no groups. Without a tag_pattern (None), every tag matches
    and is its own version.
    """

    def __init__(self, tag_pattern):
        self._tag_pattern = tag_pattern
        self._tag_group = tag_pattern.groupindex.get("version", 1) if tag_pattern and tag_pattern.groups else None

    def get_version(self, tag):
        """Returns the version part of tag, or None when it does not match tag_pattern"""
        if self._tag_pattern is None:
            return tag
        match = self._tag_pattern.match(tag)
        if not match:
            return None
        return tag if self._tag_group is None else match.group(self._tag_group)


class TagMatchPredicate(object):
    def __init__(self, version, tag_pattern=None):
        self._version = version
        self._tag_parser = TagParser(tag_pattern)
        self._parsed_version = try_parse_version(version)

    def __call__(self, tag):
        value = self._tag_parser.get_version(tag)
        if value is None:
            return False
        return value == self._version or (
                self._parsed_version and self._parsed_version == try_parse_version(value))


class Repository(object):
    ZIP_EXTENSION = ".zip"
    VERSION_SEPARATOR = "-"
    RELEASE_ASSET_PREFIX = "release_asset://"

    def __init__(self, files=(), urls=(), max_threads=5, platform=None,
                 cache_ttl=60 * 60, default_branch="main", token=None):
        self.files = files
        self.urls = urls
        self._max_threads = max_threads
        self._default_branch = default_branch
        self._token = token
        self._addons = OrderedDict()

        if platform is None:
            from lib.platform.core import PLATFORM
            self._platform = PLATFORM
        else:
            self._platform = platform

        self._addons_xml_cache = LoadingCache(self._get_addons_xml, cache_ttl)
        self._fallback_ref_cache = LoadingCache(self._get_fallback_ref, cache_ttl)
        self._tags_cache = LoadingCache(self._get_tags, cache_ttl)
        self._release_assets_cache = LoadingCache(self._get_release_assets, cache_ttl)
        self.update()

    def update(self):
        logging.debug("Updating repository")
        addons = OrderedDict()
        for load, sources in ((self._load_url, self.urls), (self._load_file, self.files)):
            for source in sources:
                for addon in self._load_addons(load, source):
                    addons[addon.id] = addon
        # Swapped in one go, so concurrent requests never see a partially loaded repository
        self._addons = addons

    def _load_addons(self, load, source):
        # A broken source must not take the other ones down with it
        try:
            return list(self._parse_addons(load(source)))
        except Exception as e:
            logging.error("Failed loading entries from %s: %s", source, e, exc_info=True)
            return []

    @staticmethod
    def _load_file(path):
        with open(path) as f:
            return json.load(f)

    @staticmethod
    def _load_url(url):
        with request(url) as r:
            r.raise_for_status()
            return r.json()

    def _parse_addons(self, data):
        validate_schema(data)
        platform_name = self._platform.name()
        for addon_data in data:
            addon_id = addon_data["id"]
            platforms = addon_data.get("platforms")
            tag_pattern = addon_data.get("tag_pattern")

            if platforms and platform_name not in platforms:
                logging.debug("Skipping addon %s as it does not support platform %s", addon_id, platform_name)
                continue

            yield Addon(
                id=addon_id,
                username=addon_data["username"],
                branch=addon_data.get("branch"),
                assets=addon_data.get("assets", {}),
                asset_prefix=addon_data.get("asset_prefix", ""),
                repository=addon_data.get("repository", addon_id),
                tag_pattern=re.compile(tag_pattern) if tag_pattern else None,
                token=addon_data.get("token"),
                platforms=platforms,
            )

    def clear_cache(self):
        logging.debug("Clearing repository cache")
        self._addons_xml_cache.clear()
        self._fallback_ref_cache.clear()
        self._tags_cache.clear()
        self._release_assets_cache.clear()

    @on_not_found()
    def _get_addon_xml(self, addon):
        # Broken entries are left out of addons.xml. Other errors (rate limiting, network...) fail the
        # whole addons.xml instead, so Kodi keeps its current add-on list and retries later.
        try:
            with self._get_asset(addon, "addon.xml") as r:
                r.raise_for_status()
                return ElementTree.fromstring(r.content)
        except (NotFoundException, ElementTree.ParseError, InvalidSchemaError) as e:
            logging.error("Skipping addon %s: %s", addon.id, e)
            return None

    def _get_addons_xml(self):
        addons = self._addons.values()
        num_threads = min(self._max_threads, len(addons))
        if num_threads <= 1:
            results = [self._get_addon_xml(addon) for addon in addons]
        else:
            with ThreadPoolExecutor(num_threads) as pool:
                results = list(pool.map(self._get_addon_xml, addons))

        root = ElementTree.Element("addons")
        for result in results:
            if result is not None:
                root.append(result)

        return ElementTree.tostring(root, encoding="utf-8", method="xml")

    def get_addons_xml(self):
        return self._addons_xml_cache.get()

    def get_addons_xml_md5(self):
        m = md5()
        m.update(self.get_addons_xml())
        return m.hexdigest().encode("utf-8")

    def get_asset(self, addon_id, asset):
        addon = self._addons.get(addon_id)
        if addon is None:
            raise AddonNotFound("No such addon: {}".format(addon_id))
        try:
            return self._get_asset(addon, asset)
        except GitHubApiError as e:
            if e.status_code == 404:
                raise AssetNotFound("Asset {} not found for addon {}: {}".format(asset, addon_id, e))
            raise

    def _get_asset(self, addon, asset):
        logging.debug("Getting asset for addon %s: %s", addon.id, asset)
        repo = GitHubRepositoryApi(addon.username, addon.repository, token=addon.token or self._token)
        ref = addon.branch or self._fallback_ref_cache.get(repo, tag_pattern=addon.tag_pattern)
        logging.debug("Using ref %s for addon %s", ref, addon.id)
        formats = dict(
            id=addon.id, username=addon.username, repository=addon.repository,
            ref=ref, system=self._platform.system, arch=self._platform.arch)

        is_zip = asset.startswith(addon.id + self.VERSION_SEPARATOR) and asset.endswith(self.ZIP_EXTENSION)
        if is_zip:
            formats["version"] = asset[len(addon.id) + len(self.VERSION_SEPARATOR):-len(self.ZIP_EXTENSION)]
            asset = "zip"

        try:
            asset_path = self._format(addon.assets[asset], **formats)
        except KeyError:
            if is_zip:
                version = formats["version"]
                zip_ref = self._get_version_tag(repo, version, tag_pattern=addon.tag_pattern, default=ref)
                logging.debug("Automatically detected zip ref. Wanted %s, detected %s", version, zip_ref)
                return repo.get_zip(zip_ref)
            asset_path = self._format(addon.asset_prefix, **formats) + asset

        if asset_path.startswith(self.RELEASE_ASSET_PREFIX):
            release_tag, _, asset_name = asset_path[len(self.RELEASE_ASSET_PREFIX):].rpartition("/")
            if not release_tag or not asset_name:
                raise InvalidSchemaError("Expected {}<tag>/<asset>, got: {}".format(
                    self.RELEASE_ASSET_PREFIX, asset_path))
            asset_id = self._release_assets_cache.get(repo, release_tag).get(asset_name)
            if asset_id is None:
                raise ReleaseAssetNotFound("Unable to find release asset: {}".format(asset_path))
            response = repo.get_release_asset(asset_id)
        elif is_http_like(asset_path):
            response = request(asset_path)
        else:
            response = repo.get_contents(asset_path, ref)

        return response

    def _get_fallback_ref(self, repo, tag_pattern=None):
        if tag_pattern is None:
            ref = self._get_latest_release_tag(repo) or self._get_highest_tag(repo)
        else:
            ref = self._get_highest_tag(repo, tag_pattern) or self._get_latest_release_tag(repo)
        return ref or self._get_repository_default_branch(repo) or self._default_branch

    def _get_highest_tag(self, repo, tag_pattern=None):
        # GitHub lists tags by name (v1.10 before v1.9), so compare their versions instead
        tag_parser = TagParser(tag_pattern)
        sort_keys = OrderedDict()
        for tag in self._tags_cache.get(repo):
            version = tag_parser.get_version(tag)
            if version is not None:
                sort_keys[tag] = version_sort_key(version)
        return max(sort_keys, key=sort_keys.get) if sort_keys else None

    def _get_version_tag(self, repo, version, tag_pattern=None, default=None):
        predicate = TagMatchPredicate(version, tag_pattern=tag_pattern)
        return next((tag for tag in self._tags_cache.get(repo) if predicate(tag)), default)

    @staticmethod
    @on_not_found(list)
    def _get_tags(repo):
        return [remove_prefix(ref.ref, "refs/tags/") for ref in repo.get_refs_tags()]

    @staticmethod
    @on_not_found(dict)
    def _get_release_assets(repo, tag):
        return {asset.name: asset.id for asset in repo.get_release_by_tag(tag).assets}

    @staticmethod
    @on_not_found()
    def _get_latest_release_tag(repo):
        return repo.get_latest_release().tag_name

    @staticmethod
    @on_not_found()
    def _get_repository_default_branch(repo):
        return repo.get_repository_info().default_branch

    @staticmethod
    def _format(value, **formats):
        try:
            return value.format(**formats)
        except KeyError as e:
            raise InvalidSchemaError("Format contains an invalid parameter: {}".format(e))
