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

## Desk pages (eCommerce Agent, 2026-12-06)
Run on `erpdev.reckon.tech` in the dark and the light theme, at desktop, 768 and 375 pixels wide.
1. **Home, Dashboard, Integrations, Subscription and team** open from the sidebar and look like the rest of the desk; the old modules (Tenancy, Channels, Agents, Commerce, Billing) are absent from the Modules menu and present under Advanced.
2. **Inbox, Products, Settings** (embedded app) follow the theme and the Aura fonts; switching the theme changes them without a reload.
3. **Dashboard** periods (7, 30, 90 days) change the numbers; a quiet shop shows zeros, not blanks.
4. **Integrations**: each tile opens its panel; "Copy a message for your IT person" copies text; Shopify, WooCommerce, BigCommerce and Courier say "Coming later".
5. **Connect (needs the vendor's Meta app and a test phone or Page):** as shop A admin press Connect WhatsApp; the tile turns Connected and the connection appears under Advanced, Channel connections. As shop B admin try the same number: refused. As shop A staff: no Connect button. Disconnect removes the token. Connect a test Facebook Page: Messenger and Instagram tiles show it ("replies coming later").
6. **Subscription and team**: shows plan, status, price and paid-until; both links open the platform's pages (Team only for company admins).
7. **Company picker** (vendor user only): choosing another shop changes every page; a shop user never sees it.

### Orders screen (desk page `commerce-ai-orders`)
1. With a store connected and synced: Orders lists the shop's orders; search by number, customer name and tracking number; the status filter narrows the list; the pager moves 20 at a time.
2. Open a row: items, masked phone (`***123`, never the full number), parcels with the courier's own status text, last check time.
3. As a shop admin: **Refresh now** on a parcel updates it or shows the courier's plain error; as staff the button is absent.
4. Parcels tab lists followed parcels, with the order number when linked.
5. With no store: the empty state links to Integrations.
6. A second shop's orders never appear (switch company as a vendor user and compare).
7. Check at 375 px and 768 px width, light and dark theme.
