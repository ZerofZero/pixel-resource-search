"""한국어 검색어 → 짧은 영어 이름 (로컬 Ollama의 EXAONE 3.5 사용). 같은 검색어는 캐시에서 꺼내 씀.

배경: 다국어 CLIP은 짧은 한국어 단어("드래곤", "용", "투구")를 잘 못 알아들음(12/18 확인).
      영어 CLIP은 영어 이름을 잘 알아들으므로, 한국어를 먼저 영어로 바꾼 뒤 검색한다.

사용 예:
    python translate.py "보물상자"
    (Ollama가 켜져 있어야 함: 기본 주소 http://localhost:11434)
"""
from __future__ import annotations

import json
import sys
import urllib.request

from common import PROJECT

MODEL = "exaone3.5:7.8b"
URL = "http://localhost:11434/api/generate"
CACHE = PROJECT / "eval" / "translations_exaone.json"

PROMPT = """You translate Korean search queries for a 2D pixel-art game asset library into English.
Rules:
- Output ONLY the English phrase, 1 to 5 words, lowercase, no quotes, no explanation.
- Use the plain name a game artist would give the sprite (e.g. 투구 -> helmet, 표창 -> shuriken, 검기 이펙트 -> sword slash effect).
- Keep colors and the word "effect" if they appear.

Korean: {q}
English:"""


def _load() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def translate(queries: list[str]) -> list[str]:
    cache, changed, out = _load(), False, []
    for q in queries:
        if q not in cache and q.isascii():  # 영어로 넣은 검색어는 번역하지 않음 (10:40)
            out.append(q.strip().lower())
            continue
        if q not in cache:
            body = json.dumps({"model": MODEL, "prompt": PROMPT.format(q=q), "stream": False,
                               "keep_alive": "30m",
                               # (10:40 속도) 첫 줄만 쓰므로 줄바꿈에서 멈추고 길이 제한. 결과(첫 줄)는 같음
                               "options": {"temperature": 0, "num_predict": 32, "stop": ["\n"]}}).encode()
            req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                text = json.loads(r.read())["response"]
            line = text.strip().splitlines()[0].strip().strip('"\'.').lower()
            cache[q], changed = line, True
            print(f"  번역: {q} → {line}")
        out.append(cache[q])
    if changed:
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(translate(sys.argv[1:])[0] if len(sys.argv) > 1 else "검색어를 넣어 주세요")
