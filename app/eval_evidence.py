"""獨立執行選段實驗，題庫標籤只用於事後計分。"""
import json
import re
from time import perf_counter

from app import retrieval
from app.eval_quality import cases, FIXTURE
from app.service import ROOT


def questions(*, topics: bool = False) -> list:
    """排除與已知評測題或常見問題完全重複的問句。"""
    def normalize(q: str) -> str:
        return re.sub(r"\W", "", q.casefold())

    seen = {normalize(q) for _, q in cases()}
    for path in [ROOT / "knowledge_base/faq.jsonl", FIXTURE.with_name("knowledge_eval.jsonl")]:
        seen.update(normalize(json.loads(s)["question"]) for s in path.read_text("utf8").splitlines())
    rows = []
    if topics:
        seen.update(normalize(q) for q, _ in questions())
    filename = "topics.tsv" if topics else "evidence.tsv"
    for line in FIXTURE.with_name(filename).read_text("utf8").splitlines():
        label, question = line.split("\t")
        if not normalize(question) or normalize(question) in seen:
            raise ValueError("問題重複或空白")
        seen.add(normalize(question))
        target = []
        if topics and label != "unknown":
            for code in label.split(","):
                name, section = code.split(":")
                target.append(f"{name.replace('-', '-SOP-')}/1.0/{int(section)}")
        elif label != "unknown":
            name, sections = label.split(":")
            doc = name.replace("-", "-SOP-")
            target = [f"{doc}/1.0/{int(s)}" for s in sections.split(",")]
        rows.append((question, target))
    return rows


def run(*, topics: bool = False) -> list:
    """評測與線上查詢共用排序及選段，服務錯誤不可當作拒答。"""
    results = []
    for question, target in questions(topics=topics):
        start = perf_counter()
        refs, tokens = retrieval.select(question, retrieval.rank(question))
        actual = [f"{p.doc}/{p.version.removeprefix('版本 ')}/{p.section}" for p in refs]
        results.append(dict(question=question, target=target, actual=actual,
                            tokens=tokens, ms=round((perf_counter()-start)*1000, 2)))
    return results


def compare(old: list, new: list, *, topics: bool = False) -> str:
    """只比較同題同標準的完整兩輪，保留退步案例與拒答。"""
    keys = questions(topics=topics)
    for data in (old, new):
        if [(r["question"], r["target"]) for r in data] != keys:
            raise ValueError("題目或標準不同，不能直接比較")

    def score(rows: list, group) -> str:
        subset = [r for r in rows if group(len(r["target"]))]
        hits = sum(r["actual"] == r["target"] for r in subset)
        return f"{hits}/{len(subset)}（{hits/len(subset):.1%}）"

    def usage(data: list) -> str:
        seconds = sum(r["ms"] for r in data) / 1000
        tokens = [r["tokens"] for r in data]
        count = "未知" if None in tokens else str(sum(tokens))
        return f"{seconds:.2f} 秒，輸出 {count} tokens"

    revision = "df9d1fc" if topics else "5e04aa1"
    lines = [
        "# 文件選段比較｜EnterpriseMind AI", "",
        f"基準版本為 {revision}。相同問題依序送到本機 qwen3-embedding:0.6b 和 qwen3.5:4b。"
        "以文件、版本 1.0、段落和順序完全相符計分。兩輪各跑一次，包含首題索引時間。", "",
        "| 類型 | 基準 | 本次 |", "|---|---:|---:|",
    ]
    for title, group in [("單段", lambda n: n == 1), ("多段", lambda n: n > 1),
                         ("有答案合計", lambda n: n > 0), ("應拒答", lambda n: n == 0),
                         ("全題", lambda n: True)]:
        lines.append(f"| {title} | {score(old, group)} | {score(new, group)} |")
    lines += ["", f"基準耗時 {usage(old)}。本次耗時 {usage(new)}。",
              "無付費 API。輸入與向量用量、電費未知。延遲受模型載入與快取影響。",
              "", "題目由同一開發者依模擬文件撰寫，樣本小。拒答以空引文判定。"
              "下表依序列出文件編號、版本、段落。", "",
              "| 題號 | 問句 | 標準 | 基準引用 | 本次引用 | 判定 |",
              "|---|---|---|---|---|---|"]
    for i, (a, b) in enumerate(zip(old, new, strict=True), 1):
        before = a["actual"] == a["target"]
        after = b["actual"] == b["target"]
        state = ("通過" if before else "改善") if after else ("退步" if before else "仍未通過")
        refs = ["、".join(ids) or "拒答" for ids in (a["target"], a["actual"], b["actual"])]
        lines.append(f"| {i} | {a['question']} | " + " | ".join(refs) + f" | {state} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--topics", action="store_true", help="比較跨部門問題")
    topics = parser.parse_args().topics
    name = "topics" if topics else "evidence"
    baseline = FIXTURE.with_name(f"{name}_baseline.json")
    data = run(topics=topics)
    body = compare(json.loads(baseline.read_text("utf8")), data, topics=topics)
    (ROOT / f"{name}-latest.md").write_text(body, encoding="utf8")
    print(body.split("下表")[0])
    if any(r["actual"] != r["target"] for r in data):
        raise SystemExit(1)
