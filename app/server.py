"""本機單人展示。從根目錄執行 python -m app.server。"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import psycopg

from app import chat, replenishment
from app.service import documents, query, workbook
from database.staff import connect

BASE = Path(__file__).resolve().parent
PORT = 8750
FILES = {"/chat.js": ("chat.js", "text/javascript"),
         "/chat.css": ("chat.css", "text/css"),
         "/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/ui.js": ("ui.js", "text/javascript")}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        host = self.headers.get("Host")
        if (host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
                or self.headers.get("Origin") != f"http://{host}"):
            return self.send_error(403)
        if self.path not in ("/api/chat", "/api/replenishment/confirm"):
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                return self.send_error(413)
            self.connection.settimeout(15)
            data = json.loads(self.rfile.read(length))
            if self.path == "/api/replenishment/confirm":
                if (not isinstance(data, dict) or set(data) != {"token", "confirmed"}
                        or data["confirmed"] is not True or not isinstance(data["token"], str)):
                    return self.send_error(400)
                try:
                    content = replenishment.confirm(data["token"])
                except LookupError:
                    return self.send_error(409)
                except Exception:
                    return self.send_error(503)
                return self.reply(content,
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  download=True)
            prompt = chat.messages(data)
        except PermissionError:
            return self.send_error(403)
        except (ValueError, RecursionError):
            return self.send_error(400)
        except OSError:
            return self.send_error(503)
        chat.stream(self, prompt)

    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return self.send_error(403)
        url = urlsplit(self.path)
        try:
            if url.path in FILES:
                name, mime = FILES[url.path]
                return self.reply((BASE / name).read_bytes(), mime + "; charset=utf-8")
            if url.path == "/api/replenishment/history":
                return self.json_response({"events": replenishment.history()})
            if url.path == "/api/model":
                return self.json_response({"ready": chat.available(), "name": chat.MODEL})
            if url.path == "/api/docs":
                return self.json_response({"docs": documents()})
            if url.path not in ("/api/dashboard", "/api/stock", "/stock.xlsx"):
                return self.send_error(404)
            with connect() as db:
                data = query(db, url.path != "/api/dashboard")
            if url.path == "/stock.xlsx":
                params = parse_qs(url.query)
                term = params.get("q", [""])[0].strip().lower()
                rows = [r for r in data["stock"] if term in r[1].lower()]
                if params.get("sort") == ["asc"]:
                    rows.reverse()
                return self.reply(workbook(rows),
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  download=True)
            return self.json_response(data)
        except (OSError, EOFError, psycopg.Error, UnicodeError):
            self.send_error(503, "Data unavailable")

    def json_response(self, data):
        self.reply(json.dumps(data, default=str).encode(), "application/json")

    def reply(self, content, mime, download=False):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="low-stock.xlsx"')
        self.end_headers()
        self.wfile.write(content)

    def log_request(self, code="-", size="-"):
        # 搜尋字詞不寫入日誌。
        self.log_message("%s %s", self.command, code)


if __name__ == "__main__":
    print(f"EnterpriseMind http://127.0.0.1:{PORT}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
