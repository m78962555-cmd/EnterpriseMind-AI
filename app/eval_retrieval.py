"""在測試端核對來源，檢索器僅接收題目與模擬角色。"""
import json
from collections import Counter
from time import monotonic

from app.retrieval import rank, select
from app.service import ROOT


def main() -> None:
    """分開計算候選命中、最終引用、無答案和未授權拒絕。"""
    stats = Counter()
    start = monotonic()
    path = ROOT / "tests/fixtures/knowledge_eval.jsonl"
    for n, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
        row = json.loads(line)
        try:
            parts = rank(row["question"], row["role"])
        except PermissionError:
            stats["deny"] += row["expected"] == "deny"
            continue
        refs, tokens = select(row["question"], parts)
        stats["tokens"] += tokens or 0
        if row["expected"] == "unknown":
            stats["unknown"] += not refs
        elif row["expected"] == "answer":
            # 完整流程可能有多段，候選命中必須涵蓋所有必要來源。
            expected = [(src["document"], src["section"], "版本 " + src["version"])
                        for src in row["source"]]
            candidates = {(p.doc, p.section, p.version) for p in parts}
            actual = [(p.doc, p.section, p.version) for p in refs]
            found = set(expected) <= candidates
            cited = set(expected) <= set(actual)
            if not cited:
                print("未命中", row["id"], expected, "候選含正解", found, flush=True)
            stats["top10"] += found
            stats["cited"] += cited
            stats["exact"] += actual == expected
        if n % 20 == 0:
            print(n, stats, flush=True)
    print(stats, round(monotonic()-start, 2))


if __name__ == "__main__":
    main()
