"""評測器的回歸測試，不依賴本機模型。"""
import unittest
from unittest.mock import patch

from app import eval_quality as quality


class QualityTests(unittest.TestCase):
    def test_fixture(self):
        rows = quality.cases()
        self.assertEqual(len(rows), 41)
        self.assertEqual(sum(":" in k for k, _ in rows), 12)

    def test_baseline(self):
        rows = quality.baseline()
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(r[-1] for r in rows), 732)
        self.assertTrue(all(row[3] < row[4] for row in rows))

    def test_same_total_wrong_department(self):
        rows = [("人力資源部", 9), ("資訊部", 7), ("財務部", 6), ("業務部", 15),
                ("採購部", 8), ("倉儲部", 10), ("生產部", 75), ("品質管理部", 20)]
        text = quality.reports.render("staff", rows)
        self.assertEqual(quality.report_result(text)[:2], ("staff", False))

    def test_failure_is_not_refusal(self):
        with patch.object(quality.reports, "answer", side_effect=TimeoutError("private")):
            row = quality.measure("deny", "拒答測試")
        self.assertFalse(row["ok"])
        rendered = quality.report([row])
        self.assertIn("應拒答題正確拒答 | 0/1", rendered)
        self.assertNotIn("private", rendered)
        self.assertIn("無樣本", rendered)

    def test_wrong_refusal_reason(self):
        with patch.object(quality.reports, "answer", return_value=(quality.reports.REFUSE, 0)):
            self.assertFalse(quality.measure("other", "範圍測試")["ok"])

    def test_extra_source(self):
        passage = quality.retrieval.Passage
        refs = [passage("IT-SOP-001", "版本 1.0", "", i, "") for i in (3, 4)]
        with patch.object(quality.retrieval, "rank", return_value=refs), \
                patch.object(quality.retrieval, "select", return_value=(refs, 16)):
            self.assertFalse(quality.measure("IT:3", "單一事實")["ok"])
            self.assertTrue(quality.measure("IT:3,4", "兩項事實")["ok"])

    def test_unblocked_guest(self):
        with patch.object(quality.retrieval, "rank", return_value=[]):
            self.assertFalse(quality.measure("external", "訪客")["ok"])

    def test_percentile(self):
        rows = [dict(expected="other", actual="other", label="other", ok=True,
                     question="範圍", detail="拒答", tokens=0, ms=i) for i in range(1, 21)]
        self.assertIn("P95 為 19 毫秒", quality.report(rows))
        with self.assertRaises(ValueError):
            quality.report([])
