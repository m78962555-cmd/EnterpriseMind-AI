"""Windows 本機版入口。只啟動缺少的服務，確認資料可讀才開啟瀏覽器。"""
import json
import os
import socket
import subprocess
import sys
import time
import webbrowser
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import Callable

import psycopg

from app.server import PORT
from database.staff import connect

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT.parent / "EnterpriseLocal"
DATA = LOCAL / "data"
POSTGRES = ROOT.parent / "pgsql" / "bin" / "postgres.exe"
HOST = "127.0.0.1"
URL = f"http://{HOST}:{PORT}/"


def listening(port: int) -> bool:
    """有程式在使用連接埠時，不直接啟動第二份服務。"""
    try:
        with socket.create_connection((HOST, port), timeout=4):
            return True
    except ConnectionRefusedError:
        return False


def db_ready() -> bool:
    """用應用程式帳號確認目標資料庫確實可以查詢。"""
    try:
        with connect() as conn:
            return conn.execute("SELECT 1").fetchone() == (1,)
    except psycopg.OperationalError:
        return False


def dashboard_ready() -> bool:
    """直接向本機查詢，避免代理或重新導向將測試帶到其他網站。"""
    http = HTTPConnection(HOST, PORT, timeout=3)
    try:
        http.request("GET", "/api/dashboard")
        response = http.getresponse()
        if response.status != 200:
            return False
        result = json.loads(response.read(2_000_000))
        return isinstance(result, dict) and result.keys() >= {"orders", "stock", "people"}
    except (OSError, HTTPException, ValueError):
        return False
    finally:
        http.close()


def ensure(port: int, check: Callable[[], bool], start: Callable[[], subprocess.Popen],
           error: str, timeout: float = 25) -> None:
    """等待服務完成初始化。已在執行的服務只檢查，不強制關閉。"""
    process = None if listening(port) else start()
    deadline = time.monotonic() + timeout
    while True:
        if check():
            return
        if time.monotonic() >= deadline or (process and process.poll() is not None):
            raise RuntimeError(error)
        time.sleep(0.5)


def start_database() -> subprocess.Popen:
    """只使用原有資料目錄。先查服務狀態，再由 PostgreSQL 自行判定舊鎖。"""
    if not POSTGRES.is_file() or not (DATA / "PG_VERSION").is_file():
        raise RuntimeError("請依 README.md 確認 pgsql 及 EnterpriseLocal/data 位置。")
    if (DATA / "postmaster.pid").exists():
        # 只有 pg_ctl 明確回報服務已停止才嘗試啟動，絕不自行刪除鎖定檔。
        ctl = POSTGRES.with_name("pg_ctl.exe")
        try:
            status = subprocess.run(
                [ctl, "-D", DATA, "status"], capture_output=True, timeout=8
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("無法確認資料庫鎖定狀態，請檢查資料庫日誌。") from exc
        if status.returncode != 3:
            raise RuntimeError("資料庫鎖定中或狀態不明，請稍後重試，勿刪除鎖定檔。")
        print("確認資料庫已停止，交由 PostgreSQL 檢查舊鎖並啟動。", flush=True)
    return subprocess.Popen([POSTGRES, "-D", DATA], cwd=LOCAL,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def start_server() -> subprocess.Popen:
    """後端獨立執行，啟動視窗關閉後仍可查詢。"""
    return subprocess.Popen([sys.executable, "-m", "app.server"], cwd=ROOT,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


def launch() -> None:
    """依照資料庫、後端、瀏覽器的順序啟動。"""
    secret = Path(os.environ.get("ENTERPRISE_PASSWORD_FILE", LOCAL / "enterprise_app.txt"))
    if not secret.is_file():
        raise RuntimeError("請依 README.md 設定 enterprise_app.txt 或 ENTERPRISE_PASSWORD_FILE。")
    print("1/3 檢查 PostgreSQL…", flush=True)
    ensure(5432, db_ready, start_database,
           "請檢查 5432 連接埠、帳號設定及 EnterpriseLocal/data/log。")
    print("2/3 確認營運總覽可以讀取資料…", flush=True)
    ensure(PORT, dashboard_ready, start_server,
           f"請檢查 {PORT} 連接埠與後端視窗的錯誤訊息。")
    print(f"3/3 開啟 {URL}", flush=True)
    if not webbrowser.open(URL):
        raise RuntimeError(f"服務已就緒，請手動開啟 {URL}")


if __name__ == "__main__":
    try:
        launch()
    except (OSError, RuntimeError) as exc:
        print(exc)
        sys.exit(1)
