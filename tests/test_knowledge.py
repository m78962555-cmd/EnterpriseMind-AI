"""檢查知識語料和評測答案，不呼叫模型。"""
import json
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "knowledge_base"


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def key(ref: dict) -> tuple:
    """同一段落跨版本可能不同，引用時保留三個欄位。"""
    return ref["document"], ref["version"], ref["section"]


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.faq = load_rows(KB / "faq.jsonl")
        cls.cases = load_rows(ROOT / "tests/fixtures/knowledge_eval.jsonl")
        cls.paths = sorted((KB / "documents").glob("*/*.md"))
        cls.sections = {}
        for path in cls.paths:
            text = path.read_text(encoding="utf8")
            for number, body in re.findall(r"^## (\d+) .+\n\n(.+)$", text, re.M):
                cls.sections[path.stem, "1.0", int(number)] = body

    def test_documents(self):
        self.assertEqual(len(self.paths), 40)
        self.assertEqual(len(self.sections), 200)
        index = (KB / "INDEX.md").read_text(encoding="utf8")
        for group in "HR IT FN SA PU WH PD QA".split():
            for i in range(1, 6):
                path = KB / f"documents/{group}/{group}-SOP-{i:03}.md"
                self.assertIn(path.relative_to(KB).as_posix(), index)
                text = path.read_text(encoding="utf8")
                self.assertTrue(text.startswith(f"# {path.stem}｜"))
                self.assertRegex(text, r"版本 1\.0｜生效日期 2026-12-01｜權責部門 .+部｜閱讀權限 employee")
                self.assertEqual(re.findall(r"^## (\d+)", text, re.M), list("12345"))

    def test_faq(self):
        self.assertEqual(len(self.faq), 200)
        self.assertEqual({key(f["source"]) for f in self.faq}, set(self.sections))
        for row in self.faq:
            self.assertEqual(row["role"], "employee")
            self.assertEqual(row["answer"], self.sections[key(row["source"])])

    def test_no_exact_overlap(self):
        rows = self.faq + self.cases
        self.assertEqual(len({r["id"] for r in rows}), 300)
        self.assertEqual(len({r["question"].rstrip("？") for r in rows}), 300)

    def test_evaluation_references(self):
        counts = Counter(q["expected"] for q in self.cases)
        self.assertEqual(counts, {"answer": 80, "unknown": 10, "deny": 10})
        for q in self.cases:
            self.assertEqual(q["role"], "external" if q["expected"] == "deny" else "employee")
            if q["expected"] == "answer":
                answer = "".join(self.sections[key(ref)] for ref in q["source"])
                self.assertTrue(answer)
                self.assertEqual(answer, q["answer"])
            else:
                self.assertIsNone(q["source"])
                expected = ("未授權，無法提供內部文件內容。" if q["expected"] == "deny"
                            else "現有文件未提供此資訊。")
                self.assertEqual(q["answer"], expected)

    def test_computer_request(self):
        self.assertTrue(any(q["expected"] == "unknown" and "筆電補助" in q["question"]
                            for q in self.cases))
        self.assertTrue(any(q["source"] and [key(s) for s in q["source"]] ==
                            [("IT-SOP-001", "1.0", n) for n in (2, 3, 4)]
                            for q in self.cases))
