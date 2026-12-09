"""The update check. GitHub is never contacted here: every request is replaced by a fake."""
import io
import json
import urllib.error

import pytest

from timer_app import updater


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, headers=None):
        super().__init__(body)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def release(tag="v1.2.0", assets=None, body="New subtopics"):
    return {"tag_name": tag, "body": body, "assets": assets if assets is not None else [{
        "name": "TrainerSessionTimer-Setup-1.2.0.exe",
        "browser_download_url": "https://github.com/owner/repo/releases/download/v1.2.0/TrainerSessionTimer-Setup-1.2.0.exe",
        "size": 4,
    }]}


def opener_returning(payload):
    def opener(request, timeout=None):
        return FakeResponse(json.dumps(payload).encode("utf-8"))
    return opener


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(updater, "UPDATE_REPO", "owner/repo")


def test_version_comparison():
    assert updater.parse_version("v1.10.0") == (1, 10, 0)
    assert updater.is_newer("1.2.0", "1.1.0")
    assert not updater.is_newer("1.1.0", "1.1.0")
    assert not updater.is_newer("1.0.9", "1.1.0")
    with pytest.raises(ValueError):
        updater.parse_version("latest")


def test_not_configured_means_no_network_call(monkeypatch):
    monkeypatch.setattr(updater, "UPDATE_REPO", "OWNER/REPO")
    called = []
    with pytest.raises(updater.UpdateError):
        updater.check_latest(opener=lambda *a, **k: called.append(1))
    assert called == []


def test_newer_release_is_reported(configured):
    info = updater.check_latest(opener=opener_returning(release()))
    assert info["version"] == "1.2.0"
    assert info["asset_name"] == "TrainerSessionTimer-Setup-1.2.0.exe"
    assert info["notes"] == "New subtopics"


def test_same_or_older_release_means_up_to_date(configured):
    assert updater.check_latest(opener=opener_returning(release(tag="v1.1.0"))) is None


def test_release_without_installer_is_refused(configured):
    with pytest.raises(updater.UpdateError):
        updater.check_latest(opener=opener_returning(release(assets=[])))


def test_download_from_untrusted_host_is_refused(configured):
    bad = release(assets=[{"name": "TrainerSessionTimer-Setup-1.2.0.exe",
                           "browser_download_url": "https://example.com/evil.exe", "size": 4}])
    with pytest.raises(updater.UpdateError):
        updater.check_latest(opener=opener_returning(bad))


def test_unreachable_github_gives_a_friendly_message(configured):
    def offline(request, timeout=None):
        raise urllib.error.URLError("no route")
    with pytest.raises(updater.UpdateError) as info:
        updater.check_latest(opener=offline)
    assert "could not reach GitHub" in str(info.value)


def test_download_checks_size_and_program_header(configured, tmp_path, monkeypatch):
    info = {"asset_name": "TrainerSessionTimer-Setup-1.2.0.exe",
            "download_url": "https://github.com/x/y/releases/download/v1/a.exe", "size": 4}
    path = updater.download_installer(info, opener=lambda r, timeout=None: FakeResponse(b"MZ\x90\x00"))
    assert open(path, "rb").read() == b"MZ\x90\x00"

    with pytest.raises(updater.UpdateError):  # right size, but not a Windows program
        updater.download_installer(dict(info, size=6), opener=lambda r, timeout=None: FakeResponse(b"<html>"))
    with pytest.raises(updater.UpdateError):
        updater.download_installer(dict(info, size=99),
                                   opener=lambda r, timeout=None: FakeResponse(b"MZ\x90\x00"))
