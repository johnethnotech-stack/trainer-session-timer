"""Checks GitHub for a newer release and installs it.

This runs only when the trainer clicks **Check for updates**. The app never checks in the
background. The check makes one HTTPS request to the GitHub release page of UPDATE_REPO. It sends
no training data and no personal details, only a generic app name and version in the User-Agent.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request

from . import VERSION

# GitHub repository that publishes releases, as "owner/name". Empty = updates are not set up yet.
UPDATE_REPO = "johnethnotech-stack/trainer-session-timer"

INSTALLER_PREFIX = "TrainerSessionTimer-Setup-"
TIMEOUT_SECONDS = 20
ALLOWED_DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")


class UpdateError(Exception):
    """The update could not be checked or downloaded. The message is shown to the trainer."""


def updates_configured() -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", UPDATE_REPO)) and UPDATE_REPO != "OWNER/REPO"


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3). Raises ValueError for anything else."""
    cleaned = text.strip().lstrip("vV")
    if not re.fullmatch(r"\d+(\.\d+)*", cleaned):
        raise ValueError(f"Not a version number: {text!r}")
    return tuple(int(part) for part in cleaned.split("."))


def is_newer(latest: str, current: str = VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def find_installer_asset(release: dict) -> dict | None:
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if name.startswith(INSTALLER_PREFIX) and name.lower().endswith(".exe"):
            return asset
    return None


def check_latest(repo: str = UPDATE_REPO, opener=urllib.request.urlopen) -> dict | None:
    """Return details of the latest release that has an installer, or None if there is no newer one.

    Raises UpdateError when GitHub cannot be reached or the answer is not usable.
    """
    if not updates_configured():
        raise UpdateError("Updates are not set up for this version yet.")
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"TrainerSessionTimer/{VERSION}",
    })
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            release = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("No published release was found yet.") from exc
        raise UpdateError(f"GitHub did not answer the update check (error {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("The update check could not reach GitHub. Check the internet connection and try again.") from exc
    except ValueError as exc:
        raise UpdateError("The update information from GitHub could not be read.") from exc

    tag = str(release.get("tag_name", ""))
    try:
        if not is_newer(tag):
            return None
    except ValueError as exc:
        raise UpdateError(f"The latest release has an unclear version name: {tag!r}.") from exc
    asset = find_installer_asset(release)
    if asset is None:
        raise UpdateError(f"Release {tag} has no installer file attached yet.")
    download_url = asset.get("browser_download_url", "")
    if not _trusted_url(download_url):
        raise UpdateError("The installer is not hosted on GitHub, so it will not be downloaded.")
    return {
        "version": tag.lstrip("vV"),
        "notes": (release.get("body") or "").strip(),
        "asset_name": asset["name"],
        "download_url": download_url,
        "size": int(asset.get("size") or 0),
    }


def _trusted_url(url: str) -> bool:
    return url.startswith("https://") and any(
        url.split("/")[2] == host or url.split("/")[2].endswith("." + host) for host in ALLOWED_DOWNLOAD_HOSTS)


def download_installer(info: dict, progress=None, opener=urllib.request.urlopen) -> str:
    """Download the installer to a temporary folder and check it. Returns the file path."""
    folder = tempfile.mkdtemp(prefix="TrainerSessionTimer-update-")
    path = os.path.join(folder, info["asset_name"])
    request = urllib.request.Request(info["download_url"], headers={
        "User-Agent": f"TrainerSessionTimer/{VERSION}",
    })
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response, open(path, "wb") as handle:
            total = int(response.headers.get("Content-Length") or info.get("size") or 0)
            received = 0
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                received += len(chunk)
                if progress and total:
                    progress(received / total)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("The installer could not be downloaded. Please try again.") from exc

    if info.get("size") and os.path.getsize(path) != info["size"]:
        raise UpdateError("The downloaded installer is incomplete. Please try again.")
    with open(path, "rb") as handle:
        if handle.read(2) != b"MZ":  # every Windows program starts with these two bytes
            raise UpdateError("The downloaded file is not a Windows installer.")
    return path


def start_installer(path: str) -> None:
    """Run the installer silently with a progress window. The app must close before this runs.

    The installer restarts the app when it finishes (see the [Run] section of the installer script).
    """
    subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], close_fds=True)
