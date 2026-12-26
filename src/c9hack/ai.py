"""The only code that talks to an AI service. It runs only when a coach presses the button on the Report page.

The key is read from the environment each time, or a sign-in made with `ant auth login` is used. It is never stored, logged, or sent to the page.
"""

import json
import os

MODEL = "claude-haiku-5-5"  # the owner chose it for its low price
SECONDS = 60  # one answer. The coach is waiting, and the page already has a report without AI
ROOM = 16000  # tokens, thinking included
SET_UP = "Set ANTHROPIC_API_KEY in the terminal, then start the app again."


class NoAnswer(Exception):
    """Why there is no AI answer, in words for the page."""


class NotSent(NoAnswer):
    """Nothing left this computer."""


def request(system: str, messages: list[dict], schema: dict) -> dict:
    """Everything sent, apart from the key. The page shows this same dictionary."""
    return {"model": MODEL, "max_tokens": ROOM, "system": system, "messages": messages,
            # High, because a report that breaks one of our many rules is thrown away.
            "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": schema}}}


def ask(system: str, messages: list[dict], schema: dict, http_client: object = None) -> object:
    """One answer in the shape of `schema`, or None when what came back could not be read. `http_client` is for tests."""
    answer = _send(request(system, messages, schema), http_client)
    if answer.stop_reason == "refusal":
        raise NoAnswer("The AI declined to write this.")
    if answer.stop_reason != "end_turn":
        return None  # cut short, or it never matched the schema
    try:
        return json.loads(next(b.text for b in reversed(answer.content) if b.type == "text"))
    except (StopIteration, ValueError):
        return None


def _send(whole: dict, http_client: object) -> object:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key.isascii() or any(c.isspace() for c in key):
        raise NotSent(f"The API key has a space, a line break or an odd character in it. {SET_UP}")
    try:
        import anthropic  # here, so the app starts quickly and runs without it
    except ImportError as missing:
        raise NotSent("The anthropic package is not installed. Run: uv sync") from missing
    try:
        client = anthropic.Anthropic(api_key=key or None, timeout=SECONDS, max_retries=0, http_client=http_client)
        if not ((client.api_key or "").strip() or client.auth_token or client.credentials):  # it also reads the key itself, blank or not
            raise NotSent(f"The AI is not set up on this computer. {SET_UP}")
        return client.messages.create(**whole)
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
    except anthropic.AnthropicError as error:
        raise NoAnswer("The AI's answer could not be read, or its sign-in has a problem.") from error
