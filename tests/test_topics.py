"""主題縮限只可使用目前可見的段落。"""
import json
import unittest
from unittest.mock import patch

from app import retrieval as r
from app import eval_evidence as ev


class TopicTests(unittest.TestCase):
    def setUp(self):
        self.qa = r.Passage("QA", "1", "客訴追蹤", 4, "一個工作天內告知案件編號。")
        self.pu = r.Passage("PU", "1", "採購需求申請", 4, "兩個工作天提供案件編號。")
        self.rows = [self.qa, self.pu]

    def test_ambiguous_field(self):
        self.assertEqual(r.focus("請購的案件編號", self.rows), [self.pu])
        self.assertEqual(r.focus("客訴的案件編號", self.rows), [self.qa])

    def test_no_missing_document_loaded(self):
        with patch.object(r, "documents") as docs:
            self.assertEqual(r.focus("請購的案件編號", [self.qa]), [self.qa])
            docs.assert_not_called()

    def test_allowed_topic_expansion(self):
        later = r.Passage("QA", "1", "客訴追蹤", 2, "準備原始紀錄。")
        ranked = [self.qa] + [self.pu] * 10 + [later]
        self.assertEqual(r.focus("客訴流程", ranked), [later, self.qa])
        self.assertEqual(r.focus("不明問題", ranked), ranked[:10])

    def test_dual_order(self):
        q = "請購和客訴的案件編號分別要等多久？"
        self.assertEqual(r.focus(q, self.rows), self.rows[::-1])
        with patch.object(r, "choose", return_value=(self.rows.copy(), 9)):
            self.assertEqual(r.select(q, self.rows)[0], self.rows[::-1])

    def test_partial_comparison(self):
        with patch.object(r, "choose", return_value=([self.qa], 9)):
            self.assertEqual(r.select("客訴與請購分別要等多久", self.rows), ([], 9))

    def test_format_is_not_time(self):
        with patch.object(r, "choose", return_value=([self.qa], 9)):
            for q in ["客訴編號幾碼？", "案件編號以什麼開頭？", "單號有幾位數？"]:
                self.assertEqual(r.select(q, self.rows)[0], [])

    def test_prefix_not_suffix(self):
        row = r.Passage("QA", "1", "客訴追蹤", 2, "編號結尾是 X。")
        with patch.object(r, "choose", return_value=([row], 8)):
            self.assertEqual(r.select("編號字首為何？", [row])[0], [])

    def test_topic_fixture(self):
        data = json.loads(ev.FIXTURE.with_name("topics_baseline.json").read_text("utf8"))
        self.assertEqual(len(data), 16)
        self.assertIn("df9d1fc", ev.compare(data, data, topics=True))
        with self.assertRaises(ValueError):
            ev.compare(data, data)
