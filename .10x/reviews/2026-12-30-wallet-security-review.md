# Security review: wallet

Date: 2026-12-30. An independent reviewer read the code and reproduced ten problems. All are fixed, with tests in `tapt/tests/test_wallet.py`.

| Severity | Finding | Fix |
| --- | --- | --- |
| High | A lost phone asking for a pass just as staff replaced the card got the new code | The presented code is checked again under the lock |
| High | An old pass downloading at that moment could be drawn with the new code | The pass is locked while it's drawn |
| Medium | Two senders could keep re-sending one card | One sender holds a card at a time |
| Medium | A slow Google could outlast the function limit and repeat without end | Each batch has a time limit, connections finish separately, tries are counted at the start |
| Medium | A refused Apple certificate's warning could clear by itself | Only an accepted send clears it |
| Medium | Anyone could make the server draw pictures repeatedly | Only possible balances, one address each, cached |
| Low | Reconnecting could deadlock with a send | Separate transactions |
| Low | One failing phone blocked the customer's others | Every phone is tried |
| Low | A changed `TAPT_SECRET` showed customers an error page | The button hides and `/admin` says why |
| Low | "0 stamps to go" after a goal was lowered | Says the reward comes with the next stamp |

## Dependencies
Checked against OSV. Only pillow's CVE-2026-137940 is open, in a part the app never uses. No fix is out.

## Can't be checked without real accounts
- Whether Apple delivers these silent pushes promptly.
- Exactly what iPhones send when registering.
- Google's rate limits.
