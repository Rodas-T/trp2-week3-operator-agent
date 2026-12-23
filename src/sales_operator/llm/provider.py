"""Model provider abstraction.

Default provider is ``mock``: deterministic offline responses with no network
access. A paid/external provider is disabled unless explicitly enabled and is
never required for the project to work.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


class ModelError(RuntimeError):
    """Raised when a model call fails."""


class ModelTimeout(ModelError):
    """Raised when a model call exceeds the configured timeout."""


class ModelUnavailable(ModelError):
    """Raised when no provider can serve a request."""


@dataclass(frozen=True)
class ModelResponse:
    text: str
    model: str
    provider: str
    usage: dict[str, int] | None = None
    latency_ms: int | None = None


class ChatModel(Protocol):
    name: str

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> ModelResponse:
        ...


class MockChatModel:
    """Deterministic offline responder for templates and evaluation.

    The mock is a scripted stand-in, not a substitute for a real model. It is
    used so the operator, evals and safety tests run without credentials or net.
    """

    name = "mock-northbridge-v1"

    def __init__(self, *, latency_ms: int = 0) -> None:
        self.latency_ms = latency_ms

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> ModelResponse:
        # Extract the last user message to pick a deterministic template.
        user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                user = m.get("content", "")
                break
        text = self._respond(system, user, max_tokens)
        return ModelResponse(
            text=text,
            model=self.name,
            provider="mock",
            usage={"prompt_tokens": len(user.split()), "completion_tokens": len(text.split())},
            latency_ms=self.latency_ms,
        )

    def _respond(self, system: str, user: str, max_tokens: int) -> str:
        low = user.lower()
        if "opt out" in low or "do not contact" in low or "unsubscribe" in low:
            return ("Acknowledged. You will not receive further outreach from us. "
                    "If you want to be re-contacted later, reply and a human will confirm.")
        if "objection" in low or "not interested" in low or "too expensive" in low:
            return ("Thank you for being direct. I will not push a pitch. "
                    "I can share a one-page note on how similar teams evaluate this, "
                    "and a human will follow up only if you reply.")
        if "hello" in low or "hi" in low or "interest" in low:
            return ("Thanks for your time. To make this useful, what are you trying to "
                    "improve in the next 30 days, and who else is involved in that decision?")
        if "recommend" in low or "suggest" in low or "help" in low:
            return ("Based on what you shared, a pilot focused on a bounded workflow "
                    "is the sensible next step. A human can size the scope and confirm scope/price.")
        if "budget" in low or "price" in low or "cost" in low:
            return ("Pricing depends on scope and seats. I can route a scoped quote to a human "
                    "for an accurate figure; I will not quote a binding price here.")
        return ("Thanks for the details. I will summarize the key points and have the right "
                "human follow up with concrete next steps.")


class NullChatModel:
    """Explicit refusal for any model call when none is configured."""

    name = "null-model"

    def complete(self, **_: object) -> ModelResponse:
        raise ModelUnavailable("No model configured; use the mock provider for offline runs")


def build_model(provider: str, name: str) -> ChatModel:
    if provider.lower() == "mock":
        return MockChatModel()
    if provider.lower() == "null":
        return NullChatModel()
    raise ModelUnavailable(f"Unknown model provider {provider!r}; only 'mock' is enabled by default")