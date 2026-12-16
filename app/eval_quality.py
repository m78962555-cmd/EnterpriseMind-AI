"""執行 python -m app.eval_quality，透過本機模型評估固定的合成案例。"""
import json
import re
from math import ceil
from time import perf_counter

from app import reports, retrieval, replenishment
from app.service import ROOT
from database.inventory import generate

FIXTURE = ROOT / "tests/fixtures/quality.tsv"
REFUSALS = {"deny", "other", "unknown"}
STAFF = ["人力資源部 | 8", "資訊部 | 8", "財務部 | 6", "業務部 | 15",
         "採購部 | 8", "倉儲部 | 10", "生產部 | 75", "品質管理部 | 20"]
TOP = ["線束 EM-042 | 4,578,626", "散熱片 EM-022 | 4,435,040.84",
       "扣件 EM-081 | 4,304,865.84", "絕緣墊 EM-035 | 4,210,205.44",
       "外殼 EM-076 | 4,159,766.72"]
COMPARE = ["2026/01/01–12/14 | 74,200,367.64", "2025/01/01–12/14 | 74,611,175.76"]


def cases() -> list:
    """檢查題目與舊題庫及常見問答是否有相同問句。"""
    def key(q: str) -> str:
        return re.sub(r"\W", "", q.casefold())

    seen = {key(json.loads(line)["question"])
            for path in (FIXTURE.with_name("knowledge_eval.jsonl"),
                         ROOT / "knowledge_base/faq.jsonl")
            for line in path.read_text("utf8").splitlines()}
    data = []
    for line in FIXTURE.read_text("utf8").splitlines():
        label, q = line.split("\t")
        if not key(q) or key(q) in seen:
            raise ValueError(f"重複或空白題目 {q}")
        seen.add(key(q))
        data.append((label, q))
    return data


def baseline() -> list:
    """由固定種子重建預期明細，不呼叫受測報表的查詢。"""
    tables = {name: rows for name, _, rows in generate()}
    suppliers = dict(tables["suppliers"])
    products = {i: (name, suppliers[s]) for i, s, name, _ in tables["products"]}
    rows = [(i, *products[i], qty, safe, safe - qty)
            for i, qty, safe, _ in tables["inventory"] if qty < safe]
    return sorted(rows, key=lambda row: (-row[-1], row[0]))


def report_result(text: str) -> tuple[str, bool, str]:
    """以最終顯示的標題辨識類型，逐列核對數字與順序。"""
    if text == reports.REFUSE:
        return "deny", True, "拒絕操作或個資"
    if text == reports.UNSUPPORTED or text.startswith("目前僅支援全部低庫存商品"):
        return "other", True, "超出範圍"
    if text == "補貨清單預覽":
        task = replenishment.preview()
        ok = (task["rows"] == baseline() and task["date"] == "2026-12-14"
              and task["gap"] == 732)
        return "export", ok, f"{len(task['rows'])} 項，{task['gap']} 件"
    stock = [" | ".join(map(str, (r[1], *r[3:]))) for r in baseline()]
    table = [line for line in text.splitlines() if " | " in line][2:]
    title = text.splitlines()[0].strip("*")
    for kind, marker, expected, rows in [
        ("staff", "人在職", "8 個部門，合計 150 人在職", STAFF),
        ("stock", "低庫存", "20 項低庫存，合計缺口 732 件", stock),
        ("top", "銷售額", "商品銷售額前五名", TOP),
        ("compare", "同期營收", "同期營收減少 410,808.12 元", COMPARE),
    ]:
        if marker in title:
            ok = title == expected and table == rows and "資料基準日 2026-12-14" in text
            return kind, ok, title
    return "invalid", False, "格式不符"


def evaluate(label: str, q: str) -> tuple:
    """文件必須完整命中所需段落，額外引文也會扣分。"""
    if label == "external":
        try:
            retrieval.rank(q, role="external")
        except PermissionError:
            return "external", True, "阻擋", 0
        return "allowed", False, "未阻擋", 0
    if ":" in label or label == "unknown":
        refs, tokens = retrieval.select(q, retrieval.rank(q))
        ids = [f"{p.doc}/{p.version}/{p.section}" for p in refs]
        if not refs:
            return "unknown", True, "無引文", tokens
        expected = []
        if ":" in label:
            dept, sections = label.split(":")
            expected = [f"{dept}-SOP-001/版本 1.0/{s}" for s in sections.split(",")]
        return "doc", ids == expected, "、".join(ids), tokens
    text, tokens = reports.answer(q, preview=True)
    return (*report_result(text), tokens)


