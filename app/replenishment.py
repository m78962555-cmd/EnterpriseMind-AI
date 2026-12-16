"""補貨 Excel 的預覽、確認與重複請求處理。僅限本機單人展示。"""
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import date, datetime
import secrets
from threading import Lock
from time import monotonic

from app import reports, service

LOCK = Lock()
TTL = 600
EVENTS = deque(maxlen=100)


@dataclass
class Task:
    day: date
    rows: tuple
    expires: float
    content: bytes | None = None


TASKS: OrderedDict[str, Task] = OrderedDict()


def snapshot() -> tuple[date, tuple]:
    """同一次查詢取得日期和所有列，混合日期或資料不足時停止。"""
    with reports.connect() as db:
        rows = db.execute("""SELECT * FROM em_reports.replenishment
                             ORDER BY shortage DESC, product_id LIMIT 101""").fetchall()
    if not rows or len(rows) > 100 or not rows[0][0] or rows[0][0] != rows[0][1]:
        raise ValueError("快照不完整、日期不一致或超過 100 項")
    day = rows[0][0]
    items = tuple(r[2:] for r in rows if r[2] is not None)
    if any(r[6] != day or r[4] - r[3] != r[5] or r[5] <= 0 for r in items):
        raise ValueError("缺口資料不一致")
    return day, items


def record(token: str, task: Task, state: str) -> None:
    """只記錄短編號與統計，不保存提問或可用來確認的完整憑證。"""
    EVENTS.appendleft({"id": token[:8], "time": datetime.now().isoformat(timespec="seconds"),
                       "state": state, "count": len(task.rows),
                       "gap": sum(r[5] for r in task.rows), "date": str(task.day)})


def history() -> list:
    with LOCK:
        return list(EVENTS)


def preview() -> dict:
    """先保留伺服器端快照，不在預覽步驟建立試算表。"""
    day, rows = snapshot()
    token = secrets.token_hex(20)
    with LOCK:
        if len(TASKS) >= 64:
            TASKS.popitem(last=False)
        task = Task(day, rows, monotonic()+TTL)
        TASKS[token] = task
        record(token, task, "已預覽")
    return {"token": token, "date": str(day), "rows": [r[:6] for r in rows],
            "gap": sum(r[5] for r in rows)}


def confirm(token: str) -> bytes:
    """只接受預覽編號。鎖內比對所有欄位，同一任務只產生一個檔案。"""
    with LOCK:
        task = TASKS.get(token)
        if not task or monotonic() >= task.expires:
            if task:
                record(token, task, "已逾時")
                del TASKS[token]
            raise LookupError
        if task.content is not None:
            record(token, task, "重取原檔")
            return task.content
        try:
            if snapshot() != (task.day, task.rows):
                record(token, task, "資料已變動")
                del TASKS[token]
                raise LookupError
            task.content = service.workbook(list(task.rows))
        except LookupError:
            raise
        except Exception:
            record(token, task, "產生失敗")
            raise
        record(token, task, "已產生")
        return task.content
