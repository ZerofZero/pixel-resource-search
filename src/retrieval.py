"""검색 개선 (12/20, 직접 사용해 본 뒤 발견한 약점 대응)

① 번역 확장: 한국어 검색어 → 영어 이름 1~3개 (포괄 단어 '상자' → box, crate, chest). 각각 검색해 가장 높은 점수로 합침
② 색 조건 분리: 검색어에 색 단어가 있으면, 후보 그림에서 그 색이 차지하는 비율을 직접 계산해 순위 보정
   (CLIP은 '붉은 반지'를 '붉은 것' + '반지'로 따로 보는 경향이 있음)
"""
from __future__ import annotations

import colorsys
import json
import urllib.request

import numpy as np

import common
from common import PROJECT, load_rgba, representative, resolve

MODEL = "exaone3.5:7.8b"
URL = "http://localhost:11434/api/generate"
CACHE = PROJECT / "eval" / "translations_exaone_expand.json"
PROMPT = """You translate Korean search queries for a 2D pixel-art game asset library into English sprite names.
Rules:
- Output 1 to 3 short English names (1 to 4 words each), comma-separated, most likely first. No explanation.
- If the Korean word is broad and covers several kinds of objects, list the common specific kinds
  (example: 상자 -> box, crate, treasure chest).
- If the query is already specific, output just one name.
- Keep color words and the word "effect" only if they are in the query.

Korean: {q}
English:"""

# 색 단어 → 색 이름 (한국어·영어)
COLOR_WORDS = {
    "red": ["빨간", "빨강", "붉은", "red", "crimson"],
    "orange": ["주황", "orange"],
    "yellow": ["노란", "노랑", "yellow"],
    "gold": ["금색", "금빛", "황금", "gold", "golden"],
    "green": ["초록", "녹색", "green"],
    "blue": ["파란", "파랑", "푸른", "blue"],
    "purple": ["보라", "purple", "violet"],
    "pink": ["분홍", "핑크", "pink"],
    "brown": ["갈색", "brown"],
    "white": ["흰", "하얀", "white"],
    "black": ["검은", "까만", "black"],
    "gray": ["회색", "은색", "gray", "grey", "silver"],
}
import re

# (v2, 12/20) 1순위 이름 우선: 기존 번역(translate.py)을 1순위로, 확장 이름은 이 값만큼 점수를 깎아 보조로만 씀
# v1(가장 높은 점수 그대로)은 '단검 → short sword'처럼 덜 정확한 이름이 정답을 밀어내 49개 중 4개를 놓침
EXTRA_PENALTY = 0.02
# 카테고리 필터: 배경·벽 질감·타일셋은 검색어에 배경 관련 말이 없으면 점수를 낮춤 ('상자' → 네모난 벽 질감이 섞이던 문제)
# background-elements(상자·통·나무 같은 소품)는 아이템이라 제외하지 않음
BG_PATH = re.compile(r"(^|/)(backgrounds|layers|3D-wall|3D-desk|3D-grid|3D-table|skybox)(/|$)|tileset|/background/window/|wall-texture", re.I)
BG_WORDS = ["배경", "벽", "바닥", "하늘", "땅", "타일", "풍경", "지형", "background", "wall", "floor", "sky", "tile", "texture", "landscape", "terrain"]
BG_PENALTY = 0.03
# (12/20) 이름 점수: 번역된 영어 단어가 파일·폴더 이름에 있으면 가산점. 결과 보기 전에 정함(그림 점수 차이와 비슷한 크기)
# 크게 주면 'life-box(체력바)'처럼 이름만 맞는 그림이 숫자 이름의 진짜 상자 그림을 밀어내므로 작게 둠
NAME_BONUS = 0.03
# J(12/20 08:30): 0.03은 axe.png·hammer.png처럼 이름은 맞는데 그림 점수가 낮은 정답을 못 끌어올림(이름O 80.8 < 이름만 88.5)
# → 경로 일치 결과를 우선 배치하는 비교 조건(이름 맞는 것 전부 먼저, 그 안은 그림 점수 순)을 두 번째 후보로 시험. 1.0 = 사실상 단계 정렬
NAME_TIER = 1.0
NAME_STOP = {"pixel", "art", "of", "the", "a", "an", "and", "sprite", "icon", "symbol", "png"}
COLOR_WEIGHT = 0.03  # 색 비율(0~1) × 이 값만큼 점수에 더함. CLIP 점수 차이(보통 0.01~0.05)와 비슷한 크기로 미리 정함


