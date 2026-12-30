"""The only code that talks to an AI service, Google's Gemini. It runs only when a coach presses an AI button.

The key is read from the environment each time. It is never stored, logged, or sent to the page.
"""

import json
import os
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

MODEL = "gemini-3.8-flash"
ADDRESS = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
SECONDS = 60  # one answer. The coach is waiting, and the page has an answer without AI to fall back on
ROOM = 16000  # tokens, thinking included
# The data's license only allows AI tools that do not train on it. Google trains on what its free tier is sent, and not on what its paid tier is.
SET_UP = "Set GEMINI_API_KEY, from a Google project with billing on, and restart the app."
DECLINED = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}
MOST = 1 << 22  # bytes of an answer we will read


class NoAnswer(Exception):
    """Why there is no AI answer, in words for the page."""


class NotSent(NoAnswer):
    """Nothing left this computer."""


class NoKey(NotSent):
    """No key is set. That is a normal way to run the app, so the page does not ask for one."""


class _StayPut(HTTPRedirectHandler):
    """The key goes to the address above and nowhere else."""

    def redirect_request(self, *_: object) -> None:
        return None


OPENER = build_opener(_StayPut)


def ready() -> bool:
    """Whether a key is set. Without one the page says nothing about AI services or keys."""
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def request(system: str, words: str, schema: dict, thinking: str = "MEDIUM") -> dict:
    """Everything sent, apart from the key. The page shows this same dictionary."""
    return {"store": False,  # asks Google not to log the request
            "systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": words}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema, "maxOutputTokens": ROOM,
                                 "thinkingConfig": {"thinkingLevel": thinking}}}


def ask(system: str, words: str, schema: dict, thinking: str = "MEDIUM") -> object:
    """One answer in the shape of `schema`, or None when what came back could not be read."""
    answer = _send(request(system, words, schema, thinking))
    try:
        if (answer.get("promptFeedback") or {}).get("blockReason"):
            raise NoAnswer("The AI declined to write this.")
        found = answer["candidates"][0]
        if found.get("finishReason") in DECLINED:
            raise NoAnswer("The AI declined to write this.")
        if found.get("finishReason") != "STOP":
            return None  # cut short, or broken off
        return json.loads("".join(p.get("text", "") for p in found["content"]["parts"] if not p.get("thought")))
    except (KeyError, IndexError, TypeError, AttributeError, ValueError):
        return None


def _send(whole: dict) -> object:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise NoKey
    if not key.isascii() or not key.isprintable() or " " in key:
        raise NotSent(f"The API key has a space, a line break or an odd character in it. {SET_UP}")
    try:
        with OPENER.open(Request(ADDRESS, json.dumps(whole).encode(), {"Content-Type": "application/json", "x-goog-api-key": key}), timeout=SECONDS) as answer:
            return json.loads(answer.read(MOST))
    except HTTPError as error:
        raise NoAnswer(_why(error)) from error
    except TimeoutError as error:
        raise NoAnswer(f"The AI took longer than {SECONDS} seconds.") from error
    except URLError as error:
        raise NoAnswer(f"The AI took longer than {SECONDS} seconds." if isinstance(error.reason, TimeoutError)
                       else "The AI could not be reached. Check the internet connection.") from error
    except (OSError, HTTPException) as error:
        raise NoAnswer("The AI could not be reached. Check the internet connection.") from error
    except ValueError as error:
        raise NoAnswer("The AI's answer could not be read.") from error


def _why(error: HTTPError) -> str:
    """Google answers 400 for a wrong key as well as for a wrong request, and names the first one in the body."""
    code = error.code
    try:
        body = error.read(MOST)
    except (OSError, HTTPException):
        body = b""
    if code in (401, 403) or b"API_KEY_INVALID" in body:
        return "The API key was not accepted."
    if code == 402:
        return "This key's Google project has no credit left."
    if code == 429:
        return "The AI is limiting requests from this key. Wait a minute, then try again."
    if code == 504:
        return "The AI took too long to answer. Try again."
    return "The AI service is having trouble. Try again later." if code >= 500 else f"The AI service did not accept the request (error {code})."
