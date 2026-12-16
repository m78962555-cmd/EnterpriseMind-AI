"""在隔離的測試程序中模擬人員按下確認，不改動庫存。"""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.client import HTTPConnection
from io import BytesIO
from threading import Thread
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from app import replenishment as flow, reports, server


class ExportTests(unittest.TestCase):
    def setUp(self):
        flow.TASKS.clear()
        flow.EVENTS.clear()

    def rows(self, raw):
        with ZipFile(BytesIO(raw)) as book:
            self.assertIsNone(book.testzip())
            return ET.fromstring(book.read("xl/worksheets/sheet1.xml")).findall(".//{*}row")

    def test_data(self):
        task = flow.preview()
        self.assertEqual((len(task["rows"]), task["gap"]), (20, 732))
        self.assertTrue(all(r[3] < r[4] for r in task["rows"]))
        self.assertIsNone(flow.TASKS[task["token"]].content)
        rows = self.rows(flow.confirm(task["token"]))
        self.assertEqual(len(rows), 21)
        for xml, item in zip(rows[1:], task["rows"], strict=True):
            values = [cell.findtext("{*}v") for cell in xml]
            self.assertEqual(list(map(int, values[3:6])), list(item[3:]))
            self.assertEqual(int(values[6]), (date.fromisoformat(task["date"])
                                              - date(1899, 12, 30)).days)
        self.assertNotIn(task["token"], json.dumps(flow.history()))

    @patch("app.replenishment.snapshot", return_value=(date.today(), ()))
    def test_empty(self, snapshot):
        self.assertEqual(len(self.rows(flow.confirm(flow.preview()["token"]))), 1)

    @patch("app.replenishment.service.workbook")
    def test_changed(self, create):
        task = flow.preview()
        with patch("app.replenishment.snapshot", return_value=(date.today(), ())):
            with self.assertRaises(LookupError):
                flow.confirm(task["token"])
        create.assert_not_called()
        self.assertEqual(flow.history()[0]["state"], "資料已變動")

    def test_expired(self):
        task = flow.preview()
        flow.TASKS[task["token"]].expires = 0
        with self.assertRaises(LookupError):
            flow.confirm(task["token"])

    @patch("app.replenishment.service.workbook", return_value=b"test")
    def test_duplicate(self, create):
        token = flow.preview()["token"]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(flow.confirm, [token]*2)), [b"test"]*2)
        create.assert_called_once()

    def test_failure(self):
        token = flow.preview()["token"]
        with patch("app.replenishment.service.workbook", side_effect=OSError):
            with self.assertRaises(OSError):
                flow.confirm(token)
        self.assertIsNone(flow.TASKS[token].content)
        self.assertEqual(flow.history()[0]["state"], "產生失敗")

    @patch("app.reports.choose", return_value=("stock", 11))
    def test_request(self, choose):
        self.assertEqual(reports.answer("下載低庫存 Excel", preview=True)[0], "補貨清單預覽")
        self.assertEqual(reports.answer("修改低庫存並下載 Excel", preview=True)[0],
                         reports.REFUSE)
        choose.assert_called_once()

    def test_confirmation(self):
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
            port = http.server_port
            local = f"http://127.0.0.1:{port}"
            token = flow.preview()["token"]

            def post(body, origin=local):
                with_client = HTTPConnection("127.0.0.1", port, timeout=6)
                try:
                    with_client.request("POST", "/api/replenishment/confirm",
                                        json.dumps(body), {"Origin": origin,
                                        "Content-Type": "application/json"})
                    res = with_client.getresponse()
                    return res.status, res.read()
                finally:
                    with_client.close()

            with patch.object(server, "PORT", port):
                Thread(target=http.serve_forever, daemon=True).start()
                try:
                    valid = {"token": token, "confirmed": True}
                    self.assertEqual(post(valid, "https://example.invalid")[0], 403)
                    self.assertEqual(post(valid | {"confirmed": False})[0], 400)
                    self.assertEqual(post(valid | {"rows": []})[0], 400)
                    self.assertEqual(post(valid | {"token": "unknown"})[0], 409)
                    self.assertIsNone(flow.TASKS[token].content)
                    code, raw = post(valid)
                    self.assertEqual(code, 200)
                    self.assertEqual(len(self.rows(raw)), 21)
                finally:
                    http.shutdown()