def expand(queries: list[str]) -> list[list[str]]:
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    changed, out = False, []
    for q in queries:
        if q not in cache:
            body = json.dumps({"model": MODEL, "prompt": PROMPT.format(q=q), "stream": False,
                               "keep_alive": "30m",
                               # 속도: 첫 줄만 쓰므로 줄바꿈에서 멈추고 길이 제한. 결과(첫 줄)는 같음
                               "options": {"temperature": 0, "num_predict": 32, "stop": ["\n"]}}).encode()
            req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                text = json.loads(r.read())["response"].strip().splitlines()[0]
            names = [t.strip().strip("\"'.").lower() for t in text.split(",") if t.strip()][:3]
            cache[q], changed = names or [q], True
            print(f"  확장 번역: {q} → {cache[q]}")
        out.append(cache[q])
    if changed:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def colors_in(text: str) -> list[str]:
    t = text.lower()
    return [c for c, ws in COLOR_WORDS.items() if any(w in t for w in ws)]


COLOR_EN = {w for ws in COLOR_WORDS.values() for w in ws if w.isascii()}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def word_tokens(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if w not in NAME_STOP and len(w) > 1}


def name_match(path: str, names: list[str]) -> bool:
    """번역된 영어 이름의 단어 중 하나라도 파일·폴더 이름에 있으면 True ('gold key' → gold-key.png, key.png)"""
    q = set().union(*(word_tokens(n) for n in names)) if names else set()
    q -= COLOR_EN  # (08:40) 색 단어는 이름 맞추기에서 뺌: 'red ring' → red.png(색 막대), 'gold key' → gold-chest가 끌려옴. 색은 스왑이 맡음
    return bool(q & word_tokens(path))


def search_name_only(index, query_ko: str, k: int = 5, group: bool = True):
    """기준선: 탐색기 검색처럼 번역된 단어가 이름에 든 파일만, 탐색기 순서(자연 정렬)로"""
    from translate import translate
    names = [translate([query_ko])[0]]
    def natural(p):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p)]
    hits = sorted((i for i, m in enumerate(index.meta) if name_match(m["path"], names)),
                  key=lambda i: natural(index.meta[i]["path"]))
    out, used = [], set()
    for i in hits:
        m = index.meta[i]
        if group and m["group"] in used:
            continue
        used.add(m["group"])
        out.append({**m, "score": 1.0, "variants": index.group_size[m["group"]] - 1})
        if len(out) == k:
            break
    return out, names, []


def strip_colors(text: str) -> str:
    """'붉은 반지' → '반지'. 한국어 색 단어(+뒤에 붙은 '색')를 지움"""
    t = text
    for ws in COLOR_WORDS.values():
        for w in sorted(ws, key=len, reverse=True):
            t = re.sub(re.escape(w) + r"(색|빛)?", " ", t, flags=re.I)
    return " ".join(t.split()) or text


