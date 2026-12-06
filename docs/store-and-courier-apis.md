# Store and courier APIs (Phase A research, read-only scope)

Status: **for owner approval. No adapter code is written.** Read from official pages on 2026-12-06 by research helpers (the pages are listed per section). Tags: **V** = quoted from the page, **S** = summary (a model-made summary of a long page; re-check before relying on it), **NOT FOUND** = the pages read do not say. Nothing here comes from memory. We only read data (rule 12): no order, parcel, booking or payment is created or changed.

Short result:
- **Shopify, WooCommerce, BigCommerce:** documented well enough to build read-only product, stock and order pulls. Open questions below (Shopify key creation changed; WooCommerce tracking; BigCommerce webhook signature).
- **Steadfast, Pathao, RedX: no public documentation could be read.** Their pages are either login-only or render no text. **I will not build these three adapters** until you send each courier's API document (or merchant sandbox access).
- Model test button: uses our existing provider adapters (`docs/providers.md`); no new provider facts needed.

## 1. Shopify (shopify.dev)

Pages: `/docs/api/admin-graphql`, `/docs/api/admin-rest`, `/docs/api/usage/versioning`, `.../access-scopes`, `.../pagination-graphql`, `/docs/apps/build/apis/graphql-admin/rate-limits`, `/docs/api/admin-rest/usage/rate-limits`, `/docs/api/admin-rest/usage/pagination`, `/docs/apps/build/webhooks/verify-deliveries`, `/docs/api/webhooks`, objects `Order`, `FulfillmentTrackingInfo`, `InventoryLevel`, query `products`, `/docs/apps/build/authentication-authorization/legacy/admin-custom-apps`.

| Item | Fact |
|------|------|
| API to use | V: "The REST Admin API is a legacy API as of October 1, 2024. Starting April 1, 2025, all new public apps must be built exclusively with the GraphQL Admin API." **We build on GraphQL.** |
| Versions | V: "Shopify releases a new API version every three months at 5pm UTC on the first day of the quarter." Latest stable on the page: `2026-10`; each stable version is supported "for a minimum of 12 months". The version is a setting we keep in config, not hardcoded. |
| Endpoint | V: `https://{store_name}.myshopify.com/admin/api/2026-10/graphql.json` |
| Auth header | V: "Every GraphQL Admin API request carries an access token in the X-Shopify-Access-Token header." |
| Read scopes | `read_products` (Product, ProductVariant), `read_inventory` (InventoryItem, InventoryLevel), `read_locations`, `read_orders` (Order, Fulfillment). V: orders cover "created within the last 60 days"; older orders need `read_all_orders`. |
| Products | V: query `products` returns products "with their prices and inventory"; SKU filter on the variant `sku`. Variant sub-fields (price, sku) **not read**: NOT FOUND here, to read before coding. |
| Inventory | V: InventoryLevel is "The quantities of an inventory item at a specific location." (needs `read_inventory`). |
| Orders | V fields: `lineItems`, `fulfillments` ("A list of shipments for the order."), `displayFinancialStatus`, `displayFulfillmentStatus` (descriptions NOT FOUND), `phone` (S). V: tracking is `Fulfillment.trackingInfo` with `company`, `number`, `url`. |
| Pagination | V: cursor based (`first`/`after`, `pageInfo`); "up to a maximum of 250 resources"; arrays limited to 25,000 objects. |
| Rate limit | GraphQL leaky bucket by query cost; response `extensions.cost.throttleStatus` (`maximumAvailable`, `currentlyAvailable`, `restoreRate`). V: "A single query may not exceed a cost of 1,000 points". |
| Errors | `{"errors":[{message, extensions:{code}}]}`; many errors arrive as HTTP 200. Codes `THROTTLED`, `ACCESS_DENIED`, `MAX_COST_EXCEEDED`, `SHOP_INACTIVE`. |
| Webhooks | V: header `X-Shopify-Hmac-Sha256`; "base64-encoded HMAC signature ... generated using your app's client secret and the raw request body." Retries 8 times over 4 hours; 5 s timeout. Topics: `orders/create` V; `orders/updated`, `fulfillments/*` **NOT confirmed** (read the topics page first). |

**Open question (important):** V: "You can no longer create new admin-created custom apps." The current route is the Dev Dashboard or Shopify CLI. The page I read does **not** say how a small shop owner gets a read-only token for our app (client credentials? app install flow?). Paste-a-key may not be possible for new Shopify shops; an app install (OAuth) may be needed. Needs the owner's decision and more reading.

## 2. WooCommerce (developer.woocommerce.com)

Pages: `/docs/apis/rest-api/`, `.../authentication/`, `.../v3/`, `.../v3/orders/`, `.../v3/products/`, `.../v3/product-variations/`, `.../v3/webhooks/`, `.../v3/order-fulfillments/`.

