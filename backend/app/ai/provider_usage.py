"""Usage observed at the provider boundary, including unfinished calls."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.core.config import Settings


def estimate_gemini_cost(settings: Settings, input_tokens: int, output_tokens: int) -> Decimal:
    cost = (
        input_tokens * settings.gemini_input_usd_per_million
        + output_tokens * settings.gemini_output_usd_per_million
    ) / 1_000_000
    return cost.quantize(Decimal("0.000001"))


@dataclass
class ProviderCall:
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    thought_tokens: int = 0
    finished: bool = False

    def observe(self, metadata: object) -> None:
        if not isinstance(metadata, dict):
            return
        fields = (
            {
                "promptTokenCount": "input_tokens",
                "candidatesTokenCount": "output_tokens",
                "thoughtsTokenCount": "thought_tokens",
            }
            if self.provider == "gemini"
            else {"prompt_tokens": "input_tokens", "completion_tokens": "output_tokens"}
        )
        for key, attribute in fields.items():
            value = metadata.get(key)
            # Leave room for thought tokens and multiple calls in the ledger's SQL integers.
            if type(value) is int and 0 <= value <= 100_000_000:
                setattr(self, attribute, value)

    def counts(self) -> tuple[int, int]:
        return self.input_tokens or 0, (self.output_tokens or 0) + self.thought_tokens

    def estimated_cost(self, settings: Settings) -> Decimal:
        if self.provider == "gemini":
            return estimate_gemini_cost(settings, *self.counts())
        # Preserve the existing estimate for a completed OpenAI-compatible request.
        return Decimal("0.000500") if self.finished else Decimal(0)
