# Senior engineer: wallet
- **Order locks by id** whenever several pass rows are updated, so a shop-wide change and a stamp can't deadlock.
- **`changed_at` moves at least one second each time.** HTTP dates have whole seconds, so two quick stamps would otherwise look like no change to the phone.
- **Look back 30 seconds** when a phone asks what changed. A slower transaction may commit an earlier time later. Unchanged passes get a 304.
- **A cancelled pass never reads the member's code.** Test it directly.
- **Replace Google objects whole (PUT)**, so removed fields disappear. On 404, insert.
- **Google alerts** use an added message, since the field alert's documented values disagree. A quota refusal counts as success.
- **Client certificates need files** in Python's TLS. Write an encrypted key to a private temporary folder, load it and delete it.
- **Artwork is cached** by what it shows. Drawing the pattern is the slow step.
