"""Reads the vendor's provider choice from RAI Platform Settings and builds the adapter.

Provider, keys, model names and prices are vendor-only settings: a tenant cannot see or change them.
Prices are entered by the owner from the provider's price page; none is hardcoded here.
"""

from __future__ import annotations

from dataclasses import dataclass

from rai_commerce_agent.agents.llm_gateway import ProviderNotConfigured
from rai_commerce_agent.constants import PLATFORM_SETTINGS

PROVIDERS = ("anthropic", "openai", "openai_compatible")
TIERS = ("small", "large")


@dataclass(frozen=True)
class Settings:
    provider: str
    api_key: str
    base_url: str
    models: dict  # tier -> model name
    prices: dict  # model name -> (input, output) per million tokens


def load() -> Settings:
    import frappe

    doc = frappe.get_single(PLATFORM_SETTINGS)
    provider = doc.llm_provider
    if provider not in PROVIDERS:
        raise ProviderNotConfigured("No model provider is chosen in RAI Platform Settings.")
    key = doc.get_password(f"{provider}_api_key", raise_exception=False)
    if not key:
        raise ProviderNotConfigured(f"No API key is set for {provider}.")
    base_url = (doc.openai_compatible_base_url or "").strip()
    if provider == "openai_compatible" and not base_url:
        raise ProviderNotConfigured("No base URL is set for the OpenAI-compatible provider.")
    models, prices = {}, {}
    for tier in TIERS:
        name = (doc.get(f"{tier}_model") or "").strip()
        if not name:
            continue
        pin, pout = doc.get(f"{tier}_input_price"), doc.get(f"{tier}_output_price")
        if not pin or not pout:
            raise ProviderNotConfigured(f"Prices for the {tier} model are not set; the budget needs them.")
        models[tier], prices[name] = name, (float(pin), float(pout))
    return Settings(provider, key, base_url, models, prices)


def model_name(tier: str) -> str:
    models = load().models
    if tier not in models:
        raise ProviderNotConfigured(f"No model is configured for tier '{tier}'.")
    return models[tier]


def build_provider(settings: Settings | None = None):
    s = settings or load()
    if s.provider == "anthropic":
        from rai_commerce_agent.agents.providers.anthropic import AnthropicProvider

        return AnthropicProvider(s.api_key, s.prices)
    from rai_commerce_agent.agents.providers.openai import OPENAI_BASE, OpenAIProvider

    if s.provider == "openai":
        return OpenAIProvider(s.api_key, s.prices, OPENAI_BASE)
    return OpenAIProvider(s.api_key, s.prices, s.base_url, compatible=True)
