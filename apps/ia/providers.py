"""The narrow language-model adapter (ADR-0012).

Services depend only on `AnswerProvider`. The real Gemini adapter (T024) is reachable only when
`gemini_allowed()` is true: a key is configured AND both `ASSISTANT_GEMINI_ENABLED` and
`ASSISTANT_GEMINI_APPROVED` (the paid-project and privacy gate) are set. Tests swap the factory
through `ASSISTANT_PROVIDER` and never reach the network.
"""

import json
import socket
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class ProviderMessage:
    role: str  # "user" or "assistant", in conversation order
    content: str


@dataclass(frozen=True)
class ProviderResult:
    text: str
    # None when the provider did not report usage; the budget then keeps the full reservation.
    input_tokens: int | None = None
    output_tokens: int | None = None


class ProviderError(Exception):
    """Any provider failure. Its message is never shown to visitors or logged with content."""


class ProviderTimeout(ProviderError):
    """The provider did not answer within the configured deadline."""


class AnswerProvider(Protocol):
    name: str
    model: str

    def generate(self, *, system: str, messages: Sequence[ProviderMessage]) -> ProviderResult: ...


def gemini_allowed() -> bool:
    """True only when every gate for real Gemini calls is satisfied."""
    return bool(
        settings.GEMINI_API_KEY
        and settings.ASSISTANT_GEMINI_ENABLED
        and settings.ASSISTANT_GEMINI_APPROVED
    )


ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
ROLES = {"user": "user", "assistant": "model"}

Transport = Callable[[str, bytes, dict, float], dict]


def urllib_transport(url: str, body: bytes, headers: dict, timeout: float) -> dict:
    """POST JSON with the standard library. The key travels in a header, never in the URL."""
    request = Request(url, data=body, headers=headers, method="POST")
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed HTTPS endpoint
        return json.load(response)


class GeminiProvider:
    """Gemini Developer API `generateContent`: one bounded text candidate, no tools or search.

    Neither the payload nor the answer is ever logged.
    """

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: float = 8.0,
        max_output_tokens: int = 400,
        transport: Transport | None = None,
    ):
        self._api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self._transport = transport or urllib_transport

    def generate(self, *, system: str, messages: Sequence[ProviderMessage]) -> ProviderResult:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": ROLES[m.role], "parts": [{"text": m.content}]} for m in messages],
            "generationConfig": {
                "candidateCount": 1,
                "maxOutputTokens": self.max_output_tokens,
                "temperature": 0.2,
            },
        }
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._api_key}
        try:
            data = self._transport(
                ENDPOINT.format(model=self.model),
                json.dumps(body).encode(),
                headers,
                self.timeout,
            )
        except TimeoutError as exc:
            raise ProviderTimeout("timeout") from exc
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError | socket.timeout):
                raise ProviderTimeout("timeout") from exc
            status = exc.code if isinstance(exc, HTTPError) else "network"
            raise ProviderError(f"provider error {status}") from exc
        except (ValueError, OSError) as exc:
            raise ProviderError("provider error") from exc
        return _parse(data)


def _parse(data) -> ProviderResult:
    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts).strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ProviderError("unusable reply") from exc
    if not text:
        raise ProviderError("empty reply")
    usage = data.get("usageMetadata") or {}
    return ProviderResult(
        text,
        usage.get("promptTokenCount"),
        usage.get("candidatesTokenCount"),
    )


def default_provider() -> AnswerProvider | None:
    """Gemini when every gate is open; otherwise None and the FAQ answers."""
    if not gemini_allowed():
        return None
    return GeminiProvider(
        api_key=settings.GEMINI_API_KEY,
        model=settings.ASSISTANT_GEMINI_MODEL,
        timeout=settings.ASSISTANT_GEMINI_TIMEOUT_SECONDS,
        max_output_tokens=settings.ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS,
    )


def get_provider() -> AnswerProvider | None:
    return import_string(settings.ASSISTANT_PROVIDER)()
