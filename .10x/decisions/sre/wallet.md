# SRE: wallet

- **Stamping doesn't depend on Apple or Google.** An outage there only delays saved cards.
- **Retries:** after 30 seconds, then less often, 12 tries. The next visit starts again.
- **One sender per card.** A sender that dies loses its hold after 60 seconds.
- **Warnings on `/admin`:** cards waiting to update, certificates within 30 days of ending, a refused connection, a key that no longer opens.
- **Measured on this machine, with stand-ins:** stamps 19 ms at the median and 27 ms at the 95th percentile, 75 updates a second. Real speed depends on Apple and Google.
- **Runbook:** `tapt/docs/RUNBOOK.md` and `tapt/docs/WALLET.md`.
