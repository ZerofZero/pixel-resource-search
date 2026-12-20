"""팔레트 스왑: 그림에 쓰인 색 목록(팔레트)만 바꾸고 픽셀 배치는 그대로 둔다.
- 색상(hue)만 회전 → 밝기 순서(명암)가 유지됨
- 가장 어두운 색(외곽선)·지정한 색은 고정 가능

사용 예:
    python src/palette_swap.py 입력.png --hues 120 240 -o results/swap
    python src/palette_swap.py 입력.png --hues 180 --keep-darkest 1 --keep "#f2c39b"
"""
from __future__ import annotations

import argparse
import colorsys
from pathlib import Path

import numpy as np
from PIL import Image


def luma(c) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def palette(img: np.ndarray) -> list[tuple[int, int, int]]:
    opaque = img[img[:, :, 3] > 0][:, :3]
    cols = {tuple(int(v) for v in c) for c in opaque}
    return sorted(cols, key=luma)  # 어두운 → 밝은


def hue_rotate(c, deg: float):
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in c))
    r, g, b = colorsys.hls_to_rgb((h + deg / 360) % 1.0, l, s)
    return tuple(int(round(v * 255)) for v in (r, g, b))


def swap(img: Image.Image, deg: float, keep_darkest: int = 1, keep: set | None = None,
         outline_max_luma: float = 80) -> Image.Image:
    arr = np.asarray(img.convert("RGBA")).copy()
    pal = palette(arr)
    # 가장 어두운 색 N개를 "외곽선"으로 보고 고정. 단, 실제로 어두운 색(밝기 80 이하)일 때만.
    # (외곽선 없는 이펙트에서 주요 색이 고정돼 버리던 문제 수정, 12/17)
    outline = {c for c in pal[:keep_darkest] if luma(c) <= outline_max_luma}
    fixed = outline | (keep or set())
    mapping = {c: (c if c in fixed else hue_rotate(c, deg)) for c in pal}
    rgb = arr[:, :, :3]
    out = rgb.copy()
    for src, dst in mapping.items():
        m = (rgb == src).all(axis=2) & (arr[:, :, 3] > 0)
        out[m] = dst
    arr[:, :, :3] = out
    return Image.fromarray(arr, "RGBA")


def hex2rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--hues", type=float, nargs="+", default=[60, 120, 180, 240, 300])
    ap.add_argument("--keep-darkest", type=int, default=1, help="가장 어두운 색 N개 고정(외곽선). 밝기 80 이하인 색만 해당")
    ap.add_argument("--keep", nargs="*", default=[], help="고정할 색 (#rrggbb, 예: 피부색)")
    ap.add_argument("-o", "--out", default="results/swap")
    ap.add_argument("--scale", type=int, default=4, help="비교 이미지 확대 배율")
    a = ap.parse_args()

    src = Image.open(a.image).convert("RGBA")
    keep = {hex2rgb(k) for k in a.keep}
    outs = [src] + [swap(src, d, a.keep_darkest, keep) for d in a.hues]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(a.image).stem
    for d, im in zip(a.hues, outs[1:]):
        im.save(out_dir / f"{stem}_hue{int(d)}.png")
    # 원본 + 변형을 한 장에 (포트폴리오용)
    w, h = src.width * a.scale, src.height * a.scale
    sheet = Image.new("RGBA", (w, h * len(outs)), (60, 60, 70, 255))
    for i, im in enumerate(outs):
        sheet.alpha_composite(im.resize((w, h), Image.NEAREST), (0, i * h))
    sheet.save(out_dir / f"{stem}_비교.png")
    print(f"팔레트 {len(palette(np.asarray(src)))}색 · 변형 {len(a.hues)}개 → {out_dir}")


if __name__ == "__main__":
    main()
