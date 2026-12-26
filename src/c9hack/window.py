"""Shows the app in a window of its own, without tabs or an address bar.

Chrome and Edge can do this for any address, so it needs no package. Without either, the normal browser opens instead."""

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

SIZE = "1440,900"
MAC = {"com.google.Chrome": "Google Chrome.app", "com.microsoft.edgemac": "Microsoft Edge.app"}
WINDOWS = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
LINUX = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "microsoft-edge-stable")


def find_browser() -> Path | None:
    """Chrome if it is there, then Edge."""
    if sys.platform == "darwin":
        return next(filter(None, (_mac_app(bundle, name) for bundle, name in MAC.items())), None)
    if sys.platform == "win32":
        folders = [Path(os.environ[name]) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(name)]
        return next((folder / name for name in WINDOWS for folder in folders if (folder / name).is_file()), None)
    return next((Path(found) for name in LINUX if (found := shutil.which(name))), None)


def _mac_app(bundle: str, name: str) -> Path | None:
    for folder in (Path("/Applications"), Path.home() / "Applications"):
        if (folder / name).is_dir():
            return folder / name
    try:  # it can be kept anywhere, so ask Spotlight
        found = subprocess.run(["mdfind", f"kMDItemCFBundleIdentifier == '{bundle}'"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return next((Path(line) for line in found.splitlines() if Path(line).is_dir()), None)


def command(browser: Path, address: str) -> list[str]:
    asked = [f"--app={address}", f"--window-size={SIZE}"]
    return ["open", "-na", str(browser), "--args", *asked] if sys.platform == "darwin" else [str(browser), *asked]


def show(address: str, own_window: bool = True) -> None:
    if own_window and (browser := find_browser()):
        try:
            # The browser gets a session of its own, so stopping the app never closes the person's other windows.
            started = subprocess.Popen(command(browser, address), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if sys.platform != "darwin" or started.wait(timeout=20) == 0:  # on a Mac, `open` answers at once and says if it failed
                return
        except subprocess.TimeoutExpired:
            return  # still opening
        except OSError:
            pass
    webbrowser.open(address)
