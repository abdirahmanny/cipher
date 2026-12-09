from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMGenerationResult:
    parsed: BaseModel
    raw_text: str
    provider: str
    model: str
    latency_ms: float
    token_usage: dict[str, Any] = field(default_factory=dict)


class LLMProvider(ABC):
    """Standardized provider interface for structured evidence-grounded generation."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        *,
        system_prompt: str,
        response_schema: type[T],
    ) -> LLMGenerationResult:
        """Generate and validate a Pydantic-structured response from the model."""
