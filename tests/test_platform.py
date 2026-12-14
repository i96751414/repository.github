import importlib

import pytest

from lib.platform import os_platform
from lib.platform.definitions import PlatformError


@pytest.fixture
def kodi_platform(fake_kodi_modules):
    import lib.platform.kodi_platform as module
    return importlib.reload(module)


@pytest.mark.parametrize("raw, expected", [
    ("Linux x86 64-bit", "linux-x64"),
    ("Linux x86 32-bit", "linux-x86"),
    ("Linux ARM 64-bit", "linux-arm64"),
    ("Linux ARM 32-bit", "linux-armv7"),
    ("webOS ARM 32-bit", "linux-armv7"),
    ("Android ARM 64-bit", "android-arm64"),
    ("Android ARM 32-bit", "android-arm"),
    ("Android x86 64-bit", "android-x64"),
    ("Windows NT x86 64-bit", "windows-x64"),
    ("Windows NT x86 32-bit", "windows-x86"),
    ("macOS x86 64-bit", "darwin-x64"),
    ("macOS ARM 64-bit", "darwin-arm64"),
    ("iOS ARM 64-bit", "darwin-arm64"),
    ("Windows NT ARM 64-bit", "windows-arm64"),
])
def test_kodi_platform(kodi_platform, monkeypatch, raw, expected):
    monkeypatch.setattr(kodi_platform, "dump_platform", lambda: raw)
    assert kodi_platform.get_platform().name() == expected


@pytest.mark.parametrize("raw", [
    "unknown",
    "FreeBSD x86 64-bit",
    "WebAssembly unknown CPU family 32-bit",
    "Linux MIPS 32-bit",
    "Windows NT ARM 32-bit",
])
def test_kodi_platform_unsupported(kodi_platform, monkeypatch, raw):
    monkeypatch.setattr(kodi_platform, "dump_platform", lambda: raw)
    with pytest.raises(PlatformError):
        kodi_platform.get_platform()


@pytest.mark.parametrize("system, machine, maxsize, android, expected", [
    ("Linux", "x86_64", 2 ** 63 - 1, False, "linux-x64"),
    ("Linux", "i686", 2 ** 31 - 1, False, "linux-x86"),
    ("Linux", "aarch64", 2 ** 63 - 1, False, "linux-arm64"),
    ("Linux", "aarch64", 2 ** 31 - 1, False, "linux-armv7"),
    ("Linux", "armv7l", 2 ** 31 - 1, False, "linux-armv7"),
    ("Linux", "armv6l", 2 ** 31 - 1, False, "linux-arm"),
    ("Linux", "aarch64", 2 ** 63 - 1, True, "android-arm64"),
    ("Linux", "armv7l", 2 ** 31 - 1, True, "android-arm"),
    ("Darwin", "x86_64", 2 ** 63 - 1, False, "darwin-x64"),
    ("Darwin", "arm64", 2 ** 63 - 1, False, "darwin-arm64"),
])
def test_os_platform(monkeypatch, system, machine, maxsize, android, expected):
    monkeypatch.setattr(os_platform.platform, "system", lambda: system)
    monkeypatch.setattr(os_platform.platform, "machine", lambda: machine)
    monkeypatch.setattr(os_platform.platform, "release", lambda: "1.0")
    monkeypatch.setattr(os_platform.sys, "maxsize", maxsize)
    if android:
        monkeypatch.setenv("ANDROID_STORAGE", "/storage")
    else:
        monkeypatch.delenv("ANDROID_STORAGE", raising=False)
    assert os_platform.get_platform().name() == expected


@pytest.mark.parametrize("machine, build, expected", [
    ("x86", "win32", "windows-x86"),
    ("AMD64", "win32", "windows-x86"),  # 32-bit Kodi on 64-bit Windows
    ("AMD64", "win-amd64", "windows-x64"),
    ("ARM64", "win-arm64", "windows-arm64"),
    ("ARM64", "win-amd64", "windows-x64"),  # emulated x64 Kodi on ARM64
    ("ARM64", "win32", "windows-x86"),  # emulated x86 Kodi on ARM64
])
def test_os_platform_windows_uses_the_python_build_arch(monkeypatch, machine, build, expected):
    monkeypatch.setattr(os_platform.platform, "system", lambda: "Windows")
    monkeypatch.setattr(os_platform.platform, "machine", lambda: machine)
    monkeypatch.setattr(os_platform.sysconfig, "get_platform", lambda: build)
    assert os_platform.get_platform().name() == expected
