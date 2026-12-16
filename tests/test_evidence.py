"""選段保護條件與評測配對，測試不呼叫模型。"""
import json
import unittest
from unittest.mock import patch

from app import eval_evidence as e
from app import retrieval as r


def passage(text, section=4, doc="A"):
    return r.Passage(doc, "版本 1.0", "排程", section, text)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.time = passage("每日十六點前完成發布。")
        self.other = passage("臨時異動要通知主管。", 5)

    def test_units(self):
        for q in ("幾點公布", "多少家廠商", "幾個工作天", "幾分鐘", "多少元"):
            self.assertTrue(r.units(q))
        self.assertFalse(r.units("哪幾點注意事項？"))

    def test_wrong_unit(self):
        with patch.object(r, "choose", return_value=([self.time], 8)):
            self.assertEqual(r.select("幾分鐘？", [self.time]), ([], 8))

    def test_no_cross_document(self):
        with patch.object(r, "choose", return_value=([self.other], 9)):
            self.assertEqual(r.select("幾點公布？", [self.other, passage("九點", 4, "B")]),
                             ([], 9))

    def test_verified_retry(self):
        for flag in (True, False):
            with patch.object(r, "choose", return_value=([self.other], 5)), \
                    patch.object(r, "verify", return_value=(flag, 8)):
                result = r.select("幾點公布？", [self.time, self.other])
                self.assertEqual(result, ([self.time] if flag else [], 13))

    def test_invalid_boolean(self):
        with patch.object(r, "api", return_value={"message": {"content": '{"answers":1}'}}):
            with self.assertRaises(ValueError):
                r.verify("幾點公布？", self.time)

    def test_abstain_stays_empty(self):
        with patch.object(r, "choose", return_value=([], 7)):
            self.assertEqual(r.select("幾點公布？", [self.time]), ([], 7))

    def test_flow_and_extra_evidence(self):
        parts = [self.time, self.other]
        with patch.object(r, "choose", return_value=(parts, 12)):
            self.assertEqual(r.select("幾點公布？", parts)[0], [self.time])
            self.assertEqual(r.select("完整流程？", parts)[0], parts)
            self.assertEqual(r.select("幾點公布、要通知誰？", parts)[0], parts)
            self.assertEqual(r.select("一般何時發布？若有異動呢？", parts)[0], parts)

    def test_baseline(self):
        base = json.loads(e.FIXTURE.with_name("evidence_baseline.json").read_text("utf8"))
        self.assertEqual(len(e.questions()), 24)
        self.assertIn("有答案合計", e.compare(base, base))
        with self.assertRaises(ValueError):
            e.compare(base, base[::-1])
