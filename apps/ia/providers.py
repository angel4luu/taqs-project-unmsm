"""The narrow language-model adapter (ADR-0012).

Services depend only on `AnswerProvider`. The real Gemini adapter (T024) is reachable only when
`gemini_allowed()` is true: a key is configured AND both `ASSISTANT_GEMINI_ENABLED` and
`ASSISTANT_GEMINI_APPROVED` (the paid-project and privacy gate) are set. Tests swap the factory
through `ASSISTANT_PROVIDER` and never reach the network.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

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


def default_provider() -> AnswerProvider | None:
    """The configured provider, or None to answer from the FAQ."""
    if not gemini_allowed():
        return None
    # The Gemini adapter is added in T024; until then the FAQ always answers.
    return None


def get_provider() -> AnswerProvider | None:
    return import_string(settings.ASSISTANT_PROVIDER)()
