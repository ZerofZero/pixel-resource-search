"""정답셋 재검수용: 새로 넣은 데이터(보류/cs5475/foozle)에서 검색어마다 정답일 수 있는 후보를 모아 그림으로 저장.

데이터를 늘리면, 기존 정답셋에 없던 새 그림도 정답일 수 있다. 그걸 빠뜨리면 맞게 찾아도 오답 처리된다.
검색어마다 영어 CLIP 상위 40개 중 새 데이터만 골라 최대 8개를 보여 준다. 사람이 보고 정답만 고른다.

사용 예:
    python candidates.py --index upscale_all
→ results/_gt_review/sheet_01.png … 와 candidates.json
"""
from __future__ import annotations

import argparse
import csv
import json

from PIL import Image, ImageDraw

from common import PROJECT, Encoder, load_rgba, resolve, representative
from search import Index

NEW = ("보류/", "cs5475/", "foozle/")
C = 110          # 칸 크기
PER_SHEET = 7    # 한 장에 검색어 7개


def thumb(rel: str) -> Image.Image:
    img, _ = representative(load_rgba(resolve(rel)), rel)
    if max(img.size) < C - 10:
        k = max(1, (C - 10) // max(img.size))
        img = img.resize((img.width * k, img.height * k), Image.NEAREST)
    img.thumbnail((C - 6, C - 6))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="upscale_all")
    ap.add_argument("--pool", type=int, default=40)
    ap.add_argument("--show", type=int, default=8)
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(PROJECT / "eval" / "queries_초안.csv", encoding="utf-8-sig")) if r["확인"] == "확실"]
    index = Index(a.index)
    enc = Encoder("clip")
    vecs = enc.texts([r["query_en"] for r in rows])
    out_dir = PROJECT / "results" / "_gt_review"
    out_dir.mkdir(parents=True, exist_ok=True)
    cand = {}
    for r, v in zip(rows, vecs):
        res = index.search(v, a.pool, group=False)
        cand[r["id"]] = [x["path"] for x in res if x["path"].startswith(NEW)][: a.show]
    (out_dir / "candidates.json").write_text(json.dumps(cand, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in range(0, len(rows), PER_SHEET):
        chunk = rows[s: s + PER_SHEET]
        sheet = Image.new("RGB", (160 + a.show * C, len(chunk) * (C + 16)), (200, 200, 200))
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(chunk):
            y = i * (C + 16)
            d.text((4, y + 30), f"{r['id']}\n{r['query_en'][:22]}", fill="black")
            for j, p in enumerate(cand[r["id"]]):
                x = 160 + j * C
                try:
                    t = thumb(p)
                    sheet.paste(t, (x + 3, y + 14), t)
                except Exception as e:
                    d.text((x + 3, y + 40), "err", fill="red")
                d.text((x + 3, y + 1), f"{j + 1}", fill="red")
        sheet.save(out_dir / f"sheet_{s // PER_SHEET + 1:02d}.png")
    print(f"후보 그림 {len(range(0, len(rows), PER_SHEET))}장 → {out_dir}")


if __name__ == "__main__":
    main()
