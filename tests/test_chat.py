"""使用隔離連接埠及模擬串流，無須載入模型。"""
import json
import unittest
from http.client import HTTPConnection
from threading import Thread
from unittest.mock import patch

from app import chat, server

QUESTION = {"doc": "IT-SOP-001", "question": "如何申請？", "previous": ""}


class ChatTests(unittest.TestCase):
    def test_only_selected(self):
        prompt = chat.messages(QUESTION)
        self.assertIn("IT-SOP-001", prompt[1]["content"])
        self.assertNotIn("WH-SOP-002", prompt[1]["content"])

    def test_invalid_fields(self):
        for change in ({"question": " "}, {"question": "字"*501},
                       {"previous": "字"*701}, {"role": "system"}):
            with self.assertRaises(ValueError):
                chat.messages(QUESTION | change)

    def test_missing_or_private(self):
        with self.assertRaises(PermissionError):
            chat.messages(QUESTION | {"doc": "../secret"})
        with patch("app.chat.documents", return_value=[]):
            with self.assertRaises(PermissionError):
                chat.messages(QUESTION)

    @patch("app.chat.api", side_effect=ConnectionRefusedError)
    def test_offline(self, api):
        self.assertFalse(chat.available())

    @patch("app.chat.HTTPConnection")
    def test_post(self, client):
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
            port = http.server_port
            local = f"http://127.0.0.1:{port}"

            def post(origin=local, body=QUESTION):
                conn = HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("POST", "/api/chat", json.dumps(body),
                                 {"Content-Type": "application/json", "Origin": origin})
                    res = conn.getresponse()
                    return res.status, res.read()
                finally:
                    conn.close()

            with patch.object(server, "PORT", port):
                Thread(target=http.serve_forever, daemon=True).start()
                try:
                    self.assertEqual(post("https://example.invalid")[0], 403)
                    self.assertEqual(post(body={})[0], 400)
                    self.assertEqual(post(body=QUESTION | {"doc": "X"})[0], 403)
                    with chat.SLOT:
                        self.assertEqual(post()[0], 429)
                    client.assert_not_called()
                    res = client.return_value.getresponse.return_value
                    res.status = 200
                    res.__iter__.return_value = [
                        b'{"message":{"content":"abc"}}', b'{"done":true}']
                    code, raw = post()
                    self.assertEqual(code, 200)
                    events = list(map(json.loads, raw.splitlines()))
                    self.assertEqual(events[0]["text"], "abc")
                    self.assertTrue(events[-1]["done"])
                    res.__iter__.return_value = []
                    self.assertIn("error", json.loads(post()[1]))
                    client.return_value.close.assert_called()
                finally:
                    http.shutdown()
