"""Unit tests for data quality: check_text on small synthetic inputs.
Each case names the exact defect the checker must report — or, for a
clean file, that it reports nothing at all."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.dataquality import check_text


def _issues(report):
    return [f.issue for f in report.findings]


class TestDataQualityCsv(unittest.TestCase):
    def test_wrong_field_count(self):
        text = "id,amount,date\nT-1,10.00,2026-11-01\nT-2,20.00\n"
        report = check_text(text, "export.csv")
        self.assertEqual(_issues(report), ["wrong field count"])
        self.assertEqual(report.findings[0].line, 3)
        self.assertEqual(report.total_rows, 2)
        self.assertEqual(report.good_rows, 1)

    def test_impossible_date(self):
        text = "id,amount,date\nT-1,10.00,2026-13-07\n"
        report = check_text(text, "export.csv")
        self.assertEqual(_issues(report), ["impossible date"])
        self.assertEqual(report.findings[0].line, 2)
        self.assertIn("2026-13-07", report.findings[0].detail)
        self.assertEqual(report.total_rows, 1)
        self.assertEqual(report.good_rows, 0)

    def test_total_does_not_add_up(self):
        text = "id,amount\nT-1,10.00\nT-2,20.00\nTOTAL,25.00\n"
        report = check_text(text, "export.csv")
        self.assertEqual(_issues(report), ["total does not add up"])
        self.assertEqual(report.findings[0].line, 4)
        self.assertIn("stated 25.00, rows sum to 30.00", report.findings[0].detail)
        self.assertEqual(report.total_rows, 2)
        self.assertEqual(report.good_rows, 2)

    def test_clean_csv_has_no_findings(self):
        text = "id,amount,date\nT-1,10.00,2026-11-01\nT-2,20.50,2026-11-02\n"
        report = check_text(text, "export.csv")
        self.assertEqual(report.findings, [])
        self.assertEqual(report.total_rows, 2)
        self.assertEqual(report.good_rows, 2)


class TestDataQualityJson(unittest.TestCase):
    def test_truncated_json_recovers_records_and_flags_bad_year(self):
        text = (
            '{"items": [{"id": "r-001", "title": "First", "year": 2020}, '
            '{"id": "r-002", "title": "Second", "year": 2031}, '
            '{"id": "r-003", "title": "Third", "year": 19'
        )
        report = check_text(text, "reading-list.json")
        issues = _issues(report)
        self.assertIn("truncated or malformed JSON", issues)
        self.assertIn("records recovered", issues)
        self.assertIn("bad year", issues)
        self.assertIn("2 complete records", report.findings[1].detail)
        self.assertEqual(report.total_rows, 2)
        self.assertEqual(report.good_rows, 1)


if __name__ == "__main__":
    unittest.main()
