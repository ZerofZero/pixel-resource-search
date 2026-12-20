"""검색 속도·메모리 실측 (12/20, 외부 검토 2순위 + 크롬 점검에서 발견한 지연 원인 찾기)

단계별로 시간을 잰다: 번역 / 확장 번역 / 텍스트 임베딩 / 점수 계산(search_plus 전체) / 결과 그림 만들기(앱 갤러리와 동일)
번역 캐시 미적중(처음 보는 검색어)과 적중(같은 검색어 두 번째)을 나눠 본다.

    python latency.py --index final_sig2so
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import subprocess
import time

import common
from common import PROJECT, Encoder, load_rgba, representative, resolve
from search import Index

NEW = ["해골 병사", "나무 방패", "금화 더미", "얼음 기둥", "번개 구름", "초록 슬라임", "붉은 드래곤", "횃불", "마법 책", "깃발",
       "통나무", "분홍 꽃", "물고기", "폭탄", "화살", "구운 고기", "노란 별", "나무 문", "사다리", "보물 지도"]


def gpu_mem() -> str:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception as e:
        return f"(nvidia-smi 실패: {e})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="final_sig2so")
    a = ap.parse_args()
    import torch
    t0 = time.perf_counter()
    common.STRIP_MODE = "bright"
    index = Index(a.index)
    enc = Encoder("clip")
    load_s = time.perf_counter() - t0
    print(f"모델·인덱스 로딩 {load_s:.1f}초 · GPU 메모리(전체) {gpu_mem()}")
    from translate import translate
    from retrieval import expand, search_plus
    rows = []
    for rnd in ("미적중", "적중"):
        for q in NEW:
            r = {"q": q, "round": rnd}
            t = time.perf_counter(); translate([q]); r["번역"] = time.perf_counter() - t
            t = time.perf_counter(); expand([q]); r["확장"] = time.perf_counter() - t
            t = time.perf_counter(); enc.texts(["pixel art of " + q]); torch.cuda.synchronize() if torch.cuda.is_available() else None
            r["텍스트임베딩"] = time.perf_counter() - t
            t = time.perf_counter()
            res, names, _ = search_plus(index, enc, q, 20, name_on=True, color_on=False, bg_filter=True, template="pixel art of {}")
            r["검색전체"] = time.perf_counter() - t
            t = time.perf_counter()
            for x in res:
                representative(load_rgba(resolve(x["path"])), x["path"])
            r["결과그림20장"] = time.perf_counter() - t
            r["합계"] = r["검색전체"] + r["결과그림20장"]
            rows.append(r)
            print(f"[{rnd}] {q:<8} 번역 {r['번역']:.2f} 확장 {r['확장']:.2f} 임베딩 {r['텍스트임베딩']:.2f} "
                  f"검색 {r['검색전체']:.2f} 그림 {r['결과그림20장']:.2f} → {r['합계']:.2f}초", flush=True)
    print("\n단계별 중앙값 / 95%(초)")
    for rnd in ("미적중", "적중"):
        sub = [r for r in rows if r["round"] == rnd]
        line = []
        for k in ("번역", "확장", "텍스트임베딩", "검색전체", "결과그림20장", "합계"):
            v = sorted(r[k] for r in sub)
            line.append(f"{k} {st.median(v):.2f}/{v[int(len(v) * .95) - 1]:.2f}")
        print(f"  {rnd}: " + " · ".join(line))
    print(f"GPU 메모리(전체, Ollama 포함) {gpu_mem()}")
    if torch.cuda.is_available():
        print(f"이 프로세스 최대 GPU 메모리 {torch.cuda.max_memory_allocated() / 2**30:.2f} GB")
    (PROJECT / "results" / "latency.json").write_text(json.dumps({"load_s": load_s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
