"""독립 평가 (12/20 10:50): 설정 동결 후, 다른 AI가 결과를 보지 않고 만든 새 검색어 20개(원본: 별도 작성 파일)
→ eval/queries_independent.csv (경로를 인덱스 형식으로 바꾼 것, 정답 있는 18개 + 정답 없는 2개)

조건(외부 검토 제안대로 3개만): N 파일명만 / D 번역→so400m / I 최종(번역+확장+배경 감점+파일명 가산점)
1) 다른 AI가 적은 정답 후보로 Hit@1, Hit@5
2) 정답 후보가 빠졌을 수 있으므로 세 조건의 상위 5개를 모아(풀링) 사람이 정답 기준으로 판정할 그림 생성

    python indep_eval.py                → 점수 + results/_indep/indep_nNN.png
    python indep_eval.py --judge        → eval/indep_judgments.json 반영 점수(사람이 최종 확인한 판정만, unsure 제외, 분모 18)
"""
from __future__ import annotations

import argparse
import csv
import glob
import json

from PIL import Image, ImageDraw, ImageFont

import common
from common import PROJECT, Encoder, load_rgba, representative, resolve
from evaluate import is_hit
from retrieval import search_name_only, search_plus
from search import Index

OUT = PROJECT / "results" / "_indep"
T = "pixel art of {}"
CONDS = {
    "N. 파일명만": lambda idx, enc, q: search_name_only(idx, q, 5),
    "D. 번역→so400m": lambda idx, enc, q: search_plus(idx, enc, q, 5, expand_on=False, color_on=False, bg_filter=False, template=T),
    "I. 최종": lambda idx, enc, q: search_plus(idx, enc, q, 5, color_on=False, bg_filter=True, template=T, name_on=True),
}


def scores(rows, pool, extra=None, unsure=None, human_only=False):
    print(f"{'조건':<16}{'Hit@1':>12}{'Hit@5':>12}")
    for c in CONDS:
        h1 = h5 = n = 0
        for r in rows:
            if human_only:
                if r["id"] not in extra:
                    continue
            elif r["확인"] != "확실":
                continue
            n += 1
            ans = [a for a in r["answers"].split(";") if a]
            top = pool[r["id"]]["by_cond"][c]
            if human_only:
                ok = lambda p: p in extra[r["id"]]
            else:
                ok = lambda p: bool(is_hit(p, ans))
            h1 += int(bool(top) and ok(top[0]))
            h5 += int(any(ok(p) for p in top))
        print(f"{c:<16}{h1:>5}/{n} {h1 / n:5.1%}{h5:>5}/{n} {h5 / n:5.1%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="final_sig2so")
    ap.add_argument("--judge", action="store_true")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(PROJECT / "eval" / "queries_independent.csv", encoding="utf-8-sig")))
    OUT.mkdir(parents=True, exist_ok=True)
    if a.judge:
        pool = json.loads((OUT / "pool.json").read_text(encoding="utf-8"))
        jd = json.loads((PROJECT / "eval" / "indep_judgments.json").read_text(encoding="utf-8"))
        # (11:10 외부 검토 지적) 최종 보고용은 '사람이 correct로 확정한 그림만' 정답. 최초 정답 후보는 무시, unsure는 정답 아님, 분모 18 고정
        human = {q: [p for p, n in pool[q]["numbers"].items() if n in v] for q, v in jd["correct"].items()}
        print("[참고: 다른 AI 정답 후보만]"); scores(rows, pool)
        print("[최종: 사람 판정 correct만, 분모 고정]"); scores(rows, pool, human, human_only=True)
        return
    common.STRIP_MODE = "bright"
    index, enc = Index(a.index), Encoder("clip")
    fonts = glob.glob("C:/Windows/Fonts/malgun.ttf")
    fb = ImageFont.truetype(fonts[0], 20) if fonts else None
    fs = ImageFont.truetype(fonts[0], 13) if fonts else None
    pool = {}
    for r in rows:
        by = {c: [x["path"] for x in f(index, enc, r["query_ko"])[0]] for c, f in CONDS.items()}
        uniq = list(dict.fromkeys(p for c in CONDS for p in by[c]))
        numbers = {p: i + 1 for i, p in enumerate(uniq)}
        pool[r["id"]] = {"query": r["query_ko"], "by_cond": by, "numbers": numbers}
        C = 150
        s = Image.new("RGB", (max(5, len(uniq)) * C, 90 + C + 24), (236, 236, 236))
        d = ImageDraw.Draw(s)
        d.text((10, 8), f"{r['id']} \"{r['query_ko']}\"  — 정답 기준에 맞는 번호를 알려 주세요", fill="black", font=fb)
        d.text((10, 40), f"기준: {r['정답_기준']}", fill=(60, 60, 60), font=fs)
        for i, p in enumerate(uniq):
            x, y = i * C, 90
            img, _ = representative(load_rgba(resolve(p)), p)
            if max(img.size) < C - 20:
                k = max(1, (C - 20) // max(img.size))
                img = img.resize((img.width * k, img.height * k), Image.NEAREST)
            img.thumbnail((C - 12, C - 12))
            d.rectangle((x + 3, y, x + C - 3, y + C - 6), fill=(70, 72, 82))
            s.paste(img, (x + 3 + (C - 6 - img.width) // 2, y + (C - 6 - img.height) // 2), img)
            d.text((x + 6, y + 2), str(i + 1), fill=(255, 80, 80), font=fb)
            d.text((x + 4, y + C - 4), p.split("/")[-1][:20], fill=(90, 90, 90), font=fs)
        s.save(OUT / f"indep_{r['id']}.png")
    (OUT / "pool.json").write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[다른 AI 정답만, 정답 있는 검색어]")
    scores(rows, pool)
    for r in rows:
        if r["확인"] != "확실":
            print(f"  정답 없음 {r['id']} {r['query_ko']}: I 상위 → {[p.split('/')[-1] for p in pool[r['id']]['by_cond']['I. 최종']]}")
    print(f"→ 판정용 그림 {OUT}\\indep_n01~n20.png")


if __name__ == "__main__":
    main()
