"""생산성 근거(사람이 재지 않는 숫자): 정답 그림을 찾기까지 '훑어봐야 하는 그림 수'.

사람이 시간을 재면 ① 답을 이미 아는 사람이 재고 ② 만든 사람이 재고 ③ 한 명뿐이라 믿기 어렵다.
그래서 시간 대신 훑어보는 그림 수를 센다.
- 직접 찾기(모름): 탐색기에서 폴더를 위에서부터 열며 이름순으로 훑을 때, 첫 정답까지 본 그림 수
- 직접 찾기(폴더를 앎): 정답이 든 폴더를 바로 열었을 때, 그 폴더 안에서 첫 정답까지 본 그림 수 (가장 유리한 경우)
- 검색: 결과 5장 중 첫 정답의 순위 (5장 안에 없으면 '실패')

사용 예:
    python browse_cost.py --eval ../results/eval_upscale_all_tpl_queries_v2.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics as st
from pathlib import PurePosixPath

from common import PROJECT, SOURCES, iter_sources


def natural(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def explorer_key(rel: str):
    # 탐색기처럼: 같은 높이에서는 폴더가 파일보다 먼저, 이름은 자연 정렬
    parts = PurePosixPath(rel).parts
    return [(0, natural(p)) for p in parts[:-1]] + [(1, natural(parts[-1]))]


def is_ans(p: str, ans: list[str]) -> bool:
    return any(p == a or (a.endswith("/") and p.startswith(a)) for a in ans)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(PROJECT / "eval" / "queries_v2.csv"))
    ap.add_argument("--eval", default=str(PROJECT / "results" / "eval_upscale_all_tpl_queries_v2.json"))
    ap.add_argument("--cond", default="D. 한국어 → 번역 → CLIP")
    a = ap.parse_args()
    files = sorted({r for _, r in iter_sources(list(SOURCES), clean=True)}, key=explorer_key)
    rows = [r for r in csv.DictReader(open(a.csv, encoding="utf-8-sig")) if r["확인"] == "확실"]
    det = {d["id"]: d for d in json.load(open(a.eval, encoding="utf-8"))[a.cond]["detail"]}
    out, blind, known, ranks = [], [], [], []
    for r in rows:
        ans = r["answers"].split(";")
        pos = next(i for i, f in enumerate(files, 1) if is_ans(f, ans))
        first = files[pos - 1]
        folder = str(PurePosixPath(first).parent)
        in_folder = [f for f in files if str(PurePosixPath(f).parent) == folder]
        kpos = in_folder.index(first) + 1
        top = det[r["id"]]["top"]
        rank = next((i for i, p in enumerate(top, 1) if is_ans(p, ans)), None)
        blind.append(pos); known.append(kpos)
        if rank: ranks.append(rank)
        out.append({"id": r["id"], "query": r["query_ko"], "직접_모름": pos, "직접_폴더앎": kpos,
                    "폴더크기": len(in_folder), "검색_순위": rank})
    n = len(rows)
    summ = {
        "전체 그림 수": len(files),
        "직접(모름) 평균/중앙값": [round(st.mean(blind)), round(st.median(blind))],
        "직접(폴더앎) 평균/중앙값": [round(st.mean(known), 1), round(st.median(known))],
        "검색 성공률(5장 안)": f"{len(ranks)}/{n} = {len(ranks)/n:.1%}",
        "검색 성공 시 평균 순위": round(st.mean(ranks), 2),
    }
    res = PROJECT / "results" / "browse_cost.json"
    res.write_text(json.dumps({"요약": summ, "검색어별": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in summ.items():
        print(f"{k}: {v}")
    print(f"→ {res}")


if __name__ == "__main__":
    main()
