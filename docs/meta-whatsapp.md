# Meta WhatsApp Cloud API: what the docs say and where our code differs (Phase 1 gate readiness, step 2)

Status: **for owner approval. No code is changed yet.**
Read from developers.facebook.com on 2026-12-03 by two research passes (webhooks; sending, templates, errors, tokens). Pages read: set-up-webhooks, create-webhook-endpoint, the messages webhook reference and its status/image/audio/interactive/location/button pages, the messages send reference, send-messages guide, templates overview, error-codes, access-tokens, mark-message-as-read. "Not found" marks what the pages did not say. Short field names are verbatim; JSON values are from the pages' examples, not recordings from a live number.

## 1. Webhook (inbound)

| Item | Documented | Our code (`channels/meta_webhook.py`) |
|------|-----------|----------------------------------------|
| Verification | `GET <callback>?hub.mode=subscribe&hub.challenge=..&hub.verify_token=..`; compare the token; reply **200 with the challenge**, anything else for a bad token (400-level). Sent each time the URL or token is saved in the App Dashboard. HTTPS only, no self-signed certs. | Matches (200 + challenge, else 403, constant-time compare). |
| Signature | Header `X-Hub-Signature-256: sha256=<hash>`, HMAC-SHA256 of the POST body with the **app secret**. | Matches. Not stated: "raw bytes" and "hex". We use raw bytes and hex (the standard reading, and what the 64-character example shows); the first real delivery proves it. |
| Envelope | `object` = `whatsapp_business_account`; `entry[].id` = WABA id; `entry[].changes[].field` = `messages`; `value.messaging_product`, `value.metadata.display_phone_number`, `value.metadata.phone_number_id`; `value.contacts[]` (`profile.name`, `wa_id`, `user_id`). | Matches the paths we read (`metadata.phone_number_id`, `contacts[].wa_id`, `contacts[].profile.name`). |
| Inbound message | `messages[]`: `from`, `from_user_id`, `id` (`wamid....`), `timestamp` (epoch seconds, **string**), `type`, plus an object named after the type. Text: `text.body`. | Reads `id`, `from`, `type`, `text.body`. Ignores `timestamp` (uses receive time). |
| Other inbound types | `image{caption,mime_type,sha256,id,url}`, `audio{...,voice}`, `location{address,latitude,longitude,name,url}`, `interactive{type: button_reply{id,title} / list_reply{id,title,description} / product{...}}`, `button{payload,text}` (quick-reply tap on a template), `context{from,id}` on replies. Unsupported content arrives with `errors` and type `unsupported`. | Types we keep: text, image, audio, video, document, location, template; everything else is stored as `other`. See differences D4, D5. |
| Status | `statuses[]`: `id` (the outbound wamid), `status` = `sent`, `delivered`, `read`, `failed` (and `played` for voice), `timestamp`, `recipient_id` (may be absent), `recipient_user_id`, `conversation{...}` and `pricing{...}` (conversation omitted from v24.0), `errors[]` on failure: `code`, `title`, `message`, `error_data.details`, `href`. | Reads `id`, `status`, and `errors[0].title` or `message`. Drops `code`. See D6. |
| Retries | Any non-200: retried immediately, then with decreasing frequency for up to **7 days**; duplicates possible, so dedupe. Batches of up to **1000** updates are possible but not guaranteed. Payload up to 3 MB. | Idempotent by `external_id`; returns 500 on a store failure so Meta retries; loops over the whole batch. Fine. |
| Subscribe | Subscribe the app to the `messages` field of `whatsapp_business_account` (App Dashboard, or the Application Subscriptions API with an app token). Permission: `whatsapp_business_messaging` for messages. | Operator step, in `docs/pilot-onboarding.md`. |
| Not found | A response **timeout** value; a `read` status example; a definitive answer on `+` in `from`. | Respond fast (we only store and enqueue). |

