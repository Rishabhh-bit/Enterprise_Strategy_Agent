from __future__ import annotations

# (input_usd_per_1m_tokens, output_usd_per_1m_tokens)
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    # OpenAI
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "o3-mini": (1.10, 4.40),
    # Anthropic
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    # Local / Open-source / Free-tier models (zero API cost)
    "qwen2.5:7b": (0.0, 0.0),
    "qwen2.5:14b": (0.0, 0.0),
    "llama3.1:8b": (0.0, 0.0),
    "llama-3.1-8b-instant": (0.0, 0.0),
    "llama-3.3-70b-versatile": (0.0, 0.0),
}

DEFAULT_PRICING_USD_PER_1M: tuple[float, float] = (1.00, 4.00)


def compute_cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    """Compute USD cost for a single LLM call from token counts and price table."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(model, DEFAULT_PRICING_USD_PER_1M)
    return round((tokens_in * in_rate + tokens_out * out_rate) / 1_000_000.0, 6)
