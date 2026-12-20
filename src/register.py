"""폴더의 도트 이미지를 한꺼번에 등록한다: 대표 프레임 → CLIP 이미지 좌표 → 저장. 비슷한 리소스 묶기도 여기서 계산.

사용 예:
    python src/register.py                 # 기본 (확대 O)
    python src/register.py --no-upscale    # 실험 ② 원본 크기
    python src/register.py --fake          # 모델 없이 흐름만 점검
"""
from __future__ import annotations

import argparse
import hashlib
import json

import numpy as np

from common import INDEX_DIR, SOURCES, Encoder, file_md5, iter_sources, load_rgba, representative, to_clip_input


def group_key(img, path: str) -> bytes:
    """색은 무시하고 모양(투명 마스크)만 본 지문. 크기와 투명 마스크가 픽셀 단위로 똑같으면 같은 그룹
    → 색만 바꾼 변형(예: fx/2.png vs fx/2-b.png)만 묶이고, 모양이 조금이라도 다르면 따로.
    투명 영역이 없는 그림(배경·미리보기)은 묶지 않는다."""
    a = np.asarray(img)[:, :, 3] > 0
    if a.all():
        return ("solo:" + path).encode()
    return hashlib.md5(np.packbits(a).tobytes() + f"{img.width}x{img.height}".encode()).digest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upscale", action="store_true")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--name", default=None, help="저장 이름 (기본: upscale / original)")
    ap.add_argument("--rep", choices=["opaque", "bright"], default="opaque", help="가로 시트 대표 칸: 불투명 최다 / 밝고 선명한 칸 + 정사각형 칸 자르기")
    ap.add_argument("--clean", action="store_true", help="소개·폰트·예시 그림 제외, Foozle은 가장 밝은 장 (12/20)")
    ap.add_argument("--model", choices=["b32", "l14", "sig2_b", "sig2_l", "sig2_so"], default="b32", help="CLIP 크기 (12/20: l14 시험)")
    ap.add_argument("--size", type=int, default=224, help="그림을 키울 캔버스 크기. 모델 입력 크기와 맞추면 모델 쪽 부드러운 확대(흐림)를 피함 (so400m=384)")
    ap.add_argument("--sources", default="fantasy", help=f"쉼표로 구분: {','.join(SOURCES)} 또는 all")
    args = ap.parse_args()
    names = list(SOURCES) if args.sources == "all" else args.sources.split(",")
    import common
    common.STRIP_MODE = args.rep
    upscale = not args.no_upscale
    name = args.name or ("upscale" if upscale else "original")

    files = sorted(iter_sources(names, clean=args.clean), key=lambda x: ("Copie" in x[1], x[1]))  # 원본 이름을 먼저
    seen, items, inputs = {}, [], []
    for p, rel in files:
        h = file_md5(p)
        if h in seen:  # 완전히 같은 파일(예: "10 - Copie.png")은 건너뛰고, 같은 파일로 기록만
            print(f"[중복 건너뜀] {rel} = {seen[h]['path']}")
            seen[h]["dups"].append(rel)
            continue
        img = load_rgba(p)
        rep, n_frames = representative(img, rel)
        it = {"path": rel, "dups": [], "frames": n_frames, "w": img.width, "h": img.height,
              "_gkey": group_key(img, rel)}
        seen[h] = it
        items.append(it)
        inputs.append(to_clip_input(rep, upscale=upscale, size=args.size))

    # 묶기: 모양 지문이 같으면 같은 그룹
    gid = {}
    for it in items:
        it["group"] = gid.setdefault(it.pop("_gkey"), len(gid))

    import common as _c
    _c.use_model(args.model)
    enc = Encoder(fake=args.fake)
    vecs = enc.images(inputs)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    np.save(INDEX_DIR / f"{name}_vectors.npy", vecs)
    (INDEX_DIR / f"{name}_model.txt").write_text(args.model, encoding="utf-8")
    (INDEX_DIR / f"{name}_meta.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    sizes = {}
    for it in items:
        sizes[it["group"]] = sizes.get(it["group"], 0) + 1
    print(f"등록 {len(items)}장 (원본 {len(files)}장) · 그룹 {len(gid)}개 · 변형이 있는 그룹 {sum(v > 1 for v in sizes.values())}개 → {INDEX_DIR}")


if __name__ == "__main__":
    main()
