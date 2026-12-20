from abc import ABC, abstractmethod
from decimal import Decimal

from pydantic import BaseModel


class AIExtractionResponse[TModel: BaseModel](BaseModel):
    """Typed wrapper holding parsed Pydantic output and usage metrics."""

    parsed: TModel
    provider_name: str
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: Decimal = Decimal("0.0000")


class BaseAIProvider(ABC):
    """Provider-independent interface for structured LLM extraction."""

    provider_code: str

    @abstractmethod
    def extract_structured[TModel: BaseModel](
        self,
        *,
        system_prompt: str,
        user_content: str,
        response_schema: type[TModel],
        model: str | None = None,
    ) -> AIExtractionResponse[TModel]:
        """Parse untrusted advertisement content into a validated Pydantic schema."""
