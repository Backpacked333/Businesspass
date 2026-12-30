# Points cards

Status: approved 2026-12-30. Adds to the live service design. Punch cards don't change.

## What it does
- Each shop is either **punch** or **points**. The choice is made when the shop is added and locks once its first customer joins.
- A points shop sets **points per $1** (1 to 100) and **1 to 10 rewards**, each with a name and a cost in points.
- Staff scan the card, type the sale total and add the points. The button shows how many points before they press it.
- The same screen lists the rewards the customer can afford. Using one takes a confirming tap and removes its cost.
- The customer sees their balance, every reward, and how far each one is.
- Undo within a minute, safe retries, optional receipt numbers, card replacement and pausing work as they do for punch cards.
- Owners also see the sales total recorded with cards.

## Rules
- Points = sale total x points per $1, rounded down. $12.50 at 1 point per $1 gives 12.
- Totals run from $0.01 to $10,000. A sale too small to earn a point is refused with an explanation.
- Points are worth what the reward list says on the day they are used. Changing a cost never changes a balance.
- If a reward's cost changed after staff opened the card, the action is refused and the new list is shown.
- Removing a reward keeps its history.
- The wait between stamps defaults to 0 for points shops, since each entry needs a typed total. Owners can set one.

## Not included
Points per item, bonus or double-point days, expiry, tiers, other currencies, and reading totals from a till system. Points per $1 comes from what staff type, so it is only as accurate as they are.
