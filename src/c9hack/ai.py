"""The only code that talks to an AI service. It is used when ANTHROPIC_API_KEY is set, and only when a coach asks.

The key is read from the environment each time. It is never stored, logged, or sent to the page.
"""

import json
import os

MODEL = "claude-opus-5-6"
SECONDS = 60  # one answer. The coach is waiting, and the page already has a report without AI
ROOM = 16000  # tokens, thinking included


class NoAnswer(Exception):
    """Why there is no AI answer, in words for the page."""


class NotSent(NoAnswer):
    """Nothing left this computer."""


def key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def request(system: str, messages: list[dict], schema: dict) -> dict:
    """Everything sent, apart from the key. The page shows this same dictionary."""
    return {"model": MODEL, "max_tokens": ROOM, "system": system, "messages": messages,
            # If a safety filter declines, Anthropic tries again on another of its models instead of giving up.
            "fallbacks": "default", "betas": ["server-side-fallback-2026-07-01"],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}}


def ask(system: str, messages: list[dict], schema: dict, http_client: object = None) -> object:
    """One answer in the shape of `schema`, or None when what came back could not be read. `http_client` is for tests."""
    if not key():
        raise NotSent("No API key is set.")
    if not key().isascii() or any(c.isspace() for c in key()):
        raise NotSent("The API key has a space, a line break or an odd character in it. Set ANTHROPIC_API_KEY again.")
    try:
        import anthropic  # here, so the app starts quickly and runs without it
    except ImportError as missing:
        raise NotSent("The anthropic package is not installed. Run: uv sync") from missing
    try:
        client = anthropic.Anthropic(api_key=key(), timeout=SECONDS, max_retries=0, http_client=http_client)
        answer = client.beta.messages.create(**request(system, messages, schema))
    except anthropic.APITimeoutError as error:
        raise NoAnswer(f"The AI took longer than {SECONDS} seconds.") from error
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
    if answer.stop_reason == "refusal":
        raise NoAnswer("The AI declined to write this report.")
    if answer.stop_reason != "end_turn":
        return None  # cut short, or it never matched the schema
    try:
        return json.loads(next(b.text for b in reversed(answer.content) if b.type == "text"))
    except (StopIteration, ValueError):
        return None
