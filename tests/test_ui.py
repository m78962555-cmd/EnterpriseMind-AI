import unittest
from io import BytesIO
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from unittest.mock import patch
from threading import Thread
from urllib.request import urlopen
from urllib.error import HTTPError

from app import server
from app.service import documents, query, workbook
from database.staff import connect


def rows(content):
    with ZipFile(BytesIO(content)) as book:
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        return sheet.findall(".//{*}row")


class UiTests(unittest.TestCase):
    def test_read_only(self):
        with connect() as db:
            data = query(db)
            self.assertEqual(db.execute("show transaction_read_only").fetchone()[0], "on")
            self.assertEqual(len(data["people"]), 8)
            self.assertEqual(sum(x[1] for x in data["people"]), 150)
            self.assertEqual(data["orders"], 3000)
            self.assertEqual(sum(x[5] for x in data["stock"]), 732)

    def test_docs(self):
        self.assertEqual(len(documents()), 40)
        self.assertTrue(all("閱讀權限 employee" in doc for doc in documents()))

    def test_empty_excel(self):
        sheet = rows(workbook([]))
        self.assertEqual(len(sheet), 1)
        self.assertEqual(len(sheet[0]), 7)

    def test_download_and_offline(self):
        # 使用獨立測試埠，故障模擬不會關閉使用者的 PostgreSQL。
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
            port = http.server_port
            with patch.object(server, "PORT", port):
                Thread(target=http.serve_forever, daemon=True).start()
                base = f"http://127.0.0.1:{port}"
                try:
                    with urlopen(base + "/stock.xlsx?q=EM-001") as response:
                        sheet = rows(response.read())
                        self.assertEqual(len(sheet), 2)
                        self.assertEqual(sheet[1][5][0].text, "115")
                    with patch.object(server, "connect", side_effect=OSError):
                        with self.assertRaises(HTTPError) as error:
                            urlopen(base + "/api/dashboard")
                        self.assertEqual(error.exception.code, 503)
                        with urlopen(base + "/api/docs") as response:
                            self.assertEqual(response.status, 200)
                finally:
                    http.shutdown()
