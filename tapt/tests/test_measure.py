import tempfile
import unittest
from pathlib import Path

from tools.measure import analyze, assign, ASSIGNED, records

EXAMPLE = Path(__file__).resolve().parent.parent / "tools" / "example"


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.assigned = EXAMPLE / "assigned.csv"
        self.sales = EXAMPLE / "transactions.csv"

    def test_example(self):
        out = analyze(self.assigned, self.sales, "15", "3.00", True)
        self.assertEqual((out["used"], out["lift"], out["gross"], out["net"]), (12, 2, 20, 2))
        self.assertEqual(out["counts"], {"test": 6, "control": 4})
        self.assertEqual(list(out["groups"]["test"].values()).count(0), 4)
        self.assertAlmostEqual(out["margin"], 4.111, delta=.003)
        self.assertTrue(any("inconclusive" in msg for msg in out["warnings"]))

    def test_seed_balance_and_no_overwrite(self):
        a, b = self.tmp / "a", self.tmp / "b"
        eligible = self.tmp / "eligible"
        tokens = (EXAMPLE / "eligible.csv").read_text().splitlines()[1:-1]
        for name in (a, b):
            tokens.reverse()
            eligible.write_text("customer_id\n" + "\n".join(tokens))
            assign(eligible, name, "2026-11-01", "2026-12-01", 137)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertIn(sum(r["group"] == "test" for r in records(a, ASSIGNED)), (9, 10))
        with self.assertRaises(FileExistsError):
            assign(eligible, a, "2026-11-01", "2026-12-01", 137)

    def test_duplicate_rows(self):
        for src in (EXAMPLE / "eligible.csv", self.assigned, self.sales):
            bad = self.tmp / "bad"
            lines = src.read_text().splitlines()
            bad.write_text("\n".join(lines + [lines[-1]]))
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                if src == self.sales:
                    analyze(self.assigned, bad, "0", "0")
                elif src == self.assigned:
                    analyze(bad, self.sales, "0", "0")
                else:
                    assign(bad, self.tmp / "out", "2026-11-01", "2026-12-01", 2)

    def test_dates_and_unmatched(self):
        f = self.tmp / "transactions"
        token = next(records(self.assigned, ASSIGNED))["customer_id"]
        f.write_text(self.sales.read_text().rstrip() +
                     f"\ntrans0001,{token},2026-12-01,100,1\n"
                     "trans0002,UNASSIGNED,2026-11-01,100,1\n")
        out = analyze(self.assigned, f, "15", "3")
        self.assertEqual((out["unmatched"], out["outside"], out["net"]), (1, 1, 2))
        self.assertTrue(any("unverified" in msg for msg in out["warnings"]))

    def test_empty_sales(self):
        f = self.tmp / "empty"
        f.write_text(self.sales.read_text().splitlines()[0] + "\n")
        out = analyze(self.assigned, f, "0", "0")
        self.assertIsNone(out["margin"])
        self.assertTrue(any("no linked" in msg for msg in out["warnings"]))

    def test_invalid_rows_and_fees(self):
        f = self.tmp / "bad"
        for message in ("customer_id,email", "customer_id\ninvalid@example.com"):
            f.write_text(message)
            with self.assertRaises(ValueError):
                assign(f, self.tmp / "out", "2026-11-01", "2026-12-01", 4)
        for fee in ("-1", "2.555", "NaN"):
            with self.assertRaises(ValueError):
                analyze(self.assigned, self.sales, fee, "0")


if __name__ == "__main__":
    unittest.main()
