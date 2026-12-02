# First message to paste into Claude Code (plan mode)

Read CLAUDE.md and docs/reckon-ai-sdd.md. This is Reckon AI - Commerce Agent, a Frappe app (rai_commerce_agent), built on the Reckon SaaS platform.

Start with Phase 0 only (prompts 0.1 to 0.3 in section 14 of the document). Task 0.1 is docs/platform-contract.md: list what the platform must provide (tenant sign-up, plans and ledger, metering, admin, secrets storage, queues, Meta app access) and mark each item as confirmed, assumed or unknown by inspecting the real platform code I give you access to. Do not guess any item.

Give me a short plan first and wait for my approval. Do not write app code in this step. When Phase 0 is done, finish with the standard report from CLAUDE.md and propose the next prompt.

Later prompts, in order (all are in the document):
- Phase 1 to 2: prompts 1.1 to 2.4, then 2.5 and 2.6 (knowledge store decision and ingestion, section 17.8)
- Phase 3: 3.1 to 3.3, then 3.6 to 3.8 (retrieval, skills in the database, platform skill pack), then 3.4 and 3.5 (routing and delivery risk, section 16.7)
- Phase 4: 4.1 and 4.2, then 4.3 to 4.6
- Phase 5: 5.1 to 5.3
Stop at each phase gate for my review.
