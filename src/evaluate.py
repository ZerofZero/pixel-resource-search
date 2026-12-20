"""평가: 검색어+정답 CSV로 상위 5개 안에 정답이 있는 비율(Hit@5)과 상위 5개의 서로 다른 그룹 수를 잰다.
실험 ① 한국어 검색 3조건을 한 번에 비교한다.
    A. 한국어 → 영어 CLIP 텍스트 인코더
    B. 영어(번역) → 영어 CLIP
    C. 한국어 → 다국어 CLIP
    D. 한국어 → EXAONE 번역 → CLIP   (12/18 추가: 한국어가 가장 큰 병목이라 번역 단계를 붙여 봄)
    --template "pixel art of {}" : 영어 쪽 검색어(B, D)에 틀을 씌움

사용 예:
    python src/evaluate.py                      # 기본: 확대 인덱스, 확인 '확실'만
    python src/evaluate.py --index original     # 실험 ②
    python src/evaluate.py --all                # '확인필요' 포함
"""
from __future__ import annotations

import argparse
import csv
import json

from common import PROJECT, Encoder
from search import Index


def is_hit(path: str, answers: list[str]) -> bool:
    # 정답이 "폴더/"로 끝나면 그 폴더 안 아무 파일이나 정답
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in answers)


def run(index: Index, enc: Encoder, queries: list[str], rows: list[dict], k: int, group: bool):
    qv = enc.texts(queries)
    hits, ngroups, detail = 0, 0, []
    for q, v, r in zip(queries, qv, rows):
        res = index.search(v, k, group=group)
        ans = r["answers"].split(";")
        hit = any(is_hit(p, ans) for x in res for p in [x["path"], *x.get("dups", [])])
        hits += hit
        ngroups += len({x["group"] for x in res})
        detail.append({"id": r["id"], "query": q, "hit": hit, "top": [x["path"] for x in res]})
    n = len(rows)
    return hits / n, ngroups / n, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(PROJECT / "eval" / "queries_v2.csv"))
    ap.add_argument("--index", default="upscale")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--all", action="store_true", help="'확인필요' 검색어도 포함")
    ap.add_argument("--no-group", action="store_true")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--template", default="{}", help='영어 검색어 틀, 예: "pixel art of {}"')
    ap.add_argument("--no-translate", action="store_true", help="D 조건(Ollama 번역) 건너뛰기")
    ap.add_argument("--plus", action="store_true", help="E 확장(1순위 우선), F +배경 필터, G +색 보정 조건 추가 (12/20)")
    ap.add_argument("--name", action="store_true", help="N 이름만(탐색기 검색 기준선), I F+이름 점수 추가, 검색어를 '이름으로 찾을 수 있나'로 나눠 봄 (12/20)")
    a = ap.parse_args()

    rows = [r for r in csv.DictReader(open(a.csv, encoding="utf-8-sig")) if a.all or r["확인"] == "확실"]
    index = Index(a.index)
    clip_enc = Encoder("clip", fake=a.fake)
    conds = {
        "A. 한국어 → CLIP": (clip_enc, [r["query_ko"] for r in rows]),
        "B. 영어 → CLIP": (clip_enc, [a.template.format(r["query_en"]) for r in rows]),
    }
    if index.model == "b32":  # 다국어 모델은 B-32 공간 전용
        conds["C. 한국어 → 다국어 CLIP"] = (Encoder("multilingual", fake=a.fake), [r["query_ko"] for r in rows])
    if not a.no_translate:
        from translate import translate
        conds["D. 한국어 → 번역 → CLIP"] = (clip_enc, [a.template.format(t) for t in translate([r["query_ko"] for r in rows])])
    print(f"검색어 {len(rows)}개 · 인덱스 {a.index}({index.model}) · 묶기 {'끔' if a.no_group else '켬'} · 틀 {a.template!r}")
    print(f"{'조건':<22}Hit@{a.k}   평균 그룹 수")
    report = {}
    for name, (enc, qs) in conds.items():
        hit, ng, detail = run(index, enc, qs, rows, a.k, group=not a.no_group)
        print(f"{name:<22}{hit:6.1%}   {ng:.2f}")
        report[name] = {"hit": hit, "groups": ng, "detail": detail}
    tpl = "_tpl" if a.template != "{}" else ""
    from pathlib import Path
    gt = "" if Path(a.csv).stem == "queries_초안" else "_" + Path(a.csv).stem
    out = PROJECT / "results" / f"eval_{a.index}{tpl}{gt}{'_nogroup' if a.no_group else ''}.json"
    if a.plus:
        from retrieval import search_plus
        for name, color_on, bg_on in (("E. D + 확장(1순위 우선)", False, False), ("F. E + 배경 필터", False, True),
                                      ("G. F + 색 보정", True, True)):
            hits, ng, detail = 0, 0, []
            for r in rows:
                res, names, cols = search_plus(index, clip_enc, r["query_ko"], a.k, group=not a.no_group,
                                               color_on=color_on, bg_filter=bg_on, template=a.template)
                ans = r["answers"].split(";")
                hit = any(is_hit(p, ans) for x in res for p in [x["path"], *x.get("dups", [])])
                hits += hit
                ngroups = len({x["group"] for x in res}); ng += ngroups
                detail.append({"id": r["id"], "query": " | ".join(names) + (f" [색:{','.join(cols)}]" if cols else ""),
                               "hit": hit, "top": [x["path"] for x in res]})
            n = len(rows)
            print(f"{name:<22}{hits / n:6.1%}   {ng / n:.2f}")
            report[name] = {"hit": hits / n, "groups": ng / n, "detail": detail}
        out = out.with_name(out.stem + "_plus.json")
    if a.name:
        from retrieval import search_name_only, name_match
        from translate import translate
        prim = translate([r["query_ko"] for r in rows])
        # 정답 그림 중 하나라도 이름에 번역 단어가 들어 있으면 '이름으로 찾을 수 있는 검색어'
        named = {}
        for r, t in zip(rows, prim):
            ans = r["answers"].split(";")
            named[r["id"]] = any(is_hit(m["path"], ans) and name_match(m["path"], [t]) for m in index.meta)
        nn = sum(named.values())
        print(f"  └ 이름으로 찾을 수 있는 검색어 {nn}개 / 못 찾는 검색어 {len(rows) - nn}개")
        def show(name, det):
            h = [d["hit"] for d in det]
            a1 = [d["hit"] for d, r in zip(det, rows) if named[r["id"]]]
            a2 = [d["hit"] for d, r in zip(det, rows) if not named[r["id"]]]
            f = lambda x: f"{sum(x) / len(x):6.1%}" if x else "   -  "
            print(f"{name:<22}{f(h)}   이름O {f(a1)}  이름X {f(a2)}")
        for key in [k_ for k_ in report if k_[0] in "DF"]:
            show(key, report[key]["detail"])
        for name, fn in (("N. 이름만(탐색기식)", lambda r: search_name_only(index, r["query_ko"], a.k, group=not a.no_group)),
                         ("I. F + 이름 점수", lambda r: search_plus(index, clip_enc, r["query_ko"], a.k, group=not a.no_group,
                                                                color_on=False, bg_filter=True, template=a.template, name_on=True)),
                         ("K. I + 색 단어는 모양으로", lambda r: search_plus(index, clip_enc, r["query_ko"], a.k, group=not a.no_group,
                                                                color_on=False, bg_filter=True, template=a.template, name_on=True,
                                                                shape_first=True)),
                         ("M. I + 모양 이름 보조", lambda r: search_plus(index, clip_enc, r["query_ko"], a.k, group=not a.no_group,
                                                                color_on=False, bg_filter=True, template=a.template, name_on=True,
                                                                shape_mix=True)),
                         ("J. F + 이름 먼저(단계)", lambda r: search_plus(index, clip_enc, r["query_ko"], a.k, group=not a.no_group,
                                                                color_on=False, bg_filter=True, template=a.template, name_on=True,
                                                                name_bonus=1.0))):
            detail = []
            for r in rows:
                res, names, cols = fn(r)
                ans = r["answers"].split(";")
                hit = any(is_hit(p, ans) for x in res for p in [x["path"], *x.get("dups", [])])
                detail.append({"id": r["id"], "query": " | ".join(names), "hit": hit, "top": [x["path"] for x in res]})
            show(name, detail)
            report[name] = {"hit": sum(d["hit"] for d in detail) / len(rows), "detail": detail}
        report["_named"] = named
        out = out.with_name(out.stem + "_name.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"자세한 결과(틀린 검색어 확인용) → {out}")


if __name__ == "__main__":
    main()
