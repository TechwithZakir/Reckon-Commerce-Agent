# Open questions

Facts we could not verify. Do not guess; ask the owner. Details: `platform-contract.md`.

1. **Meta Tech Provider and Embedded Signup:** is the Reckon Meta app approved? Where are the app id and secret stored (own configurable settings, decided)? Which Graph API version is current (verify in Meta docs before any call)?
2. **Queue `rai_commerce_agent`:** needs a supervisor worker and bench config on the server (not edited by us). Until then jobs use `long`.
3. **Top-up invoice type:** platform has none; top-ups are entered by hand (decided). Ask the platform owner if an automatic flow is wanted later.
4. **Prepaid balance accounting** (liability or income): for the vendor's accountant.
5. **Workspace and home route** in `saas_module.get_module_definition` are placeholders (`app`, `/app`) until the Phase 1 screens exist.
6. **Role sync for a company that adds our module later:** assumed to be handled by the platform's `team.py` via `tenant_role_prefix`; not yet tested on a real site.
7. **Tenant record for token:** `as_dict` returns `token = None`; verify on a real site that no internal Frappe path needs it.
8. **Server state (deferred by owner, 2026-12-02):** `distribution.reckon.tech` has an app named `reckon_ai_agent` installed by Claude on 2026-12-02 as a test (the early copy of this project; no data, roles `Commerce Agent Admin/User`, DocTypes `RAI Tenant Settings`, `RAI Channel Connection`, SaaS Module `commerce_agent` enabled, no plan). The owner has an existing, different `reckon_ai_agent` whose repo was not found; it is not on this bench. **Left as is; the owner will sort it out later.** The commerce app is now `rai_commerce_agent` (local only, not installed on any site). It cannot be installed on that site until the old copy is uninstalled, because both define the same `RAI *` DocTypes. Site backup taken before the first install: `sites/distribution.reckon.tech/private/backups/20261202_143535-*`.
9. `platform_api/` folder replaces the SDD's `api/` (Frappe needs a folder per module in `modules.txt`, and the module is "Platform API"). Confirm or rename the module to "API".
10. The two-tenant integration tests (`tests/integration/test_tenant_isolation.py`) have never run. They need `rai_commerce_agent` installed on a test site.
11. The SDD `.docx` still names the app `reckon_ai_agent`; `CLAUDE.md`, `KICKOFF-PROMPT.md` and the docs now say `rai_commerce_agent`.
