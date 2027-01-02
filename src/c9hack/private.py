"""What a coach types into the app: their own marks, notes and roster. It never leaves this computer, and never touches a count.

The account's are in one file that only this computer user can open. It is not encrypted. Each demo session has its own in memory, gone when it
signs out or the app stops, and never sees the account's. Nothing here may go into an address, a log, an error, a shared cache or an AI message.
"""

import json
import os
import threading
from collections import OrderedDict
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from c9hack.analysis import roster

FILE = "private.json"
NOTHING = {"marks": [], "roster": roster.empty()}
MOST_DEMOS = 50  # as many as there can be sessions


class Damaged(Exception):
    """The file cannot be read. This must never look like having nothing saved, or the next change would wipe it."""


def write_whole(file: Path, text: str) -> None:
    """Readable by this computer user only. Written whole and then moved, so a crash cannot leave half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(".part")
    part.unlink(missing_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
        out.write(text)
    part.replace(file)


class Private:
    """`name` is who is signed in: the account's name, or "" for the demo. `token` tells one demo session from another."""

    def __init__(self, folder: Path):
        self.file, self.lock = folder / FILE, threading.Lock()
        self.demos: OrderedDict[str, dict] = OrderedDict()

    def read(self, token: str, name: str) -> dict:
        with self.lock:
            return deepcopy(self._read(token, name))

    def _read(self, token: str, name: str) -> dict:
        if not name:
            return self.demos.get(token, NOTHING)
        try:
            found = json.loads(self.file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return NOTHING
        except (OSError, ValueError, RecursionError):
            raise Damaged(str(self.file)) from None  # the reason could quote what is in the file
        if not isinstance(found, dict) or not isinstance(found.get("marks"), list) or not all(isinstance(m, dict) for m in found["marks"]):
            raise Damaged(str(self.file))
        found = NOTHING | found  # a file from before the roster has none
        if not roster.whole(found["roster"]):
            raise Damaged(str(self.file))
        return found

    def change(self, token: str, name: str, how: Callable[[dict], dict]) -> None:
        """Read, change and keep, with nobody else in between."""
        with self.lock:
            new = how(deepcopy(self._read(token, name)))
            if name:
                return write_whole(self.file, json.dumps(new, indent=1))
            self.demos[token] = new
            while len(self.demos) > MOST_DEMOS:
                self.demos.popitem(last=False)

    def delete(self, token: str, name: str) -> None:
        """All of it, even a file that cannot be read."""
        with self.lock:
            self.demos.pop(token, None)
            if name:
                self.file.unlink(missing_ok=True)

    def leave(self, token: str) -> None:
        """A demo session ended."""
        with self.lock:
            self.demos.pop(token, None)