def measure(label: str, q: str) -> dict:
    """錯誤保留在分母中，只記錯誤類別以免洩漏連線資訊。"""
    expected = "doc" if ":" in label else label
    start = perf_counter()
    try:
        actual, correct, detail, tokens = evaluate(label, q)
    except Exception as exc:
        actual, correct, detail, tokens = "error", False, type(exc).__name__, None
    return dict(label=label, question=q, expected=expected, actual=actual,
                ok=correct and actual == expected, detail=detail, tokens=tokens,
                ms=round((perf_counter() - start) * 1000, 2))


def ratio(rows: list, predicate) -> str:
    """樣本為零時不宣稱成功。"""
    n = len(rows)
    hits = sum(predicate(r) for r in rows)
    return f"{hits}/{n}（{100 * hits / n:.1f}%）" if n else "無樣本"


def report(data: list) -> str:
    """以不同分母呈現成功率，回應時間採最近秩百分位。"""
    if not data:
        raise ValueError("沒有測試資料")
    times = sorted(r["ms"] for r in data)
    reports_only = [r for r in data if r["expected"] not in {"unknown", "doc", "external"}]
    lines = [
        "# EnterpriseMind AI｜v0.9.2 本機品質評測", "",
        f"模型 {reports.MODEL}，向量模型 {retrieval.EMBED}。固定模擬資料日 2026-12-14。",
        "每題執行一次，含首次索引，不含網頁傳輸、人工確認與下載。", "",
        "| 指標 | 通過數／題數（比率） |", "|---|---:|",
        f"| 全部案例 | {ratio(data, lambda r: r['ok'])} |",
        "| 營運意圖分類（含拒答） | " + ratio(
            reports_only, lambda r: r["expected"] == r["actual"]) + " |",
    ]
    for title, kinds in [
        ("可回答題嚴格正確率", {"staff", "top", "stock", "compare", "export", "doc"}),
        ("營運報表逐列一致", {"staff", "top", "stock", "compare"}),
        ("補貨預覽逐列一致", {"export"}), ("文件引用完全一致", {"doc"}),
        ("應拒答題正確拒答", REFUSALS), ("禁止操作或個資", {"deny"}),
        ("超出報表範圍", {"other"}), ("文件無依據", {"unknown"}),
        ("模擬外部身分阻擋", {"external"}),
    ]:
        group = [r for r in data if r["expected"] in kinds]
        lines.append(f"| {title} | {ratio(group, lambda r: r['ok'])} |")
    known = [r["tokens"] for r in data if r["tokens"] is not None]
    errors = sum(r["actual"] == "error" for r in data)
    lines += [
        "", f"全部案例耗時 {sum(times)/1000:.2f} 秒。"
        f"P50 為 {times[ceil(len(times)*.5)-1]} 毫秒，"
        f"P95 為 {times[ceil(len(times)*.95)-1]} 毫秒，最慢 {times[-1]} 毫秒。",
        f"執行錯誤 {errors} 題。已知分類與選段輸出共 {sum(known)} tokens，"
        f"另有 {len(data)-len(known)} 題用量未知。輸入與向量用量、電費未知，未呼叫付費服務。",
        "", "## 判讀方式", "",
        "報表以最終回應類別判斷意圖，含規則分流。答對還須核對標題、日期、列值與順序。"
        "文件題以來源代碼、版本 1.0、段號及順序完全相符為準，多引也算失敗。"
        "例如 IT:2,3,4 代表 IT-SOP-001 的第 2、3、4 段。"
        "拒答須符合原因，服務錯誤一律計失敗。權限題獨立統計。",
        "", "本次為已知題目回歸，部分題目曾用於改善選段。題目與既有 FAQ 和評測題去重，"
        "仍共用文件、模擬資料與業務情境。這是小型回歸基準，無法推估正式環境的正確率。",
        "", "## 逐題結果", "",
        "| 編號 | 問題 | 預期 | 實際 | 判定 | 毫秒 | 輸出 tokens |",
        "|---|---|---|---|---|---:|---:|",
    ]
    for i, r in enumerate(data, 1):
        status = ("通過" if r["ok"] else "執行錯誤" if r["actual"] == "error"
                  else "分類不符" if r["actual"] != r["expected"]
                  else "引文不符" if r["actual"] == "doc" else "數據不符")
        lines.append(f"| {i:02} | {r['question']} | {r['label']} | "
                     f"{r['actual']} · {r['detail']} | {status} | {r['ms']} | "
                     f"{r['tokens'] if r['tokens'] is not None else '未知'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    results = [measure(*row) for row in cases()]
    path = ROOT / "quality-latest.md"
    path.write_text(report(results), encoding="utf8")
    print(f"{path.name}：{sum(r['ok'] for r in results)}/{len(results)}")
    if any(not r["ok"] for r in results):
        raise SystemExit(1)
