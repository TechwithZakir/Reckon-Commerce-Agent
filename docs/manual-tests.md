# Manual tests: owner screen (`/ai`)

Run these on the test site after every UI change. Use two browsers (or one normal and one private window) with two users from two different companies. Check each step on a desktop width and on a phone width (about 390 px).

Build first (Node 20.19 or newer, on a developer machine, not the server):

```powershell
cd frontend; npm install; npm test; npm run build
```

The build writes `rai_commerce_agent/public/frontend/` and `rai_commerce_agent/www/ai.html`. Both are git-ignored in feature branches; the release job commits them.

| # | Steps | Expected |
|---|-------|----------|
| 1 | Open `/ai` signed out | Goes to the login page, and after login comes back to `/ai` |
| 2 | Sign in as a user with no Commerce Agent role, open `/ai` | A permission error, no data |
| 3 | Sign in as shop A admin, open `/ai` | Command Center with six tiles, shop A's name in the sidebar |
| 4 | Send a customer message to shop A (or create one in the test data) | The conversation appears in the Inbox without a refresh |
| 5 | Wait for the draft (or insert one) | "Draft waiting" badge in the list, a number on the Inbox menu, and a "Suggested reply" card in the thread, without refresh |
| 6 | Approve the draft | The card disappears, the sent message shows. With no Graph version set or the kill switch on, a red line explains why it was not sent, and the draft is still marked approved |
| 7 | Edit the draft, then send it | The edited text is sent; the draft is kept as reviewed with the original text |
| 8 | Reject a draft | The card disappears and nothing is sent |
| 9 | Take over a conversation, type a reply, send | Reply box shows only while "With staff"; the message goes out |
| 10 | As an admin, "Hand back to AI" | The reply box disappears |
| 11 | Sign in as a staff user (User role only) | No Approve, Reject, Hand back buttons; the text says an admin has to decide |
| 12 | Open a pending approval older than its expiry | Shows "Expired", no buttons; Approve is refused by the server if forced |
| 13 | Click "Approve all low-risk" | Only low-risk cards are approved; the count updates |
| 14 | Sign in as shop B in the other window | None of shop A's conversations, drafts or approvals appear, and no live event from shop A reaches shop B |
| 15 | Switch the user's language to Bangla and reload | Menu, buttons and messages are in Bangla (needs native review) |
| 16 | Phone width | One pane at a time: list, then thread with "Back to inbox"; nothing overflows sideways |

## Desk pages (Commerce Agent group in the Sales Agent menu, 2026-12-14)
Run on `erpdev.reckon.tech` in the dark and the light theme, at desktop, 768 and 375 pixels wide. Needs `reckon_sales_agent` installed and its `sales_agent_sidebar_sections` hook reading `rai_commerce_agent.sidebar.sales_agent_section`.
1. The Sales Agent side menu shows a **Commerce Agent** group with Orders and parcels, Products and stock and Commerce settings. Commerce settings opens only for the platform team. Each link opens its page (`commerce-orders`, `commerce-products`). The old `commerce-ai-*` routes no longer exist.
2. No company dropdown anywhere; the pages follow the theme and Aura variables without a reload.

### Stores and couriers (Sales Agent Integrations page, `/desk/sales-agent/sales-channels`, category "Online shop")
1. Next to the Sales Agent's own tiles, only WooCommerce, BigCommerce, Shopify, Your products, RedX, Steadfast and Pathao tiles appear. No WhatsApp, Messenger, Instagram or AI model tile, and no model box for the vendor.
2. Each tile opens its panel; "Copy a message for your IT person" copies text. As staff (not admin) there is no key form.
3. As admin: connect a store with read-only keys (test and save), Test connection, Sync now, Disconnect. Keys are never shown again.
4. RedX: "Make callback address" shows the address once and has a Copy button.
5. Another shop's connections never show.

### Products and stock (`commerce-products`)
1. Lists the shop's sellable products with price and In stock / Out of stock; search by name or code; the pager moves 20 at a time; last sync time shows under the title.
2. As admin: Import CSV with a sample file shows a dry-run summary (to create, to update, rejected and the first problems); confirming imports and refreshes the list. As staff the button is absent.
3. A second shop's products never appear.

### Orders and parcels (`commerce-orders`)
1. With a store connected and synced: Orders lists the shop's orders; search by number, customer name and tracking number; the status filter narrows the list; the pager moves 20 at a time.
2. Open a row: items, masked phone (`***123`, never the full number), parcels with the courier's own status text, last check time.
3. As a shop admin: **Refresh now** on a parcel updates it or shows the courier's plain error; as staff the button is absent.
4. Parcels tab lists followed parcels, with the order number when linked.
5. With no store: the empty state links to Stores and couriers.
6. A second shop's orders never appear.
7. Check at 375 px and 768 px width, light and dark theme.