def color_fraction(img, color: str) -> float:
    """그림의 불투명 픽셀 중 해당 색 픽셀 비율."""
    a = np.asarray(img.convert("RGBA")).astype(np.float32) / 255
    px = a[a[:, :, 3] > 0][:, :3]
    if len(px) == 0:
        return 0.0
    hsv = np.array([colorsys.rgb_to_hsv(*p) for p in px[:: max(1, len(px) // 400)]])
    h, s, v = hsv[:, 0] * 360, hsv[:, 1], hsv[:, 2]
    chroma = (s > 0.25) & (v > 0.25)
    m = {
        "red": chroma & ((h < 15) | (h >= 345)),
        "orange": chroma & (h >= 15) & (h < 40) & (v > 0.5),
        "yellow": chroma & (h >= 40) & (h < 70),
        "gold": chroma & (h >= 30) & (h < 60) & (v > 0.5),
        "green": chroma & (h >= 70) & (h < 170),
        "blue": chroma & (h >= 170) & (h < 255),
        "purple": chroma & (h >= 255) & (h < 300),
        "pink": chroma & (h >= 300) & (h < 345),
        "brown": (s > 0.25) & (h >= 10) & (h < 45) & (v <= 0.6) & (v > 0.15),
        "white": (s < 0.2) & (v > 0.8),
        "black": v < 0.2,
        "gray": (s < 0.15) & (v >= 0.2) & (v <= 0.8),
    }[color]
    return float(m.mean())


# (10:10) 자동 색 맞춤: 색+물체 검색어는 순위로는 40%대에서 안 움직임 → 찾은 그림을 팔레트 스왑으로 그 색으로 바꿔 보여줌
# 색상 회전으로 만들 수 있는 색만 (갈색·흰색·검정·회색은 밝기 문제라 회전으로 못 만듦)
TARGET_HUE = {"red": 0, "orange": 28, "yellow": 55, "gold": 45, "green": 120, "blue": 220, "purple": 275, "pink": 325}


def dominant_hue(img) -> float | None:
    """채도 있는 픽셀들의 가장 많은 색상(10도 단위). 무채색 그림이면 None"""
    a = np.asarray(img.convert("RGBA")).astype(np.float32) / 255
    px = a[a[:, :, 3] > 0][:, :3]
    if len(px) == 0:
        return None
    hsv = np.array([colorsys.rgb_to_hsv(*p) for p in px[:: max(1, len(px) // 600)]])
    m = (hsv[:, 1] > 0.25) & (hsv[:, 2] > 0.25)
    if m.mean() < 0.1:
        return None
    hist, _ = np.histogram(hsv[m, 0] * 360, bins=36, range=(0, 360))
    return float(np.argmax(hist) * 10 + 5)


def recolor_deg(img, color: str) -> float | None:
    """그림을 목표 색으로 바꾸는 회전 각도. 못 바꾸면 None"""
    if color not in TARGET_HUE:
        return None
    h = dominant_hue(img)
    return None if h is None else (TARGET_HUE[color] - h) % 360


def auto_recolor(img, color: str):
    from palette_swap import swap
    d = recolor_deg(img, color)
    return (img, None) if d is None else (swap(img, d), d)


def is_background(path: str) -> bool:
    return bool(BG_PATH.search(path))


def search_plus(index, enc, query_ko: str, k: int = 5, group: bool = True, expand_on: bool = True,
                color_on: bool = True, bg_filter: bool = True, template: str = "pixel art of {}", pool: int = 60,
                shape_first: bool = False, name_on: bool = False, name_bonus: float | None = None,
                shape_mix: bool = False):
    """한국어 검색어 → (결과 목록, 사용한 영어 이름들, 감지한 색)

    shape_first(색 단어를 제외한 모양 중심 검색 실험): 색은 팔레트 스왑으로 바꿀 수 있으니, 검색어에서 색 단어를 빼고
    모양만으로 찾는다. 감지한 색은 돌려줘서 앱이 스왑 목표 색으로 씀.
    """
    from translate import translate
    if shape_first:
        cols_q = colors_in(query_ko)
        if cols_q:
            shape = strip_colors(query_ko)
            out, names, _ = search_plus(index, enc, shape, k, group, expand_on, False, bg_filter, template, pool,
                                        name_on=name_on)
            return out, names, cols_q
    primary = translate([query_ko])[0]
    names = [primary]
    if expand_on:
        names += [n for n in expand([query_ko])[0] if n != primary][:2]
    if shape_mix and colors_in(query_ko):
        # (10:25) 색 포함 이름은 1순위 그대로, 색을 뺀 모양 이름을 확장 번역처럼 보조로 추가(같은 -EXTRA_PENALTY)
        # 색이 있어야 찾는 것(초록 십자)은 1순위가, 색 때문에 못 찾던 것(붉은 반지)은 모양 이름이 보충
        sn = translate([strip_colors(query_ko)])[0]
        if sn not in names:
            names.append(sn)
    vecs = enc.texts([template.format(n) for n in names])
    sims = index.vecs @ vecs.T
    if len(names) > 1:
        sims[:, 1:] -= EXTRA_PENALTY
    scores = sims.max(axis=1)
    if bg_filter and not any(w in (query_ko + " " + " ".join(names)).lower() for w in BG_WORDS):
        bg = np.array([is_background(m["path"]) for m in index.meta])
        scores = scores - BG_PENALTY * bg
    if name_on:
        nm = np.array([name_match(m["path"], names) for m in index.meta])
        scores = scores + (NAME_BONUS if name_bonus is None else name_bonus) * nm
    cols = colors_in(query_ko + " " + " ".join(names)) if color_on else []
    order = np.argsort(-scores)[:pool]
    final = {}
    common.STRIP_MODE = "bright"
    for i in order:
        s = float(scores[i])
        if cols:
            rep, _ = representative(load_rgba(resolve(index.meta[i]["path"])), index.meta[i]["path"])
            s += COLOR_WEIGHT * max(color_fraction(rep, c) for c in cols)
        final[int(i)] = s
    out, used = [], set()
    for i in sorted(final, key=lambda j: -final[j]):
        m = index.meta[i]
        if group and m["group"] in used:
            continue
        used.add(m["group"])
        out.append({**m, "score": final[i], "variants": index.group_size[m["group"]] - 1})
        if len(out) == k:
            break
    return out, names, cols
