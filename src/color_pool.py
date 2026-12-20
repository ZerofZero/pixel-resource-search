"""개선 시험: 색+물체 검색어(약점 12개 중 6개)에서 '찾은 그림을 그 색으로 자동 스왑'해서 보여주면 쓸 만한가.

조건
    I   그대로      : 지금 최종(이름 가산점). 판정은 extra_judgments.json(색까지 맞아야 정답)에서 가져옴
    I+색 : I 결과를 목표 색으로 자동 스왑
    H+색 : 색 단어를 빼고 모양으로만 찾은 뒤(이름 가산점 포함) 목표 색으로 자동 스왑
판정 기준은 같음: "이 검색어로 찾았을 때 이 그림(바뀐 색 그대로)을 쓸 만한가"

    python color_pool.py --index final_sig2so          → results/_extra/color_xNN.png, color_pool.json
    python color_pool.py --index final_sig2so --judge  → eval/color_judgments.json으로 점수
"""
from __future__ import annotations

import argparse
import csv
import glob
import json

from PIL import Image, ImageDraw, ImageFont

import common
from common import PROJECT, Encoder, load_rgba, representative, resolve
from retrieval import auto_recolor, colors_in, search_plus
from search import Index

OUT = PROJECT / "results" / "_extra"
CONDS = {"I+색": dict(name_on=True), "H+색": dict(name_on=True, shape_first=True),
         "M+색": dict(name_on=True, shape_mix=True)}


def score(rows, a):
    pool = json.loads((OUT / "color_pool.json").read_text(encoding="utf-8"))
    jd = json.loads((PROJECT / "eval" / "color_judgments.json").read_text(encoding="utf-8"))
    old = json.loads((OUT / "pool_sig2so.json").read_text(encoding="utf-8"))
    oj = json.loads((PROJECT / "eval" / "extra_judgments.json").read_text(encoding="utf-8"))
    def prec(lst, wrong, unsure):
        ids = [i for i in lst if i not in unsure]
        n = max(1, 5 - (len(lst) - len(ids)))
        top = bool(lst) and lst[0] not in wrong and lst[0] not in unsure
        return sum(i not in wrong for i in ids) / n, top
    print(f"{'조건':<12}{'P@5':>6}{'1위 정답':>8}")
    q_ids = [r["id"] for r in rows]
    for c in ["I 그대로"] + list(CONDS):
        ps, tops = [], 0
        for q in q_ids:
            if c == "I 그대로":
                o = old[q]
                lst = [o["numbers"][p] for p in o["by_cond"]["I. F + 이름 점수"]]
                p, t = prec(lst, set(oj["wrong"][q]), set(oj["unsure"].get(q, [])))
            else:
                lst = [pool[q]["numbers"][k] for k in pool[q]["by_cond"][c]]
                p, t = prec(lst, set(jd["wrong"].get(q, [])), set(jd.get("unsure", {}).get(q, [])))
            ps.append(p); tops += t
        print(f"{c:<12}{sum(ps) / len(ps):>6.0%}{tops:>6}/{len(q_ids)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="final_sig2so")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--add", action="store_true", help="기존 번호 유지, 새 그림만 그림")
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(PROJECT / "eval" / "queries_extra.csv", encoding="utf-8-sig")) if r["종류"] == "색+물체"]
    if a.judge:
        return score(rows, a)
    common.STRIP_MODE = "bright"
    index = Index(a.index)
    enc = Encoder("clip")
    fonts = glob.glob("C:/Windows/Fonts/malgun.ttf") + glob.glob("/usr/share/fonts/**/*CJK*", recursive=True)
    fb = ImageFont.truetype(fonts[0], 22) if fonts else None
    fs = ImageFont.truetype(fonts[0], 13) if fonts else None
    old = json.loads((OUT / "color_pool.json").read_text(encoding="utf-8")) if a.add else {}
    pool = {}
    for r in rows:
        color = colors_in(r["query_ko"])[0]
        by, imgs = {}, {}
        for c, kw in CONDS.items():
            res, names, _ = search_plus(index, enc, r["query_ko"], 5, expand_on=True, color_on=False,
                                        bg_filter=True, template="pixel art of {}", **kw)
            by[c] = [x["path"] for x in res]
            print(f"{r['id']} {c}: {names}")
        uniq = list(dict.fromkeys(p for c in CONDS for p in by[c]))
        if a.add:
            numbers = dict(old[r["id"]]["numbers"])
            for p in uniq:
                if p not in numbers:
                    numbers[p] = len(numbers) + 1
            uniq = [p for p in uniq if p not in old[r["id"]]["numbers"]]
        else:
            numbers = {p: i + 1 for i, p in enumerate(uniq)}
        pool[r["id"]] = {"query": r["query_ko"], "color": color, "by_cond": by, "numbers": numbers,
                         "deg": dict(old[r["id"]]["deg"]) if a.add else {}}
        C, n = 150, len(uniq)
        s = Image.new("RGB", (max(5, n) * C, 50 + C + 40), (236, 236, 236))
        d = ImageDraw.Draw(s)
        d.text((10, 10), f"{r['id']} \"{r['query_ko']}\" (자동으로 {color} 색으로 바꾼 결과) — 쓸 만하지 않은 번호", fill="black", font=fb)
        for i, p in enumerate(uniq):
            x, y = i * C, 50
            rep, _ = representative(load_rgba(resolve(p)), p)
            rc, deg = auto_recolor(rep, color)
            pool[r["id"]]["deg"][p] = deg
            img = rc
            if max(img.size) < C - 20:
                k = max(1, (C - 20) // max(img.size))
                img = img.resize((img.width * k, img.height * k), Image.NEAREST)
            img.thumbnail((C - 12, C - 12))
            d.rectangle((x + 3, y, x + C - 3, y + C - 6), fill=(70, 72, 82))
            s.paste(img, (x + 3 + (C - 6 - img.width) // 2, y + (C - 6 - img.height) // 2), img)
            d.text((x + 6, y + 2), str(numbers[p]), fill=(255, 80, 80), font=fb)
            d.text((x + 4, y + C - 4), p.split("/")[-1][:20], fill=(90, 90, 90), font=fs)
            d.text((x + 4, y + C + 12), "색 그대로(무채색)" if deg is None else f"회전 {int(deg)}°", fill=(90, 90, 90), font=fs)
        print(f"  {r['id']} 새 그림 {len(uniq)}장")
        s.save(OUT / (f"color_{r['id']}_추가.png" if a.add else f"color_{r['id']}.png"))
    (OUT / "color_pool.json").write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT}/color_x07~x12.png")


if __name__ == "__main__":
    main()
