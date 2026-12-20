from decimal import Decimal

import openai
from pydantic import BaseModel

from integrations.base import PermanentProviderError, TransientProviderError

from .base import AIExtractionResponse, BaseAIProvider

# Approximate USD rates per 1M tokens for observability tracking
MODEL_PRICING_PER_1M: dict[str, tuple[Decimal, Decimal]] = {
    "gpt-4o-mini": (Decimal("0.15"), Decimal("0.60")),
    "gpt-4o": (Decimal("2.50"), Decimal("10.00")),
}


class OpenAIProvider(BaseAIProvider):
    """OpenAI Structured Outputs provider using Pydantic response schemas."""

    provider_code = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        default_model: str = "gpt-4o-mini",
        timeout: float = 30.0,
    ) -> None:
        if not api_key:
            raise PermanentProviderError("OPENAI_API_KEY is required for OpenAIProvider.")
        self.default_model = default_model
        self.client = openai.OpenAI(api_key=api_key, timeout=timeout)

    def _estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (Decimal("0.50"), Decimal("1.50")))
        in_cost = (Decimal(input_tokens) / Decimal(1_000_000)) * in_rate
        out_cost = (Decimal(output_tokens) / Decimal(1_000_000)) * out_rate
        return (in_cost + out_cost).quantize(Decimal("0.000001"))

    def extract_structured[TModel: BaseModel](
        self,
        *,
        system_prompt: str,
        user_content: str,
        response_schema: type[TModel],
        model: str | None = None,
    ) -> AIExtractionResponse[TModel]:
        resolved_model = model or self.default_model
        try:
            completion = self.client.beta.chat.completions.parse(
                model=resolved_model,
                temperature=0.0,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                response_format=response_schema,
            )
        except (
            openai.RateLimitError,
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
        ) as exc:
            raise TransientProviderError(f"OpenAI transient error: {exc}") from exc
        except openai.APIError as exc:
            raise PermanentProviderError(f"OpenAI rejected request: {exc}") from exc

        message = completion.choices[0].message
        parsed = message.parsed
        if parsed is None:
            raise PermanentProviderError(
                f"OpenAI failed to produce structured output (refusal={message.refusal})."
            )

        usage = completion.usage
        in_tok = int(usage.prompt_tokens) if usage else 0
        out_tok = int(usage.completion_tokens) if usage else 0

        return AIExtractionResponse[TModel](
            parsed=parsed,
            provider_name=self.provider_code,
            model_name=resolved_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=self._estimate_cost(resolved_model, in_tok, out_tok),
        )
