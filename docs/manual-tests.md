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
