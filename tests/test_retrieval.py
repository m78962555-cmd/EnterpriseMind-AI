"""檢索測試不需要啟動模型。"""
import unittest
from unittest.mock import patch

from app import chat, retrieval as r


class RetrievalTests(unittest.TestCase):
    def test_index_scope(self):
        parts = [p for text in r.documents() for p in r.split(text)]
        self.assertEqual(len(parts), 200)
        self.assertEqual(len({(p.doc, p.section) for p in parts}), 200)
        self.assertFalse(r.split(r.documents()[0].replace("employee", "manager")))

    @patch("app.retrieval.documents")
    def test_denied_before_loading(self, docs):
        with self.assertRaises(PermissionError):
            r.rank("任意問題", "external")
        docs.assert_not_called()

    def test_auto_route(self):
        self.assertEqual(chat.messages({"doc": "auto", "question": "申請", "previous": ""}), "申請")

    @patch("app.retrieval.api")
    def test_bad_vector(self, api):
        api.return_value = {"embeddings": [[0]*1024]}
        with self.assertRaises(ValueError):
            r.vectors(["測試"])

    @patch("app.retrieval.api")
    def test_references(self, api):
        parts = r.split(r.documents()[0])
        for content in ('{"ids":[0]}', '{"ids":[99]}', '{"ids":[true]}'):
            api.return_value = {"message": {"content": content}}
            with self.assertRaises(ValueError):
                r.select("測試", parts)
        api.return_value = {"message": {"content": '{"ids":[2,2]}'}}
        self.assertEqual(r.select("測試", parts)[0], [parts[1]])

    @patch("app.retrieval.api")
    def test_abstain(self, api):
        api.return_value = {"message": {"content": '{"ids":[]}'}}
        self.assertEqual(r.select("測試", r.split(r.documents()[0]))[0], [])
