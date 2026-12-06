"""Builds the read-only adapter for one RAI Store Connection."""

from __future__ import annotations

from rai_commerce_agent.commerce.stores.base import StoreAdapter
from rai_commerce_agent.commerce.stores.http import StoreError

LIVE_PLATFORMS = (
    "woo",
    "bigcommerce",
)  # Shopify waits for its key route and variant fields (open question 54)


def build(platform: str, base_url: str, credentials: str, transport=None) -> StoreAdapter:
    if platform == "woo":
        from rai_commerce_agent.commerce.stores.woocommerce import WooCommerceAdapter

        return WooCommerceAdapter(base_url, credentials, transport=transport)
    if platform == "bigcommerce":
        from rai_commerce_agent.commerce.stores.bigcommerce import BigCommerceAdapter

        return BigCommerceAdapter(base_url, credentials, transport=transport)
    raise StoreError("This store type cannot be connected yet.")
