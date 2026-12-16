"""一次性安裝。僅管理腳本可用管理員密碼，不在網頁程序執行。"""
import secrets
from pathlib import Path

import psycopg
from psycopg import sql

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parents[1] / "EnterpriseLocal"
TARGET = LOCAL / "em_report_reader.txt"


def main() -> None:
    """不可覆寫舊密碼或接管既有角色。資料庫結構和授權同交易完成。"""
    if TARGET.exists():
        raise SystemExit("已存在報表設定，不覆寫。")
    password = secrets.token_urlsafe(36)
    with psycopg.connect(host="127.0.0.1", port=5432, dbname="enterprise_ai",
                         user="postgres", connect_timeout=5,
                         password=(LOCAL / "admin.txt").read_text().strip()) as db:
        db.execute((HERE / "004_reports.sql").read_text(encoding="utf8"))
        db.execute("SET LOCAL ROLE enterprise_app")
        db.execute((HERE / "005_export.sql").read_text(encoding="utf8"))
        db.execute("RESET ROLE")
        db.execute(sql.SQL("ALTER ROLE em_report_reader PASSWORD {}")
                   .format(sql.Literal(password)))
        with TARGET.open("x", encoding="ascii") as file:
            file.write(password)
    print("已建立報表角色與四個唯讀檢視表。")


if __name__ == "__main__":
    main()
