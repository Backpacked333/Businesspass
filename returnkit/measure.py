#!/usr/bin/env python3
"""Offline, single-merchant, randomized campaign measurement. See MEASURE.md."""
import argparse
import csv
import math
import random
import re
import statistics
from datetime import date
from pathlib import Path

ELIGIBLE = ["customer_id"]
ASSIGNED = ELIGIBLE + ["group", "start", "end"]
SALES = ["transaction_id", "customer_id", "date", "net_revenue", "variable_cost"]
GROUPS = ("test", "control")


def records(path, headers):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames != headers:
            raise ValueError(f"{path} requires exactly {','.join(headers)}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path} has a malformed row at line {reader.line_num}")
            for col in headers:
                if col.endswith("_id") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{7,63}", row[col]):
                    raise ValueError(f"{path} requires random opaque {col} tokens at line {reader.line_num}")
            yield row


def day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Dates must use YYYY-MM-DD")
    return date.fromisoformat(value)


def window(start, end):
    if day(start) >= day(end):
        raise ValueError("End must be after start")
    return start, end


def cents(value):
    if not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        raise ValueError("USD amounts must be plain numbers with up to two decimal places")
    whole, _, part = value.lstrip("-").partition(".")
    return (-1 if value.startswith("-") else 1) * (100 * int(whole) + int(part.ljust(2, "0")))


def assign(eligible, output, start, end, seed):
    window(start, end)
    ids = [r["customer_id"] for r in records(eligible, ELIGIBLE)]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate eligible customer ID")
    if len(ids) < 2:
        raise ValueError("Need at least two eligible customers")
    ids.sort()
    rng = random.Random(seed)
    rng.shuffle(ids)
    first = rng.randrange(2)
    with Path(output).open("x", newline="", encoding="utf-8") as dest:
        write = csv.writer(dest)
        write.writerow(ASSIGNED)
        for index, token in enumerate(ids):
            write.writerow([token, GROUPS[(index + first) % 2], start, end])
    return len(ids)


def analyze(assignment, transactions, fee, campaign_cost, coverage_confirmed=False):
    fixed = cents(fee) + cents(campaign_cost)
    if cents(fee) < 0 or cents(campaign_cost) < 0:
        raise ValueError("Fees and campaign cost must be nonnegative")
    groups = {arm: {} for arm in GROUPS}
    arms, bounds = {}, None
    for row in records(assignment, ASSIGNED):
        token, arm = row["customer_id"], row["group"]
        if token in arms:
            raise ValueError("Duplicate assigned customer ID")
        if arm not in GROUPS:
            raise ValueError("Invalid assignment group")
        span = window(row["start"], row["end"])
        if bounds is not None and span != bounds:
            raise ValueError("Inconsistent assignment dates")
        bounds = span
        arms[token] = arm
        groups[arm][token] = 0  # Unobserved customers remain in the denominator.
    sizes = [len(groups[a]) for a in GROUPS]
    if min(sizes) == 0 or abs(sizes[0] - sizes[1]) > 1:
        raise ValueError("Need an intact balanced assignment file")
    start, end = bounds
    seen, active = set(), set()
    outside = unmatched = used = 0
    for row in records(transactions, SALES):
        txn, token = row["transaction_id"], row["customer_id"]
        if txn in seen:
            raise ValueError("Duplicate transaction ID. Supply one row per transaction.")
        seen.add(txn)
        date_string = day(row["date"]).isoformat()
        value = cents(row["net_revenue"]) - cents(row["variable_cost"])
        if not start <= date_string < end:
            outside += 1
        elif token not in arms:
            unmatched += 1
        else:
            used += 1
            active.add(token)
            groups[arms[token]][token] += value

    test, control = (list(groups[arm].values()) for arm in GROUPS)
    n, m = sizes
    lift = (statistics.mean(test) - statistics.mean(control)) / 100
    gross = n * lift
    net = gross - fixed / 100
    margin = None
    warnings = []
    if min(sizes) >= 2:
        se = math.sqrt(statistics.variance(test) / n + statistics.variance(control) / m) / 100
        if se > 0:
            margin = 1.96 * se
    if min(sizes) < 30:
        warnings.append("Fewer than 30 per group. The normal approximation may be unreliable.")
    if margin is None:
        warnings.append("No usable variance estimate. No confidence interval or decision.")
    elif net - n * margin <= 0 <= net + n * margin:
        warnings.append("The net interval includes zero. Profitability is inconclusive.")
    if not coverage_confirmed:
        warnings.append("POS coverage unverified. Missing purchases look like zeros. Do not make a decision.")
    if unmatched:
        warnings.append("Unassigned in-window sales excluded. Check ID matching and cohort scope.")
    counts = {a: len(active.intersection(groups[a])) for a in GROUPS}
    if min(counts.values()) == 0:
        warnings.append("One or both groups have no linked transactions. Verify the POS export before interpreting.")
    return dict(start=start, end=end, groups=groups, counts=counts, used=used,
                unmatched=unmatched, outside=outside, lift=lift, margin=margin,
                gross=gross, net=net, fixed=fixed / 100, warnings=warnings)


def money(amount):
    return f"{'-' if amount < 0 else ''}${abs(amount):,.2f}"


def report(result):
    print(f"POS window {result['start']} through {result['end']} (end excluded)")
    print(f"Transactions included {result['used']} | Unassigned {result['unmatched']} | Outside window {result['outside']}")
    for arm, values in result["groups"].items():
        print(f"{arm.upper():7}  {len(values)} assigned | {result['counts'][arm]} with transactions | "
              f"{money(sum(values.values()) / len(values) / 100)} mean contribution per assigned customer")
    n = len(result["groups"]["test"])
    for label, key, scale in [("Lift per assigned customer", "lift", 1),
                               ("Incremental contribution in test group", "gross", n),
                               ("Net after fee and campaign cost", "net", n)]:
        value = result[key]
        interval = ""
        if result["margin"] is not None:
            width = scale * result["margin"]
            interval = f"   approximate 95% CI [{money(value-width)}, {money(value+width)}]"
        print(f"{label}   {money(value)}{interval}")
    print(f"Total incremental fixed costs deducted once   {money(result['fixed'])}")
    for item in result["warnings"]:
        print(f"CAUTION   {item}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("assign", help="Freeze a new randomized allocation")
    create.add_argument("eligible")
    create.add_argument("output")
    create.add_argument("--seed", type=int, required=True)
    create.add_argument("--start", required=True, help="First local POS date included")
    create.add_argument("--end", required=True, help="First local POS date EXCLUDED")
    measure = commands.add_parser("analyze", help="Estimate incremental merchant contribution in USD")
    measure.add_argument("assignment")
    measure.add_argument("transactions")
    measure.add_argument("--fee", required=True, help="Total incremental service fees for this test")
    measure.add_argument("--campaign-cost", required=True, help="Additional campaign costs outside POS rows")
    measure.add_argument("--coverage-confirmed", action="store_true",
                         help="You independently verified complete, symmetric purchase capture for both arms")
    args = vars(parser.parse_args())
    action = args.pop("action")
    try:
        if action == "assign":
            count = assign(**args)
            print(f"Frozen allocation for {count} eligible customers. Keep this file unchanged.")
        else:
            report(analyze(**args))
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
