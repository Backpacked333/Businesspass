# Measure the profit from one campaign

Run this local tool separately for each merchant with Python 3.10 or newer. It uses only the standard library. It reads pseudonymous point-of-sale (POS) records and makes no network calls. It does not connect to the live service or any Wallet service.

## Try the synthetic example

Run these commands from the `returnkit` folder.

```sh
python3 -m tools.measure assign tools/example/eligible.csv my_assignment.csv --seed 37 --start 2026-11-01 --end 2026-12-01
python3 -m tools.measure analyze tools/example/assigned.csv tools/example/transactions.csv --fee 15 --campaign-cost 3 --coverage-confirmed
python3 -m unittest tests.test_measure
```

The first command illustrates how a new allocation is frozen and refuses to overwrite its output. The second uses the original frozen sample that generated the example sales. Keep each trial's own assignment file, even if you save its seed.

In the synthetic November trial, 20 customers were eligible. The 10 assigned to the campaign generated $50 in contribution, and the 10 controls generated $30. Ten people made no observed purchases. Estimated lift is $2 per assigned customer, or $20 for the 10 treated customers. Subtracting $15 in fees and $3 in other costs leaves **$2 estimated net contribution**. The rough 95% interval runs from **−$39.11 to +$43.11**. This tiny example cannot establish a profit. The costs are illustrative.

## Run a merchant pilot

1. Pick one shop and a single intervention. For example, among previous customers eligible to receive an offer who have been away 21–45 days, randomly send half a return offer. Keep the usual experience for controls. If both groups already have a pass, this measures the campaign's incremental effect, not the value of the whole program.
2. Verify that the POS can identify purchases for both groups in the same way, independent of whether anyone shows a pass. A database of offer scans alone cannot measure lift. Set the outcome window and stopping date in advance. Allow enough time to catch purchases pulled forward by the offer.
3. The merchant prepares `eligible.csv` with exactly one column, `customer_id`, containing one stable random token per eligible person. Use unrelated random tokens for transaction IDs. Use 8–64 ASCII letters, digits, hyphens or underscores, starting with a letter or digit. Keep the mapping at the merchant. Never supply contact info, Wallet identifiers, card numbers, receipts or reversible encodings of them. Protect these files as sensitive business data. The script checks syntax only.
4. Run `assign` once before sending anything. Choose an integer seed before seeing outcomes and save it. The start date is inclusive and the end date exclusive, using the shop's local calendar. Save a read-only copy of the resulting CSV. Have the merchant target only the test group through its authorized channels. Retain everyone in the analysis, even people who ignored the offer.
5. After the window ends, export every POS transaction for the cohort, including ordinary purchases and free reward redemptions. Use exactly the header and order in `tools/example/transactions.csv`. Supply one row per transaction, summed across line items, with a globally unique event ID. Duplicate IDs stop the run. Distinct IDs representing the same sale cannot be detected. Use ISO dates and plain USD amounts with up to two decimals.
6. Enter `net_revenue` after discounts, excluding sales tax and tips. Enter `variable_cost` for product, packaging, payment processing and any directly incremental labor. A free item could have revenue 0 and cost 2. Record a refund as a separate unique event with negative revenue and reverse only costs actually recovered. Never include both a netted refund and a separate refund row.
7. Run `analyze` against your frozen allocation and sales. Pass the incremental service fee for the pilot window in `--fee` and total out-of-POS campaign costs such as message charges in `--campaign-cost`. Use 0 when appropriate. Do not subtract an already discounted offer, a reward cost in the POS, or a shared fee twice. To test whether the campaign covers the entire subscription, use the full fee and label that comparison accordingly.
8. Use `--coverage-confirmed` only after checking the export against independent POS totals, stable ID linkage, missing sales, customer overlap and dates in both groups. That flag records your judgment for this run. The tool cannot verify that an absent person actually made no purchases.

## Read the estimate

Each assigned person contributes the sum of net revenue less variable cost in the window, including zero for no observed purchase. Lift equals the difference in group means. The approximate 95% interval uses 1.96 times the square root of the sum of each arm's sample variance divided by its own sample size. Test-group dollars multiply lift and both bounds by test group size only. Net dollars then subtract the same known fixed costs once.

A positive lower net bound is encouraging only with reliable coverage and independent randomized customers. An interval spanning zero is inconclusive. A negative upper bound suggests the tested economics failed. Small groups, outliers, shared accounts, spillovers, repeated interim checks and missing purchases can undermine inference. The 30-person warning is a heuristic, not a power calculation. This estimate excludes general overhead, taxes and future customer value.
