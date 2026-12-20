"""추가 검증: 직접 써 보며 찾은 약점(포괄 단어, 색+물체) 검색어 12개로 '상위 5개 중 맞는 개수'(정밀도)를 비교.

포괄 단어는 정답이 수십~수백 개라 정답 목록을 다 만들 수 없다. 대신 각 방식의 상위 5개만 모아(풀링)
사람이 맞다/아니다만 판정한다.

사용 예:
    python extra_pool.py                 → results/_extra/pool_x01.png … (번호 붙은 그림) + pool.json
    python extra_pool.py --judge         → judgments.json의 판정으로 방식별 정밀도 계산
판정 형식(eval/extra_judgments.json): {"x01": [틀린 번호들], ...}
"""
from __future__ import annotations

import argparse
import csv
import glob
import json

from PIL import Image, ImageDraw, ImageFont

import common
from common import PROJECT, Encoder, load_rgba, representative, resolve
from search import Index

CONDS = {"D. 번역": dict(expand_on=False, color_on=False, bg_filter=False),
         "E. +확장": dict(expand_on=True, color_on=False, bg_filter=False),
         "F. +배경 필터": dict(expand_on=True, color_on=False, bg_filter=True),
         "G. +색 보정": dict(expand_on=True, color_on=True, bg_filter=True),
         "H. 모양 우선(색 단어 빼고)": dict(expand_on=True, color_on=False, bg_filter=True, shape_first=True),
         "N. 이름만(탐색기식)": "name_only",
         "I. F + 이름 점수": dict(expand_on=True, color_on=False, bg_filter=True, name_on=True),
         "J. F + 이름 먼저(단계)": dict(expand_on=True, color_on=False, bg_filter=True, name_on=True, name_bonus=1.0)}
OUT = PROJECT / "results" / "_extra"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="final_base")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--add", action="store_true", help="기존 pool.json 번호는 그대로 두고, 새 조건이 낸 새 그림만 이어 번호로 그림")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(PROJECT / "eval" / "queries_extra.csv", encoding="utf-8-sig")))
    OUT.mkdir(parents=True, exist_ok=True)
    if a.judge:
        pool = json.loads((OUT / "pool.json").read_text(encoding="utf-8"))
        jd = json.loads((PROJECT / "eval" / "extra_judgments.json").read_text(encoding="utf-8"))
        wrong, unsure = jd["wrong"], jd.get("unsure", {})
        res = {c: {"포괄": [], "색+물체": []} for c in CONDS}
        print(f"{'조건':<14}{'포괄 P@5':>10}{'색+물체 P@5':>12}{'전체':>8}")
        for c in CONDS:
            for r in rows:
                q = pool[r["id"]]
                bad = set(wrong.get(r["id"], []))
                ids = [q["numbers"][path] for path in q["by_cond"][c] if q["numbers"][path] not in unsure.get(r["id"], [])]
                n_unsure = len(q["by_cond"][c]) - len(ids)
                p = sum(1 for i in ids if i not in bad) / max(1, 5 - n_unsure)  # 5개를 못 채우면(이름만 검색) 빈칸은 틀림으로
                res[c][r["종류"]].append(p)
            f, k = res[c]["포괄"], res[c]["색+물체"]
            print(f"{c:<14}{sum(f) / len(f):>10.0%}{sum(k) / len(k):>12.0%}{(sum(f) + sum(k)) / (len(f) + len(k)):>8.0%}")
        (OUT / "precision.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    from retrieval import search_plus
    common.STRIP_MODE = "bright"
    index, enc = Index(a.index), Encoder("clip")
    fonts = glob.glob("C:/Windows/Fonts/malgun.ttf") + glob.glob("/usr/share/fonts/**/*CJK*", recursive=True)
    fb = ImageFont.truetype(fonts[0], 22) if fonts else None
    fs = ImageFont.truetype(fonts[0], 14) if fonts else None
    old = json.loads((OUT / "pool.json").read_text(encoding="utf-8")) if a.add else {}
    pool = {}
    for r in rows:
        by, names_all = {}, None
        for c, kw in CONDS.items():
            if kw == "name_only":
                from retrieval import search_name_only
                res, names, cols = search_name_only(index, r["query_ko"], 5)
            else:
                res, names, cols = search_plus(index, enc, r["query_ko"], 5, **kw)
            by[c] = [x["path"] for x in res]
            if c.startswith("I"):
                names_all = (names, cols)
        uniq = list(dict.fromkeys(p for c in CONDS for p in by[c]))
        if a.add:
            numbers = dict(old[r["id"]]["numbers"])
            for p in uniq:
                if p not in numbers:
                    numbers[p] = len(numbers) + 1
            uniq = [p for p in uniq if p not in old[r["id"]]["numbers"]]
            for c in old[r["id"]]["by_cond"]:
                if by[c] != old[r["id"]]["by_cond"][c]:
                    print(f"  경고: {r['id']} {c} 결과가 이전과 다름")
        else:
            numbers = {p: i + 1 for i, p in enumerate(uniq)}
        pool[r["id"]] = {"query": r["query_ko"], "names": names_all[0], "colors": names_all[1],
                         "by_cond": by, "numbers": numbers}
        C, cols_n = 150, 10
        rows_n = max(1, (len(uniq) + cols_n - 1) // cols_n)
        s = Image.new("RGB", (cols_n * C, 50 + rows_n * (C + 24)), (236, 236, 236))
        d = ImageDraw.Draw(s)
        d.text((10, 10), f"{r['id']}  \"{r['query_ko']}\"  — 검색어와 안 맞는 그림의 번호를 알려 주세요", fill="black", font=fb)
        if not uniq:
            d.text((10, 70), "새 그림 없음 (판정할 것 없음)", fill="black", font=fb)
        for i, p in enumerate(uniq):
            x, y = (i % cols_n) * C, 50 + (i // cols_n) * (C + 24)
            img, _ = representative(load_rgba(resolve(p)), p)
            if max(img.size) < C - 20:
                kk = max(1, (C - 20) // max(img.size))
                img = img.resize((img.width * kk, img.height * kk), Image.NEAREST)
            img.thumbnail((C - 12, C - 12))
            d.rectangle((x + 3, y, x + C - 3, y + C - 6), fill=(70, 72, 82))
            s.paste(img, (x + 3 + (C - 6 - img.width) // 2, y + (C - 6 - img.height) // 2), img)
            d.text((x + 6, y + 2), str(numbers[p]), fill=(255, 80, 80), font=fb)
            d.text((x + 4, y + C - 4), p.split("/")[-1][:20], fill=(90, 90, 90), font=fs)
        s.save(OUT / (f"pool_{r['id']}_추가.png" if a.add else f"pool_{r['id']}.png"))
        print(f"{r['id']} {r['query_ko']}: 영어 {names_all[0]} 색 {names_all[1]} · 판정할 그림 {len(uniq)}장")
    (OUT / "pool.json").write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
