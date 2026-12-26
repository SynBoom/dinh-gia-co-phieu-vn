"""P0 offline evidence only. No live valuation or edits to the original snapshot."""

import json
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures" / "v2_p0"

PAIRS = {
    "isb27": (58771410, 58777199),
    "isb30": (3469867, 3523691),
    "isb39": (-25242799, -25255503),
    "isb41": (-3192186, -3196898),
    "isa22": (35177663, 35211411),
    "bsa53": (2442279166, 2442324081),
    "bsb104": (1673525675, 1673525675),
    "bsb113": (1672534846, 1672534846),
    "bsa78": (224558726, 224587750),
}


class Versions(unittest.TestCase):
    def test_windows_reconciliation(self) -> None:
        self.assertEqual(sum(a != b for a, b in PAIRS.values()), 7)
        for table in ("IS", "BS"):
            data = json.loads((ROOT / f"VCB{table}.json").read_text(encoding="utf8"))["data"]
            rows = [x for x in data["years"] if x["yearReport"] == 2025]
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual((row["ticker"], row["lengthReport"]), ("VCB", 5))
            for field, (_, revised) in PAIRS.items():
                if field.startswith(table.lower()):
                    self.assertEqual(row[field], revised * 1000000, field)
            self.assertLess(date.fromisoformat(row["publicDate"][:10]), date(2026, 10, 30))

    def test_revision_proof(self) -> None:
        delta = {k: b - a for k, (a, b) in PAIRS.items()}
        self.assertEqual(delta["bsa53"], 15891 + delta["bsa78"])
        self.assertEqual(
            delta["isa22"], sum(delta[x] for x in ("isb27", "isb30", "isb39", "isb41")) - 8449
        )

    def test_no_lookahead(self) -> None:
        import yaml

        from sector_policy import eligible_revision

        books = yaml.safe_load(
            (ROOT.parents[1] / "sector_playbooks.yaml").read_text(encoding="utf8")
        )
        evidence = books["guidance"]["evidence"]["VCB_FY2025"]
        published = evidence["revision_published"]
        self.assertEqual(published, "2026-10-30")
        for day in ("2026-03-29", "2026-10-29", "2026-10-30", "bad"):
            self.assertFalse(eligible_revision(published, day))
        self.assertFalse(eligible_revision(None, "2026-11-02"))
        self.assertTrue(eligible_revision(published, "2026-11-02"))
