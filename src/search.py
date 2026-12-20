"""검색어 → 가까운 도트 리소스 상위 k개. 같은 그룹(색 변형)은 대표 1장만 보여 주고 "변형 N개"로 표시.

사용 예:
    python src/search.py "파란 불꽃" --text-model multilingual
    python src/search.py "blue fire" --no-group
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from common import INDEX_DIR, Encoder


class Index:
    def __init__(self, name: str = "upscale"):
        import common
        mf = INDEX_DIR / f"{name}_model.txt"
        self.model = mf.read_text(encoding="utf-8").strip() if mf.exists() else "b32"
        common.use_model(self.model)  # 이 뒤에 만드는 Encoder는 인덱스와 같은 모델을 씀
        self.vecs = np.load(INDEX_DIR / f"{name}_vectors.npy")
        self.meta = json.loads((INDEX_DIR / f"{name}_meta.json").read_text(encoding="utf-8"))
        self.group_size = {}
        for m in self.meta:
            self.group_size[m["group"]] = self.group_size.get(m["group"], 0) + 1

    def search(self, qvec: np.ndarray, k: int = 5, group: bool = True) -> list[dict]:
        scores = self.vecs @ qvec
        out, used = [], set()
        for i in np.argsort(-scores):
            m = self.meta[i]
            if group and m["group"] in used:
                continue
            used.add(m["group"])
            out.append({**m, "score": float(scores[i]), "variants": self.group_size[m["group"]] - 1})
            if len(out) == k:
                break
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--index", default="upscale")
    ap.add_argument("--text-model", choices=["clip", "multilingual"], default="multilingual")
    ap.add_argument("--no-group", action="store_true")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--translate", action="store_true", help="한국어를 EXAONE으로 영어로 바꾼 뒤 영어 CLIP으로 검색")
    ap.add_argument("--template", default="{}", help='예: "pixel art of {}"')
    ap.add_argument("--show", action="store_true", help="결과 5개를 그림 한 장으로 저장하고 바로 열기")
    a = ap.parse_args()
    q = a.query
    if a.translate:
        from translate import translate
        q, a.text_model = translate([q])[0], "clip"
        print(f"번역: {a.query} → {q}")
    q = a.template.format(q)
    enc = Encoder(text_model=a.text_model, fake=a.fake)
    res = Index(a.index).search(enc.texts([q])[0], a.k, group=not a.no_group)
    for r in res:
        extra = f" (변형 {r['variants']}개)" if r["variants"] else ""
        print(f"{r['score']:.3f}  {r['path']}{extra}")
    if a.show:
        show(res, a.query)


def show(res: list[dict], title: str):
    """결과를 그림 한 장(순위 번호 + 그림)으로 저장하고 기본 이미지 뷰어로 연다."""
    import os
    from PIL import Image, ImageDraw
    from common import PROJECT, load_rgba, representative, resolve
    C = 200
    sheet = Image.new("RGB", (C * len(res), C + 30), (200, 200, 200))
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(res):
        img, _ = representative(load_rgba(resolve(r["path"])), r["path"])
        if max(img.size) < C - 20:
            k = max(1, (C - 20) // max(img.size))
            img = img.resize((img.width * k, img.height * k), Image.NEAREST)
        img.thumbnail((C - 12, C - 12))
        sheet.paste(img, (i * C + (C - img.width) // 2, 26 + (C - 6 - img.height) // 2), img)
        d.text((i * C + 6, 4), f"{i + 1}", fill="black")
    out = PROJECT / "results" / "last_search.png"
    sheet.save(out)
    print(f"결과 그림 → {out}")
    if os.name == "nt":
        os.startfile(out)


if __name__ == "__main__":
    main()
