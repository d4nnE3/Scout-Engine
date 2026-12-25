"""Signing in on this computer: one account, or the demo with no account.

This keeps a coach's screen closed to a passer-by. It does not make the app safe to host: anyone who can reach it can open the demo.
The password is never kept, only its scrypt hash. Sessions live in memory, so they end when the app stops.
"""

import hashlib
import hmac
import json
import os
import secrets
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from time import monotonic

FILE = "account.json"
SCRYPT = {"n": 2**15, "r": 8, "p": 3}  # about 32 MB and a tenth of a second or more for each guess
SHORTEST, LONGEST, LONGEST_NAME = 8, 256, 64
FREE_TRIES = 5  # wrong passwords in a row before we slow down
LONGEST_WAIT = 60  # seconds
MOST_SESSIONS = 50


class Refused(Exception):
    """Why someone could not sign in, in words for the page. `wait` is how many seconds to hold off."""

    def __init__(self, why: str, wait: int = 0):
        super().__init__(why)
        self.wait = wait


class Damaged(Exception):
    """The account file cannot be read. This must never look like having no account."""


def hashed(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # The same letters can be typed as different bytes on another keyboard, so make them one form first.
    return hashlib.scrypt(unicodedata.normalize("NFKC", password).encode(), salt=salt, n=n, r=r, p=p, maxmem=256 * r * (n + p) + 2**20, dklen=32)


class Gate:
    """Who may come in. Every try holds the lock, so many guesses at once are no faster than one at a time."""

    def __init__(self, folder: Path, clock: Callable[[], float] = monotonic):
        self.file, self.clock, self.lock = folder / FILE, clock, threading.Lock()
        self.sessions: OrderedDict[str, str] = OrderedDict()  # token -> name, or "" for the demo
        self.wrong, self.until = 0, 0.0

    def account(self) -> dict | None:
        try:
            found = json.loads(self.file.read_text(encoding="utf-8"))
            bytes.fromhex(found["salt"]), bytes.fromhex(found["hash"]), found["name"].strip()
            if not all(isinstance(found["scrypt"][k], int) for k in SCRYPT):
                raise TypeError("scrypt")
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise Damaged(str(self.file)) from error
        return found

    def create(self, name: str, password: str) -> str:
        """The first run only. After that the account can be replaced by deleting its file, which needs this computer's files."""
        name = name.strip()
        if not 1 <= len(name) <= LONGEST_NAME or not name.isprintable():
            raise Refused(f"Choose a username of up to {LONGEST_NAME} letters.")
        if not SHORTEST <= len(password) <= LONGEST:
            raise Refused(f"Choose a password of {SHORTEST} to {LONGEST} characters.")
        with self.lock:
            if self.account():
                raise Refused("This app already has an account. Sign in instead.")
            salt = secrets.token_bytes(16)
            text = json.dumps({"name": name, "salt": salt.hex(), "hash": hashed(password, salt, **SCRYPT).hex(), "scrypt": SCRYPT})
            self.file.parent.mkdir(parents=True, exist_ok=True)
            part = self.file.with_suffix(".part")  # written whole and then moved, so a crash cannot leave half an account
            part.unlink(missing_ok=True)
            with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
                out.write(text)
            part.replace(self.file)
            return self._open(name)

    def sign_in(self, name: str, password: str) -> str:
        with self.lock:
            left = self.until - self.clock()
            if left > 0:
                raise Refused("Too many wrong tries.", wait=int(left) + 1)
            account = self.account()
            if not account:
                raise Refused("There is no account yet. Create one first.")
            # Hash even when the name is wrong, so the time taken does not say which part was.
            try:
                tried = hashed(password[:LONGEST], bytes.fromhex(account["salt"]), **account["scrypt"])
            except (ValueError, TypeError, OverflowError, MemoryError) as error:  # settings no hash can use
                raise Damaged(str(self.file)) from error
            right = len(password) <= LONGEST and hmac.compare_digest(tried, bytes.fromhex(account["hash"]))
            if right & hmac.compare_digest(name.strip().encode(), account["name"].encode()):
                self.wrong = 0
                return self._open(account["name"])
            self.wrong += 1
            wait = min(2 ** (self.wrong - FREE_TRIES), LONGEST_WAIT) if self.wrong >= FREE_TRIES else 0
            self.until = self.clock() + wait
            raise Refused("That username and password do not match.", wait=wait)

    def demo(self) -> str:
        with self.lock:
            return self._open("")

    def _open(self, name: str) -> str:
        token = secrets.token_urlsafe(32)
        self.sessions[token] = name
        while len(self.sessions) > MOST_SESSIONS:
            self.sessions.popitem(last=False)
        return token

    def who(self, token: str) -> str | None:
        """The name signed in, "" for the demo, or None for nobody."""
        return self.sessions.get(token)

    def sign_out(self, token: str) -> None:
        with self.lock:
            self.sessions.pop(token, None)


def cookie_name(port: int) -> str:
    """Browsers share cookies between ports, so two copies of the app would otherwise sign each other out."""
    return f"scout_session_{port}"


def token_in(header: str, port: int) -> str:
    try:
        found = SimpleCookie(header).get(cookie_name(port))
    except CookieError:
        return ""
    return found.value if found else ""


def set_cookie(token: str, port: int) -> str:
    """HttpOnly: no script can read it. Strict: another website cannot use it. No date: it goes when the browser closes."""
    return f"{cookie_name(port)}={token}; Path=/; HttpOnly; SameSite=Strict" + ("" if token else "; Max-Age=0")
