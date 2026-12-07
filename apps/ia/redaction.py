"""Replaces emails, Peruvian phone numbers and DNI-like numbers before any provider call (FR-009).

Neither the original nor the redacted text is ever logged.
"""

import re
from dataclasses import replace

from apps.ia.providers import ProviderMessage

EMAIL = "[correo]"
PHONE = "[teléfono]"
DNI = "[DNI]"

_SEP = r"[\s.-]?"
PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.UNICODE), EMAIL),
    # Mobile: 9 digits starting with 9, optional +51/51 country code, spaces or dashes.
    (re.compile(rf"(?<!\d)(?:\+?51{_SEP})?9\d{{2}}{_SEP}\d{{3}}{_SEP}\d{{3}}(?!\d)"), PHONE),
    # Landline: (01) 456-7890, 01 4567890, 044 123456 and similar.
    (re.compile(rf"(?<!\d)\(?0\d{{1,2}}\)?{_SEP}\d{{3}}{_SEP}\d{{3,4}}(?!\d)"), PHONE),
    # DNI: exactly 8 digits.
    (re.compile(r"(?<!\d)\d{8}(?!\d)"), DNI),
]


def redact(text: str) -> str:
    for pattern, placeholder in PATTERNS:
        text = pattern.sub(placeholder, text)
    return text


def redact_messages(messages: list[ProviderMessage]) -> list[ProviderMessage]:
    """The whole conversation, visitor and assistant turns alike, in order."""
    return [replace(message, content=redact(message.content)) for message in messages]
