"""검색 + 팔레트 스왑을 한 화면에서 써 보는 데모 (Gradio).

1) 검색어 입력(한국어 가능) → 상위 5개 도트 그림
2) 그림 하나 클릭 → 색상 슬라이더로 색 변형 미리보기, 저장

사용 예:
    pip install gradio
    python app.py                 # 브라우저에서 http://127.0.0.1:7860
    (한국어 번역을 쓰려면 Ollama가 켜져 있어야 함)
"""
from __future__ import annotations

from pathlib import Path

import gradio as gr
from PIL import Image

import common
from common import PROJECT, Encoder, load_rgba, representative, resolve
from palette_swap import swap
from search import Index

common.STRIP_MODE = "bright"
import os
INDEX = Index(os.environ.get("DOT_INDEX", "final_sig2so"))  # 큰 모델로 보려면: $env:DOT_INDEX="final_l14"
ENC = Encoder("clip")
ENC_MULTI = None  # 번역을 끌 때만 불러옴 (다국어 모델)
K = 20
TEMPLATE = "pixel art of {}"
SHOW = 256


def big(img: Image.Image, size: int = SHOW) -> Image.Image:
    """도트가 뭉개지지 않게 NEAREST로 키우고, 회색 바탕에 놓는다."""
    k = max(1, size // max(img.size))
    img = img.resize((img.width * k, img.height * k), Image.NEAREST)
    img.thumbnail((size, size), Image.NEAREST)
    bg = Image.new("RGBA", (size, size), (90, 92, 104, 255))
    bg.alpha_composite(img, ((size - img.width) // 2, (size - img.height) // 2))
    return bg.convert("RGB")


def do_search(query: str, mode: str, expand_on: bool, color_on: bool, bg_on: bool, name_on: bool, recolor_on: bool = True):
    global ENC_MULTI
    import time as _t
    _t0 = _t.perf_counter()
    if not query.strip():
        return [], [], "검색어를 입력하세요", None, None, []
    q = query.strip()
    try:
        if not mode.startswith("번역 없이"):
            from retrieval import search_plus
            res, names, cols = search_plus(INDEX, ENC, q, K, expand_on=expand_on, color_on=color_on, bg_filter=bg_on, template=TEMPLATE, name_on=name_on)
            note = f"영어로: {', '.join(names)}" + (f" · 색 조건: {', '.join(cols)}" if cols else "")
        else:
            if INDEX.model != "b32":
                return [], [], "다국어 모델은 작은 모델(B-32) 전용이에요. 큰 모델에선 '번역' 모드를 쓰세요 (작은 모델: $env:DOT_INDEX=\"final_base\")", None, None, []
            if ENC_MULTI is None:
                ENC_MULTI = Encoder("multilingual")
            res = INDEX.search(ENC_MULTI.texts([q])[0], K, group=True)
            note = "번역 없이 다국어 모델로 검색"
    except Exception as e:
        return [], [], f"오류: {e.__class__.__name__} (Ollama가 켜져 있는지 확인)", None, None, []
    # (10:30) 자동 색 맞춤: 검색어에 색 단어가 있으면 찾은 그림을 그 색으로 스왑해서 보여줌 (순위는 그대로)
    from retrieval import TARGET_HUE, auto_recolor, colors_in
    target = next((c for c in colors_in(q) if c in TARGET_HUE), None) if recolor_on else None
    if target:
        note += f" · 결과를 **{target}** 색으로 자동 변환해 보여줌 (클릭하면 슬라이더에 그 각도가 들어감)"
    gallery, paths, degs = [], [], []
    for i, r in enumerate(res, 1):
        rep, _ = representative(load_rgba(resolve(r["path"])), r["path"])
        d = None
        if target:
            rep, d = auto_recolor(rep, target)
        extra = f" · 색 변형 {r['variants']}개" if r["variants"] else ""
        tag = "" if not target else (f" · {int(d)}° 회전" if d is not None else " · 무채색이라 그대로")
        gallery.append((big(rep, 200), f"{i}. {r['path'].split('/')[-1]}  ({r['score']:.3f}){extra}{tag}"))
        paths.append(r["path"])
        degs.append(d)
    # (10:45) 지연 원인 찾기: 파이프라인 자체는 latency.py로 0.05초(번역 캐시 없으면 +4.5초)였는데 앱에서 25~50초가 걸림
    print(f"[시간] '{q}' 검색 함수 {_t.perf_counter() - _t0:.2f}초 (결과 {len(gallery)}장)", flush=True)
    return gallery, paths, note, None, None, degs


def pick(paths: list[str], degs: list, cur_deg: float, keep_outline: bool, evt: gr.SelectData):
    # (10:35 크롬 점검에서 발견) 원래는 0도 그림을 먼저 내고 슬라이더 변경이 다시 그리게 해서, 두 갱신이 겹쳐 '색 변형' 칸이 깨진 그림으로 나옴
    # → 선택할 때 바로 최종 각도로 한 번만 그림. 슬라이더는 사람이 움직일 때(input)만 다시 그림
    p = paths[evt.index]
    rep, _ = representative(load_rgba(resolve(p)), p)
    d = degs[evt.index] if degs and evt.index < len(degs) and degs[evt.index] is not None else cur_deg
    return p, big(rep), big(swap(rep, d, keep_darkest=1 if keep_outline else 0)), f"선택: {p}", d


def do_swap(p: str | None, deg: float, keep_outline: bool):
    if not p:
        return None
    rep, _ = representative(load_rgba(resolve(p)), p)
    return big(swap(rep, deg, keep_darkest=1 if keep_outline else 0))


def save(p: str | None, deg: float, keep_outline: bool):
    if not p:
        return "먼저 그림을 고르세요"
    full = load_rgba(resolve(p))
    out_dir = PROJECT / "results" / "app_saved"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{Path(p).stem}_hue{int(deg)}.png"
    swap(full, deg, keep_darkest=1 if keep_outline else 0).save(out)
    return f"저장: {out} (원본 시트 전체에 적용)"


CSS = """
#res .grid-container { grid-auto-rows: 250px !important; }
"""

with gr.Blocks(title="도트 리소스 검색 + 팔레트 스왑", css=CSS) as demo:
    gr.Markdown("## 도트 리소스 검색 + 팔레트 스왑\n한국어로 찾고 → 결과를 클릭하고 → 슬라이더로 색을 바꿔 원본 시트 전체에 저장하세요.")
    paths = gr.State([])
    degs = gr.State([])
    chosen = gr.State(None)
    with gr.Row():
        query = gr.Textbox(label="검색어", placeholder="예: 불꽃이 터지는 이펙트, 보물상자, 파란 물약", scale=5)
        btn = gr.Button("검색", variant="primary", scale=1)
    # (11:30 앱 정리) 실험용 설정은 접어 둠. 기본값 = 최종 방식(번역+확장+배경 감점+파일명 가산점)
    with gr.Accordion("고급 설정 (실험 비교용)", open=False):
        with gr.Row():
            mode = gr.Radio(["한국어 → 번역(EXAONE) → 그림 검색", "번역 없이 다국어 모델"], value="한국어 → 번역(EXAONE) → 그림 검색", label="방식", scale=2)
            expand_on = gr.Checkbox(value=True, label="번역 확장 (상자 → box, crate)", scale=1)
            bg_on = gr.Checkbox(value=True, label="배경·벽 질감 낮추기", scale=1)
            name_on = gr.Checkbox(value=True, label="파일 이름 가산점", scale=1)
            recolor_on = gr.Checkbox(value=True, label="색 단어가 있으면 그 색으로 미리보기", scale=1)
            color_on = gr.Checkbox(value=False, label="색 비율 보정 (효과 없음)", scale=1)
    note = gr.Markdown()
    gallery = gr.Gallery(label=f"검색 결과 상위 {K}개 (스크롤해서 더 보기, 클릭해서 선택)", columns=5, height=560,
                         object_fit="contain", allow_preview=False, elem_id="res")
    sel = gr.Markdown()
    with gr.Row():
        orig = gr.Image(label="원본", type="pil", height=280)
        swapped = gr.Image(label="색 변형", type="pil", height=280)
    with gr.Row():
        deg = gr.Slider(0, 359, value=120, step=1, label="색상 회전(도)")
        keep = gr.Checkbox(value=True, label="어두운 외곽선 고정")
        save_btn = gr.Button("원본 시트에 적용해 저장")
    saved = gr.Markdown()

    ins = [query, mode, expand_on, color_on, bg_on, name_on, recolor_on]
    outs = [gallery, paths, note, orig, swapped, degs]
    btn.click(do_search, ins, outs)
    query.submit(do_search, ins, outs)
    gallery.select(pick, [paths, degs, deg, keep], [chosen, orig, swapped, sel, deg])
    deg.input(do_swap, [chosen, deg, keep], [swapped])
    keep.change(do_swap, [chosen, deg, keep], [swapped])
    save_btn.click(save, [chosen, deg, keep], [saved])

if __name__ == "__main__":
    demo.launch()