| Item | Fact |
|------|------|
| Version and base | V: "Use `/wp-json/wc/v3/` endpoints for all new integrations." Base `https://<store>/wp-json/wc/v3/<resource>`. V: pretty permalinks required ("default permalinks will not work"). |
| Keys | V: created in WooCommerce > Settings > Advanced > REST API keys; access level "Read access, Write access or Read/Write access". V: "Copy the consumer secret before leaving the page; it will be hidden afterward." **Paste-a-key works here.** |
| Auth | V: HTTP Basic with consumer key as username and secret as password over HTTPS. Query-string keys are accepted as a fallback but "not recommended because URLs end up in logs". We use Basic only. |
| Products | V fields: `id`, `sku`, `name`, `price` (read-only), `regular_price`, `manage_stock`, `stock_quantity`, `stock_status` (`instock`, `outofstock`, `onbackorder`), `variations` (ids). Variations: `GET /products/<product_id>/variations`. Filter `modified_after` (S). |
| Orders | `GET /orders`; V statuses: `pending`, `processing`, `on-hold`, `completed`, `cancelled`, `refunded`, `failed`, `trash`. V fields: `id`, `number`, `status`, `total`, `currency`, `date_modified`; billing `phone` and `line_items` are S only. `modified_after` is S. |
| Tracking | V: tracking lives in fulfillment `meta_data` keys `_tracking_number`, `_shipment_provider`, `_tracking_url` via `GET /orders/<id>/fulfillments`, **only when the Order Fulfillments feature is enabled**. Whether a plugin (Shipment Tracking) is the usual source: NOT FOUND. |
| Pagination | V: 10 per page by default; `per_page`, `page`; headers `X-WP-Total`, `X-WP-TotalPages`. Maximum `per_page`: **NOT FOUND**. |
| Errors | V: body has `code`, `message`, `data`; 400, 401, 404, 500 listed; 403 NOT in the table. |
| Rate limit | NOT FOUND. |
| Webhooks | V: topics `order.created`, `order.updated`; header `X-WC-Webhook-Signature`, "a base64 encoded HMAC-SHA256 hash of the payload". The secret's default is described inconsistently (NOT clear); a shop must set one. |

## 3. BigCommerce (docs.bigcommerce.com)

Pages: api-accounts, rate-limits, REST overview, webhooks overview and https, get-products, get-product-variants, inventory location items, get-orders, order statuses, order shipments (all under `docs.bigcommerce.com/developer/...`).

| Item | Fact |
|------|------|
| Base and auth | V: `https://api.bigcommerce.com/stores/{store_hash}/v3/...` and `/v2/...`; header `X-Auth-Token` (V: `X-Auth-Client` "No longer required"). V: store owners create credentials in "Settings > Store-level API accounts"; tokens "do not expire based on time". **Paste-a-key works here.** |
| Read scopes | V: `store_v2_products_read_only`, `store_inventory_read_only`, `store_v2_orders_read_only` (orders, statuses and shipments). |
| Products | V: `GET /v3/catalog/products` (`include=variants`, fields `sku`, `price`, `inventory_level` for the default location only); variants `GET /v3/catalog/products/{id}/variants`. |
| Inventory | V: `GET /v3/inventory/locations/{location_id}/items` (`available_to_sell`, `total_inventory_onhand`, `identity.sku`); payload limit 1000 items. |
| Orders | V: `GET /v2/orders` with `min_date_modified`, `status_id`, `page`, `limit` (default 50; no max stated); status table 0 Incomplete ... 14 Partially Refunded (V list); billing `phone`. Order products: `/orders/{id}/products` (endpoint page not read). |
| Shipments | V: `GET /v2/orders/{id}/shipments`: `tracking_number`, `shipping_provider`, `tracking_carrier`, `generated_tracking_link`. |
| Pagination | v3: `page`, `limit` (max 250 for products), `meta.pagination`. v2 orders: `page`, `limit`; metadata/headers NOT FOUND. |
| Rate limit | V: quota refreshed every 30 seconds; headers `X-Rate-Limit-Requests-Left`, `X-Rate-Limit-Time-Reset-Ms`; 429 when exceeded. |
| Errors | V status meanings for 401, 403, 404, 422, 429; error bodies for 401 and 403 NOT FOUND. |
| Webhooks | V: scopes `store/order/updated`, `store/order/statusUpdated`; payload carries only ids, fetch the order. Signature: Standard Webhooks library (S); **header names NOT FOUND**. Until found, **BigCommerce uses polling only.** |

## 4. Couriers: Steadfast, Pathao, RedX

| Courier | Result |
|---------|--------|
| Steadfast | NOT FOUND. Public pages only say an API exists ("push orders ... and read the status back", S). `portal.packzy.com` shows a placeholder; `portal.steadfast.com.bd` does not resolve. The public tracker takes a tracking link or code from the SMS. No base URL, auth, tracking endpoint, statuses, webhook or error format. |
| Pathao | NOT FOUND. `merchant.pathao.com/courier/developer-api` returned only a title (the page renders in the browser). No base URL, auth flow, statuses or webhook facts. |
| RedX | NOT FOUND. `redx.com.bd` pages returned no text; `openapi.redx.com.bd` returned 404. |

**What I need from you for each courier you want built:** the official API document (PDF or link you can open), the base URLs (sandbox and production), how a read-only credential is made, the tracking/status call with an example, the full status list, and the webhook signature rule. Until then no courier adapter and no `RAI Parcel` updates from couriers are built; the parcel status table design (fixed statuses from rule 9) can be built and tested with fixtures.

## 5. Parcel status vocabulary (rule 9, fixed)
booked, picked_up, in_transit, out_for_delivery, delivered, failed_attempt, returned, cancelled. Mapping each courier's own words to these needs that courier's status list (section 4).