### Phone number format (unclear in the docs)
The sample payloads show `from` and `wa_id` **without** `+` (`16505551234`). The per-type reference tables describe the sender number as `+16505551234`. The send guide recommends including `+` and the country code in `to`. We store `from` as given (no `+`) and send it back as `to`. This is the documented way to reply to the number that wrote to us, and the first live test settles it. Normalising our own copy is deliberately **not** done blind.

### Users without a phone number (BSUID)
New fields `from_user_id`, `contacts[].user_id`, `statuses[].recipient_user_id` (format like `US.13491208655302741918`) exist because "phone fields can be omitted" for some users. Our parser skips any message without `from`. See D7.

## 2. Sending (outbound)

| Item | Documented | Our code (`channels/graph_client.py`) |
|------|-----------|----------------------------------------|
| Endpoint | `POST https://graph.facebook.com/<VERSION>/<PHONE_NUMBER_ID>/messages` | Same. |
| Auth | `Authorization: Bearer <token>` and `Content-Type: application/json` | Same (requests sets the content type for `json=`). |
| Text body | `messaging_product` (required), `recipient_type` (`individual` or `group`, **required**), `to` (required), `type` (required), `text.body`, `text.preview_url` (boolean, optional). | Sends `messaging_product`, `to`, `type`, `text.body`. **No `recipient_type`.** See D1. |
| Success | `messaging_product`, `contacts[]` (`input`, `wa_id`), `messages[]` (`id`; `message_status` for templates). It only says the request was accepted; delivery is reported by the webhook. | Reads `messages[0].id`. Matches. |
| Template body | `type: template`, `template.name`, `template.language.code`, `template.components[]` (`type: body`, `parameters[]` of `{type: text, text}`; named parameters add `parameter_name`). Template must be `APPROVED`. | Sends name and language only, **no components**. See D2. |
| 24-hour rule | Templates are "the only type of message" allowed outside the customer service window; the window opens on each user message and lasts 24 hours. Outside it a free-form send fails with **131047**. | The sender refuses outside the window itself. Matches. |
| Error envelope | `error.message`, `error.type`, `error.code`, `error.error_data{messaging_product,details}`, `error.fbtrace_id` (`error_subcode` deprecated from v16). The page advises handling by `code` and `details`. Errors can also arrive by webhook. | Keeps only `Graph API returned <status>`. See D3. |
| Text length | **Not found.** | `MAX_TEXT_LENGTH = 4096` is our assumption. See D8. |
| Mark as read | `POST .../messages` with `{messaging_product, status: "read", message_id}` returns `{"success": true}`; within 30 days. | Not used. Not needed for shadow mode. |
| Limits | 80 messages per second per number by default; **1 message per 6 seconds to the same user** (bursts allowed, borrowing from later quota); 200 requests per hour per app and account by default, 5000 for active accounts. | Our per-tenant limit is 30 a minute; it does not model the per-user limit. Noted. |

### Errors that matter to us
| Code | Meaning (page text) | Treat as |
|------|--------------------|----------|
| 190 | access token expired | Not retryable; mark the connection needing a new token, tell the vendor |
| 131047 | more than 24 hours since the customer last replied | Template needed; do not retry |
| 131026 | unable to deliver (not a WhatsApp number, old client) | Not retryable |
| 130403 / 131050 | business blocked the user / user stopped marketing messages | **Do not retry**; stop sending to this customer |
| 131048 / 131064 | spam or messaging-limit restrictions | Not retryable now; vendor action in WhatsApp Manager |
| 130429, 80007, 4, 131056, 2, 131016 | throughput, WABA rate limit, app rate limit, pair limit, temporary overload | "Wait and retry"; the cloud-api page suggests backoff of 4^X seconds |
| 132001 | template missing in that language or not approved | Not retryable |
| 131009 | invalid parameter (for mark-as-read an invalid message id) | Not retryable |

