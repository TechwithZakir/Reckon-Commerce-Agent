# Pilot onboarding: connecting one shop (vendor steps)

For the Reckon vendor. Pilot shops are connected **by hand** (no Embedded Signup). Do these on `erpdev.reckon.tech` first with a test shop; use `distribution.reckon.tech` (app.reckon.tech) only for the real release. The owner screen (`/ai`) shows a **Setup checklist** to the shop's admins that turns green as each of steps 3 to 9 is done.

Facts below come from this repo. Where a step depends on the platform or on Meta and has not been run end to end, it says so.

## Before you start
- The app is installed on the site and migrated (`bench --site <site> list-apps` shows `rai_commerce_agent`).
- A queue worker is running: `docs/runbooks/queue-worker.md`. Check: `bench --site <site> execute rai_commerce_agent.tenancy.queue_health.check`.
- **Platform Settings** (Commerce Platform Settings, vendor only) hold: the model provider, its key, model names and prices (`docs/providers.md`), the Meta app secret and verify token, and the default daily AI budget. The Graph API version stays empty until the first real send works (`docs/meta-whatsapp.md`, D9).
- A Meta app, a WhatsApp Business Account and a phone number for the shop, with a system-user token that has `whatsapp_business_messaging` and `whatsapp_business_management`.

## Steps per shop

1. **Company, subscription and tenant**: create the shop through the platform's normal tenant onboarding so it has an ERPNext Company, an active SaaS Subscription and a Complete Tenant Provisioning Job. The app refuses every call otherwise (platform gate). Creating a tenant by hand in the desk is not supported.
2. **Users and roles**: give the owner the `Commerce Agent Admin` role for that company and staff the `Commerce Agent User` role (the per-company variants `Commerce Agent Admin - <Company>` come from provisioning). Admins approve, reject and edit; users can read and take over conversations.
3. **WhatsApp connection** (checklist: "WhatsApp number connected"): **once for the platform**, set the Meta app in Commerce Platform Settings (Meta App ID, App Secret, verify token, Graph API Version, WhatsApp Embedded Signup Configuration ID) and add `https://<site>/api/method/rai_commerce_agent.platform_api.integrations.facebook_callback` to the Meta app's valid redirect URIs. **Then the shop's admin presses Connect** in eCommerce Agent, Integrations, WhatsApp, and picks or creates the number in Meta's window; no token is typed. (Fallback by hand: create one `RAI Channel Connection` with channel `whatsapp`, `external_id` = the phone number id, `waba_id`, token, status `connected`.) A number cannot be connected to two shops. Not yet verified against a live Meta app (open question 53). The shop admin can also connect a Facebook Page (and its Instagram account) the same way; nothing answers those chats yet.
4. **Webhook** (checklist: "Messages from customers reach us"): in the Meta App Dashboard set the callback URL to `https://<site>/api/method/rai_commerce_agent.channels.meta_webhook.receive` and the verify token to the one in Platform Settings, then subscribe the `messages` field of `whatsapp_business_account`. The Connect button also subscribes the shop's account to the app. Not yet verified against a live number.
5. **Products** (checklist: "Products loaded"): the owner sends a CSV. Columns `item_code`, `item_name`, `price` are required; `aliases` (separate with `|` or `;`), `item_group`, `uom`, `description` are optional. A CSV only, no direct Google Sheets sync. Run it as that company's admin through the method `rai_commerce_agent.platform_api.app.import_products_csv` (2 MB limit); it returns a per-row report. Stock is never imported: it is read from ERPNext stock records, so a shop that does not keep stock entries shows no stock.
6. **Selling price list** (checklist): set `selling_price_list` in the shop's `RAI Tenant Settings`. Prices the agent quotes come from this list.
7. **Policies** (checklist): write `return_policy`, `delivery_policy` and `payment_policy` in `RAI Tenant Settings`, in the language the shop uses with customers. The agent answers from these and hands over when they are silent.
8. **Owner phone** (checklist): `owner_phone` in `RAI Tenant Settings`.
9. **Language and persona**: `default_language` (`bn` or `en`) and `persona_name`.
10. **Daily budget** (checklist: "Daily AI budget set"): set `daily_ai_budget_micro` for the shop, or rely on the default in Platform Settings. Start small. Units are the ledger's micro units, so 1,000,000 equals one currency unit. When the day's budget is used up the agent hands over instead of answering. An interim usage ledger needs manual top-ups.
11. **Shadow mode**: leave `autonomy_mode` = `shadow`. In shadow mode the agent only writes drafts; **nothing is sent until an admin approves** each draft in the Inbox. Do not switch a pilot shop to `assisted` or `live`.
12. **Kill switch**: `kill_switch` on `RAI Tenant Settings` stops all AI turns for that shop at once. Tell the owner it exists and who to call.
13. **First test**: send a message from a phone to the shop's number. Within a minute the Inbox shows the conversation and a draft. Approve it and confirm the reply arrives. Then try a customer "stop" (opt-out), a request for a person, and a question about a price. Checks are in `docs/manual-tests.md`.

## Hand over to the owner
- Show the Inbox, the draft approve, edit and reject buttons, and the Command Center.
- Explain that the AI never creates orders, refunds or payments: those become handovers to the owner.
- Agree the review: during the three-day pilot the vendor reads the numbers in the gate report (to be added in step 5 of this plan).

## Limits worth telling the owner
- Customers without a phone number visible to WhatsApp (username-only users) are not handled yet; their messages are dropped and logged.
- A reply outside 24 hours from the customer's last message cannot be sent (no templates yet).
- Bangla wording has not been reviewed by a native speaker yet.
