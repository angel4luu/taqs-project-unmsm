"""The Gemini adapter (T018), exercised with a fake HTTP transport. No network."""

import json
from urllib.error import HTTPError, URLError

import pytest

from apps.ia import providers
from apps.ia.providers import (
    GeminiProvider,
    ProviderError,
    ProviderMessage,
    ProviderTimeout,
)

KEY = "test-key-not-real"


class Transport:
    def __init__(self, reply=None, error=None):
        self.reply = reply if reply is not None else ok_reply("Respuesta de prueba.")
        self.error = error
        self.calls = []

    def __call__(self, url, body, headers, timeout):
        self.calls.append(
            {"url": url, "body": json.loads(body), "headers": headers, "timeout": timeout}
        )
        if self.error is not None:
            raise self.error
        return self.reply


def ok_reply(text, prompt=812, output=95):
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}],
        "usageMetadata": {"promptTokenCount": prompt, "candidatesTokenCount": output},
    }


def provider(transport, **kwargs):
    values = {"api_key": KEY, "model": "gemini-3.5-flash-lite", "transport": transport}
    values.update(kwargs)
    return GeminiProvider(**values)


CONVERSATION = [
    ProviderMessage("user", "¿Qué maestrías ofrecen?"),
    ProviderMessage("assistant", "Ofrecemos cinco maestrías."),
    ProviderMessage("user", "¿y para el doctorado?"),
]


def test_request_uses_generate_content_and_the_key_header():
    transport = Transport()

    provider(transport).generate(system="Reglas", messages=CONVERSATION)

    [call] = transport.calls
    assert call["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent"
    )
    assert KEY not in call["url"]
    assert call["headers"]["x-goog-api-key"] == KEY
    assert call["headers"]["Content-Type"] == "application/json"


def test_roles_are_mapped_in_order_and_the_system_instruction_is_separate():
    transport = Transport()

    provider(transport).generate(system="Reglas", messages=CONVERSATION)

    body = transport.calls[0]["body"]
    assert body["systemInstruction"] == {"parts": [{"text": "Reglas"}]}
    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "¿Qué maestrías ofrecen?"}]},
        {"role": "model", "parts": [{"text": "Ofrecemos cinco maestrías."}]},
        {"role": "user", "parts": [{"text": "¿y para el doctorado?"}]},
    ]


def test_output_is_bounded_and_no_tools_are_offered(settings):
    settings.ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS = 333
    transport = Transport()

    provider(transport, max_output_tokens=333).generate(system="Reglas", messages=CONVERSATION)

    body = transport.calls[0]["body"]
    assert body["generationConfig"]["maxOutputTokens"] == 333
    assert body["generationConfig"]["candidateCount"] == 1
    assert "tools" not in body and "toolConfig" not in body


def test_deadline_is_passed_to_the_transport():
    transport = Transport()

    provider(transport, timeout=8.0).generate(system="Reglas", messages=CONVERSATION)

    assert transport.calls[0]["timeout"] == 8.0


def test_text_and_usage_are_extracted():
    result = provider(Transport(ok_reply("Hola", 900, 120))).generate(
        system="Reglas", messages=CONVERSATION
    )

    assert (result.text, result.input_tokens, result.output_tokens) == ("Hola", 900, 120)


def test_missing_usage_is_reported_as_unknown():
    reply = ok_reply("Hola")
    del reply["usageMetadata"]

    result = provider(Transport(reply)).generate(system="Reglas", messages=CONVERSATION)

    assert result.input_tokens is None and result.output_tokens is None


@pytest.mark.parametrize(
    "error", [TimeoutError(), TimeoutError(), URLError(TimeoutError("timed out"))]
)
def test_timeouts_raise_provider_timeout(error):
    with pytest.raises(ProviderTimeout):
        provider(Transport(error=error)).generate(system="Reglas", messages=CONVERSATION)


@pytest.mark.parametrize(
    "error",
    [
        HTTPError("u", 429, "Too Many Requests", {}, None),
        HTTPError("u", 500, "Server Error", {}, None),
        URLError("connection refused"),
        ValueError("bad json"),
    ],
)
def test_other_failures_raise_provider_error(error):
    with pytest.raises(ProviderError) as caught:
        provider(Transport(error=error)).generate(system="Reglas", messages=CONVERSATION)

    assert not isinstance(caught.value, ProviderTimeout)
    assert KEY not in str(caught.value)


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"candidates": []},
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},
    ],
)
def test_unusable_replies_raise_provider_error(reply):
    with pytest.raises(ProviderError):
        provider(Transport(reply)).generate(system="Reglas", messages=CONVERSATION)


def test_default_provider_is_gemini_only_when_every_gate_is_open(settings):
    settings.GEMINI_API_KEY = KEY
    settings.ASSISTANT_GEMINI_ENABLED = True
    settings.ASSISTANT_GEMINI_APPROVED = True
    settings.ASSISTANT_GEMINI_MODEL = "gemini-3.5-flash-lite"
    settings.ASSISTANT_GEMINI_TIMEOUT_SECONDS = 8.0

    built = providers.default_provider()

    assert isinstance(built, GeminiProvider)
    assert built.model == "gemini-3.5-flash-lite"
    assert built.timeout == 8.0

    settings.ASSISTANT_GEMINI_APPROVED = False
    assert providers.default_provider() is None


def test_payload_is_not_logged(caplog):
    with caplog.at_level("DEBUG"):
        provider(Transport()).generate(system="Reglas secretas", messages=CONVERSATION)

    assert "Reglas secretas" not in caplog.text
    assert "doctorado" not in caplog.text
    assert KEY not in caplog.text