### Tokens and permissions
System user access token (long-lived) for a developer's own business; Business Integration System User token for Tech Providers via Embedded Signup; user tokens are short-lived (testing only). Assign `business_management`, `whatsapp_business_management`, `whatsapp_business_messaging`; the system user needs Partial or Full access to the WhatsApp account and the Messaging account, otherwise error `200`. The `set-up-access-token` page returned 404; the token facts come from the access-tokens page.

### Graph API version
The newest pages use **v27.0** in every example. No page states "the current version is X" with a date. So `v27.0` is the **latest version seen in the docs**, not a confirmed current one.

### WABA webhook subscription endpoint
`/<WABA_ID>/subscribed_apps` supports GET, POST and DELETE (from a rate-limit table). The body and response were **not found**, so we do not call it. Pilot shops are subscribed by the vendor in the App Dashboard.

## 3. Differences and proposed fixes (only after you approve)

| # | Difference | Proposed change | Risk if left |
|---|-----------|-----------------|--------------|
| D1 | Send body has no `recipient_type`, documented as required | Add `recipient_type: "individual"` | Send may be rejected |
| D2 | Template send has no `components`, so a template with variables fails (132000) | Pass `components` through; keep the sender refusing unapproved templates | Template sends fail |
| D3 | Graph errors reduced to the HTTP status | Parse `error.code`, `error.message`, `error_data.details`; store `code: message` on the RAI Message row; raise a typed error for token (190), window (131047), do-not-retry (130403, 131050) and retryable codes; add a single bounded retry for the "wait and retry" group | Owner sees only "Graph API returned 400", cannot tell a bad token from a closed window |
| D4 | Interactive and template quick-reply taps (`button`, `interactive`) are stored as `other` with no text, so the agent sees `[other]` | Keep their text: `button.text`, `interactive.button_reply.title`, `interactive.list_reply.title`; store type `interactive`/`button` | A customer who taps "Yes" gets no sensible answer |
| D5 | `sticker`, `reaction`, `contacts`, `order`, `unsupported` are stored as `other` | Keep as `other` (the agent says it could only read text) | None for the pilot |
| D6 | Status error loses the numeric `code` | Store `code` and `title`; also handle `played` | Cannot see why a message failed |
| D7 | A message with no `from` (BSUID user) is silently skipped | **Decision for you:** for the pilot, log and drop (phone-number users only), or add `from_user_id` as an alternate profile key | Some customers may never reach the shop owner |
| D8 | `MAX_TEXT_LENGTH` 4096 is not documented | Keep 4096 and list it as unverified; the first live send tests it | A long draft fails at Meta |
| D9 | `graph_api_version` is empty, so sends refuse | Set `v27.0` as the default value **after** the first real send succeeds; until then leave empty | Nothing sends until set |
| D10 | Fixtures `tests/fixtures/meta/` were written from memory | Replace with documented-shape fixtures (text, image, audio, location, button, interactive, status sent/delivered/failed with `errors`); label them as doc-shaped, not recordings | Tests prove less than they appear to |
| D11 | `RAI Message Template` does not exist, so every template send is refused | Create a small DocType filled **by hand** by the vendor (channel connection, name, language, status, category, body). No Meta sync: the management API for listing templates was not read | Out-of-window sends stay impossible (that is the safe default for shadow mode) |

## 4. Questions for you
1. **Approve D1 to D6, D8, D10** as the code changes for this step?
2. **D7:** pilot with phone-number users only (recommended; drop and log the rest), or support BSUID users now?
3. **D11:** create the hand-filled `RAI Message Template` DocType now, or leave templates out until a shop needs a follow-up outside the 24-hour window? (My recommendation: leave it out; the AI only answers customers who just wrote.)
4. **D9:** is `v27.0` acceptable as the version to try first, set only after a real send works?
5. **Live check:** do you have, or can you create, a Meta test phone number and app (app id, app secret, verify token, permanent system-user token)? Without it, this step is verified on doc-shaped payloads only and I will say so.
