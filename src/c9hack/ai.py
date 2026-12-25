"""The only code that talks to an AI service. It is used when ANTHROPIC_API_KEY is set, and only when a coach asks.

The key is read from the environment each time. It is never stored, logged, or sent to the page.
"""

import json
import os
from collections.abc import Callable
from time import monotonic

MODEL = "claude-opus-5-6"
SECONDS = 60  # one answer. The coach is waiting, and the page already has a report without AI
ROOM = 16000  # tokens, thinking included


class NoAnswer(Exception):
    """Why there is no AI answer, in words for the page."""


class NotSent(NoAnswer):
    """Nothing left this computer."""


def key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def request(system: str, messages: list[dict], schema: dict, tools: list[dict] | None = None, more: bool = True) -> dict:
    """Everything sent, apart from the key. The page shows this same dictionary. `more` is False once no lookups are left."""
    out = {"model": MODEL, "max_tokens": ROOM, "system": system, "messages": messages,
           # If a safety filter declines, Anthropic tries again on another of its models instead of giving up.
           "fallbacks": "default", "betas": ["server-side-fallback-2026-07-01"],
           "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}}
    return out | ({"tools": tools, "tool_choice": {"type": "auto" if more else "none"}} if tools else {})


def ask(system: str, messages: list[dict], schema: dict, http_client: object = None) -> object:
    """One answer in the shape of `schema`, or None when what came back could not be read. `http_client` is for tests."""
    return _read(_send(request(system, messages, schema), SECONDS, http_client))


def ask_with_lookups(system: str, messages: list[dict], schema: dict, tools: list[dict], use: Callable[[str, dict], str], until: float,
                     lookups: int, http_client: object = None) -> object:
    """The same, but the AI may first look things up with `tools`. `use` answers a lookup. It stops at `lookups` of them, or at the time `until`.

    `messages` grows by every turn and is never changed otherwise, because the AI's own notes are only valid in the conversation they came from.
    """
    done = sum(len(m["content"]) for m in messages if m["role"] == "user" and isinstance(m["content"], list))
    while True:
        left = until - monotonic()
        if left < 1:
            raise NoAnswer("The AI took too long.")
        answer = _send(request(system, messages, schema, tools, more=done < lookups), min(left, SECONDS), http_client)
        if answer.stop_reason not in ("tool_use", "end_turn"):
            return _read(answer)  # refused or cut short. Nothing in it may run or be kept
        messages.append({"role": "assistant", "content": answer.content})
        if answer.stop_reason == "end_turn":
            return _read(answer)
        results = []
        for call in (b for b in answer.content if b.type == "tool_use"):
            done += 1
            found, wrong = "No lookups are left. Write your answer from what you have.", True
            if done <= lookups:
                try:
                    found, wrong = use(call.name, call.input), False
                except LookupError as error:
                    found = str(error)
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": found, "is_error": wrong})
        messages.append({"role": "user", "content": results})


def _read(answer: object) -> object:
    if answer.stop_reason == "refusal":
        raise NoAnswer("The AI declined to write this.")
    if answer.stop_reason != "end_turn":
        return None  # cut short, or it never matched the schema
    try:
        return json.loads(next(b.text for b in reversed(answer.content) if b.type == "text"))
    except (StopIteration, ValueError):
        return None


def _send(whole: dict, seconds: float, http_client: object) -> object:
    if not key():
        raise NotSent("No API key is set.")
    if not key().isascii() or any(c.isspace() for c in key()):
        raise NotSent("The API key has a space, a line break or an odd character in it. Set ANTHROPIC_API_KEY again.")
    try:
        import anthropic  # here, so the app starts quickly and runs without it
    except ImportError as missing:
        raise NotSent("The anthropic package is not installed. Run: uv sync") from missing
    try:
        client = anthropic.Anthropic(api_key=key(), timeout=seconds, max_retries=0, http_client=http_client)
        return client.beta.messages.create(**whole)
    except anthropic.APITimeoutError as error:
        raise NoAnswer(f"The AI took longer than {seconds:.0f} seconds.") from error
    except anthropic.APIConnectionError as error:
        raise NoAnswer("The AI could not be reached. Check the internet connection.") from error
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
        raise NoAnswer("The API key was not accepted.") from error
    except anthropic.RateLimitError as error:
        raise NoAnswer("The AI is limiting requests from this key. Wait a minute, then try again.") from error
    except anthropic.APIStatusError as error:
        raise NoAnswer("The AI service is having trouble. Try again later." if error.status_code >= 500
                       else f"The AI service did not accept the request (error {error.status_code}).") from error
    except anthropic.APIError as error:
        raise NoAnswer("The AI's answer could not be read.") from error
