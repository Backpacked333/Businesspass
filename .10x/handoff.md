# Handoff

**Now:** the look is on hold, waiting for the owners. Read "New look, on hold" in `status.md` first: the home page in the code is a draft they turned down. Wallet is the main selling point, but they want it said once, not in every section. Wallet passes stay one flat color because Apple allows nothing else there.
Latest: the home page and our own icons are built and tested, see `decisions/sde/landing-page.md`. They add migration `006_leads.sql`, which must run before the new version is released.
Before that: the premium redesign is built and tested, see `decisions/sde/premium-redesign.md`. It adds migration `005_marks.sql`, which must run before the new version is released.
To: the owners. Wallet passed QA and security review. It has never met a real Apple or Google account.
Runbook: `tapt/docs/RUNBOOK.md`. Wallet guide: `tapt/docs/WALLET.md`.

Owners must decide or do:
- **Name.** Punch Pass was chosen 2026-12-30, but PunchPass (punchpass.app) already sells digital loyalty cards to cafés and has an iPhone app, and Punchpass (punchpass.com) sells studio software. The owners were told and chose to keep the name. Have a trademark lawyer check it before spending on print or ads. Changing it is one setting, `TAPT_NAME`.
- **Apple's rules.** Send the question in `tapt/docs/WALLET.md` before selling wallet cards.
- Domain, hosting accounts, Apple and Google accounts, official button artwork, making the repository private.
