"""Common types for model providers."""
from __future__ import annotations

from dataclasses import dataclass, field


class ProviderError(RuntimeError):
    """Raised when a provider is unreachable or returns an error."""


@dataclass
class ModelResponse:
    text: str
    provider: str
    model: str
    meta: dict = field(default_factory=dict)


ChatMessages = list[dict[str, str]]
