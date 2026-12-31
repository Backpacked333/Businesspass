# Architect: wallet (ADR-004)
| Part | Job | Depends on |
|---|---|---|
| `outbox.py` | Mark passes as due. Plain SQL, called by the ledger and shop settings | db |
| `issuers.py` | Make, check, store and load Apple and Google credentials | db, auth (sealing) |
| `art.py` | Draw the strip, icon and logos | sign (colors) |
| `wallet.py` | Issue a pass, and turn a pass row into Apple or Google content | issuers, art, ledger |
| `courier.py` | Claim due passes and send them | wallet, issuers |
| `wallet_web.py` | Routes for customers, Apple's devices, operators and the schedule | all of the above |

**Flow:** stamp, mark due, commit, reply. Then the counter calls send, the courier claims, and pushes. The phone asks which passes changed and downloads each one.

**Failure modes**
- Apple or Google down: rows stay due and retry with growing gaps.
- Sender dies midway: the lease ends after a minute and the next sweep picks the row up.
- Card changes while being sent: the version no longer matches, so it stays due.
- Certificate expired: buttons hide, sends stop using attempts, and the operator page says so. Renewing makes every pass due.
- Device gone: Apple answers 410 and the registration is deleted.
