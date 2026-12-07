"""A deterministic stand-in for the language-model provider. No network, no key."""

from dataclasses import dataclass, field

from apps.ia.providers import ProviderMessage, ProviderResult

FACTORY_PATH = "apps.ia.tests.fakes.active_fake"

DEFAULT_ANSWER = (
    "La Maestría en Inteligencia Artificial se dicta en la Unidad de Posgrado de la FISI. "
    "Si deseas orientación para tu caso, deja tus datos en el formulario Quiero información."
)


@dataclass
class FakeProvider:
    """Returns `answer`, or raises `error`. Records every call for assertions."""

    answer: str = DEFAULT_ANSWER
    error: Exception | None = None
    input_tokens: int | None = 900
    output_tokens: int | None = 120
    name: str = "gemini"
    model: str = "fake-model"
    calls: list[dict] = field(default_factory=list)

    def generate(self, *, system: str, messages: list[ProviderMessage]) -> ProviderResult:
        self.calls.append({"system": system, "messages": list(messages)})
        if self.error is not None:
            raise self.error
        return ProviderResult(self.answer, self.input_tokens, self.output_tokens)


# Set by the `fake_provider` fixture; `active_fake` is what `ASSISTANT_PROVIDER` points to.
ACTIVE: FakeProvider | None = None


def active_fake() -> FakeProvider | None:
    return ACTIVE
