"""공통 함수: 이미지 읽기, 스프라이트 시트 프레임 나누기, CLIP 입력용 변환, 인코더."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
RAW = PROJECT / "data" / "raw"
DATA_ROOT = RAW / "superpowers" / "확실_판타지RPG"

# 등록할 폴더들: (경로 앞에 붙일 이름, 폴더, 포함할 하위 폴더(None=전부))
# 판타지 4팩은 앞 이름 없이 그대로 → 정답셋(eval) 경로와 호환
SOURCES = {
    "fantasy": ("", DATA_ROOT, None),
    "보류": ("보류/", RAW / "superpowers" / "보류_확인필요", None),          # 12/19 추가: 다른 장르(방해용)
    "cs5475": ("cs5475/", RAW / "cs5475" / "free-pixel-effects", ("explosions", "hit-sparks", "magic")),  # CC0 이펙트 30
    "foozle": ("foozle/", RAW / "foozle" / "Foozle_2DE0001_Pixel_Magic_Effects", "frames"),  # CC0 마법 이펙트 10 + 아이콘 10
}


def resolve(rel: str) -> Path:
    """등록 경로(rel) → 실제 파일 경로."""
    for prefix, root, _ in SOURCES.values():
        if prefix and rel.startswith(prefix):
            return root / rel[len(prefix):]
    return DATA_ROOT / rel


EXCLUDE_WORDS = ("preview", "font", "example", "mockup", "logo", "music-art-cover", "color-palette")  # 팩 소개·폰트·사용 예시 그림: 리소스가 아님 (12/20 정리)


# 이름에 example/preview가 있어도 실제 리소스인 그림 (12/20 지우 확인: 캐릭터·로봇·체력바·카드·인벤토리 칸)
KEEP_ANYWAY = {
    "보류/top-down-shooter/characters/example.png",
    "보류/top-down-shooter/characters/robot/example.png",
    "보류/top-down-shooter/hud/example.png",
    "보류/top-down-shooter/weapons/attach-to-body/example.png",
    "보류/western-fps-2d/item/cards/example.png",
    "prehistoric-platformer/hud/health-bar-preview.png",
    "prehistoric-platformer/hud/inventory-example.png",
}


def _excluded(rel: str) -> bool:
    return rel not in KEEP_ANYWAY and any(k in rel.lower() for k in EXCLUDE_WORDS)


def iter_sources(names: list[str], clean: bool = False):
    """(실제 경로, 등록 경로) 목록. clean=True면 소개·폰트·예시 그림 제외."""
    out = []
    for n in names:
        prefix, root, subs = SOURCES[n]
        if not root.exists():
            print(f"[건너뜀] {n}: 폴더 없음 {root}")
            continue
        if subs == "frames":
            # 낱장 프레임 폴더(001.png, 002.png …)는 이펙트 하나 = 가운데 프레임 1장으로 등록.
            # 전부 넣으면 같은 이펙트가 검색 결과를 다 차지함. 합본 시트(폴더 밖 png)는 중복이라 제외
            for d in sorted(x for x in root.iterdir() if x.is_dir()):
                pngs = sorted(d.glob("*.png"))
                if not pngs:
                    continue
                if d.name.lower() == "icons":
                    chosen = pngs
                elif clean:
                    # 가운데 장이 빈 장일 수 있음(Portal 6번째 장이 완전 투명) → 그림이 가장 많이 찬 장.
                    # (밝기 기준은 Portal에서 흰 점 하나짜리 섬광 장이 뽑혀서 제외, Foozle에는 연기 단계가 없음)
                    chosen = [max(pngs, key=lambda q: int((np.asarray(Image.open(q).convert("RGBA"))[:, :, 3] > 0).sum()))]
                else:
                    chosen = [pngs[len(pngs) // 2]]
                out += [(p, prefix + p.relative_to(root).as_posix()) for p in chosen]
            continue
        dirs = [root / d for d in subs] if subs else [root]
        for d in dirs:
            for p in d.rglob("*.png"):
                out.append((p, prefix + p.relative_to(root).as_posix()))
    if clean:
        out = [(p, r) for p, r in out if not _excluded(r)]
    return out
INDEX_DIR = PROJECT / "data" / "registered"


# ---------- 이미지 ----------
def load_rgba(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def file_md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def split_frames(img: Image.Image, min_gap: int = 1) -> list[Image.Image]:
    """가로로 이어 붙인 스프라이트 시트를, 완전히 투명한 세로줄을 기준으로 프레임별로 자른다.
    투명한 줄이 없으면 원본 1장을 그대로 돌려준다."""
    alpha = np.asarray(img)[:, :, 3]
    filled = alpha.max(axis=0) > 0  # 열마다 불투명 픽셀이 있는지
    frames, start, gap = [], None, 0
    for x, f in enumerate(filled):
        if f:
            if start is None:
                start = x
            gap = 0
        elif start is not None:
            gap += 1
            if gap >= min_gap:
                frames.append((start, x - gap + 1))
                start, gap = None, 0
    if start is not None:
        frames.append((start, len(filled)))
    if len(frames) <= 1:
        return [img]
    return [img.crop((a, 0, b, img.height)) for a, b in frames]


def _bands(mask_1d: np.ndarray) -> list[tuple[int, int]]:
    """True가 이어진 구간들 [(시작, 끝)]."""
    out, start = [], None
    for i, v in enumerate(mask_1d):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i)); start = None
    if start is not None:
        out.append((start, len(mask_1d)))
    return out


def split_grid(img: Image.Image, path: str | None = None) -> list[Image.Image]:
    """여러 줄짜리 격자 시트를 프레임별로 자른다.
    ① 파일명에 프레임 크기(예: sprite-sheet-258x209.png)가 있고 그림 크기가 그 배수면 그 칸대로 자른다.
    ② 아니면 완전히 투명한 가로줄로 줄을 나누고, 줄마다 투명한 세로줄로 칸을 나눈다.
       잘린 조각들이 비슷한 크기로 2개 이상 있을 때만 시트로 본다(흩어진 파티클 하나를 조각내지 않도록).
    빈 칸은 버린다. 시트가 아니면 [img]."""
    import re
    a = np.asarray(img)[:, :, 3] > 0
    if path:
        m = re.search(r"(\d+)x(\d+)", Path(path).stem)
        if m:
            fw, fh = int(m.group(1)), int(m.group(2))
            if fw > 0 and fh > 0 and img.width % fw == 0 and img.height % fh == 0 \
                    and (img.width // fw) * (img.height // fh) > 1:
                cells = [img.crop((x, y, x + fw, y + fh))
                         for y in range(0, img.height, fh) for x in range(0, img.width, fw)
                         if a[y:y + fh, x:x + fw].any()]
                if len(cells) > 1:
                    return cells
    boxes = []
    for y0, y1 in _bands(a.any(axis=1)):
        for x0, x1 in _bands(a[y0:y1].any(axis=0)):
            sub = a[y0:y1, x0:x1]
            ys = np.where(sub.any(axis=1))[0]
            boxes.append((x0, y0 + ys[0], x1, y0 + ys[-1] + 1))
    if len(boxes) <= 1:
        return [img]
    areas = sorted(((b[2] - b[0]) * (b[3] - b[1]) for b in boxes), reverse=True)
    similar = sum(ar >= areas[0] * 0.5 for ar in areas)
    if similar < 2:
        return [img]
    return [img.crop(b) for b in boxes]


KEEP_WHOLE = ("font", "tileset")
STRIP_MODE = "opaque"  # 가로 한 줄 시트의 대표 칸 고르는 방식: opaque(불투명 픽셀 최다) / bright(밝고 선명한 칸, 12/20 추가)


def brightness_score(f: Image.Image) -> float:
    """불투명 픽셀마다 명도²×(1+채도)를 더한 값.
    폭발 끝의 연기 칸(어둡고 탁함)보다 불꽃 칸이 높고, 채도가 0인 흰 이펙트도 밝기로 점수를 받는다.
    (처음 시도한 채도×명도만 쓰면 흰 고리·흰 베기가 작은 점 칸으로 뽑혔음, 12/20)"""
    a = np.asarray(f.convert("RGBA")).astype(np.float32) / 255
    rgb, alpha = a[:, :, :3], a[:, :, 3] > 0
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    return float((mx ** 2 * (1 + sat))[alpha].sum())


def square_cells(img: Image.Image) -> list[Image.Image]:
    """가로가 높이의 정확한 배수인 한 줄 시트 → 높이 크기의 정사각형 칸(빈 칸 제외).
    프레임끼리 붙어 있어 투명 세로줄로는 안 잘리는 시트(예: cs5475 폭발) 대응, 12/20"""
    h = img.height
    if h == 0 or img.width % h or img.width // h < 2:
        return [img]
    a = np.asarray(img)[:, :, 3] > 0
    if a.all():  # 투명한 곳이 없는 그림(벽 텍스처·게이지 바)은 시트가 아님
        return [img]
    cells = [img.crop((x, 0, x + h, h)) for x in range(0, img.width, h) if a[:, x:x + h].any()]
    return cells if len(cells) > 1 else [img]  # 글자표·타일셋은 통째로 검색되는 게 자연스러움


def _split_touching(f: Image.Image) -> list[Image.Image]:
    """프레임끼리 붙어 있는 가로 줄(예: 16×16 몬스터 4프레임이 64×15 한 줄로 붙음)을 칸 크기로 자른다.
    칸 크기 = 줄 높이 이상인 가장 작은 8/16/32/48/64."""
    for cell in (8, 16, 32, 48, 64):
        if cell >= f.height:
            break
    else:
        return [f]
    if f.width >= f.height * 2 and f.width % cell == 0 and f.width // cell >= 2:
        a = np.asarray(f)[:, :, 3] > 0
        return [f.crop((x, 0, x + cell, f.height)) for x in range(0, f.width, cell) if a[:, x:x + cell].any()]
    return [f]


# 16×16 격자 규격을 쓰는 폴더만 (크기만으로는 64×64 한 장짜리 이펙트와 구분이 안 됨)
TILE16_DIRS = ("ninja-adventure/characters/", "ninja-adventure/monsters/")


def tile16_cells(img: Image.Image) -> list[Image.Image]:
    """16×16 칸이 빈틈없이 붙은 격자 시트(예: ninja-adventure 캐릭터 64×112 = 4×7칸) → 칸별로 자름.
    가로·세로가 모두 16의 배수이고 3칸 이상일 때만. 투명한 곳이 없는 그림은 제외 (12/20 무작위 검사에서 발견)"""
    w, h = img.size
    if w % 16 or h % 16 or w < 32 or h < 48:
        return [img]
    a = np.asarray(img)[:, :, 3] > 0
    if a.all():
        return [img]
    cells = [img.crop((x, y, x + 16, y + 16)) for y in range(0, h, 16) for x in range(0, w, 16)
             if a[y:y + 16, x:x + 16].sum() >= 20]
    return cells if len(cells) >= 3 else [img]


def split_by_density(f: Image.Image, axis: int) -> list[Image.Image]:
    """프레임끼리 틈 없이 붙은 줄을, 같은 간격으로 잘랐을 때 '자르는 선 위에 그림이 거의 없는' 간격으로 나눈다.
    axis=0: 옆으로 붙은 칸(세로선으로 자름) / axis=1: 위아래로 붙은 칸(가로선으로 자름). (12/20 추가)"""
    a = np.asarray(f)[:, :, 3] > 0
    prof = a.sum(axis=0 if axis == 0 else 1).astype(float)
    L, other = (f.width, f.height) if axis == 0 else (f.height, f.width)
    if prof.mean() == 0:
        return [f]
    best = None
    for n in range(2, 17):
        if L % n:
            continue
        cell = L // n
        if not (0.35 * other <= cell <= 1.4 * other):
            continue
        cuts = [k * cell for k in range(1, n)]
        dens = float(np.mean([prof[max(c - 1, 0):c + 1].mean() for c in cuts]) / prof.mean())
        if best is None or dens < best[0]:
            best = (dens, n, cell)
    if best is None or best[0] > 0.35:
        return [f]
    _, n, cell = best
    boxes = [(k * cell, 0, (k + 1) * cell, f.height) if axis == 0 else (0, k * cell, f.width, (k + 1) * cell) for k in range(n)]
    cells = [c for c in (f.crop(b) for b in boxes) if (np.asarray(c)[:, :, 3] > 0).any()]
    return cells if len(cells) > 1 else [f]


def representative(img: Image.Image, path: str | None = None) -> tuple[Image.Image, int]:
    """시트면 프레임을 나누고 불투명 픽셀이 가장 많은 프레임을 대표로 쓴다. 반환: (대표 이미지, 프레임 수)
    - 가로 한 줄 시트(가로 ≥ 세로×2.5): 기존 방식 그대로 투명 세로줄로 자름
    - 여러 줄 격자 시트: 파일명 프레임 크기 또는 투명 가로·세로줄로 자름 (12/18 추가)
    - 글자표·타일셋은 통째로
    - (12/20) 두 줄 이상 시트는 격자로, 틈 없이 붙은 칸은 그림 밀도로 나눔. 이펙트 폴더는 제외(fx-4 고리가 깨짐)"""
    if path and any(k in Path(path).name.lower() for k in KEEP_WHOLE):
        return img, 1
    import re
    named = bool(path and re.search(r"\d+x\d+", Path(path).stem))  # 파일명에 프레임 크기가 있으면 그걸 먼저 믿음
    strip = img.width >= img.height * 2.5 and not named
    frames = [img]
    is_fx = bool(path and re.search(r"/(fx|effects?|particles)/", "/" + path.lower()))
    if strip and STRIP_MODE == "bright" and not is_fx and len(_bands((np.asarray(img)[:, :, 3] > 0).any(axis=1))) > 1:
        strip = False  # 가로로 길어도 투명한 가로줄로 나뉘는 두 줄 이상 시트면 격자로 처리 (12/20)
    if strip and STRIP_MODE == "bright":
        frames = square_cells(img)
    if strip and len(frames) == 1:
        frames = split_frames(img)
    grid = len(frames) == 1
    if grid:
        frames = split_grid(img, path)
    if grid and len(frames) == 1 and STRIP_MODE == "bright" and path and path.startswith(TILE16_DIRS):
        frames = tile16_cells(img)
    frames = [g for f in frames for g in _split_touching(f)]
    if STRIP_MODE == "bright" and not is_fx:
        # 틈 없이 붙은 칸: 옆으로 길면 세로선으로, 위아래로 길면 가로선으로 한 번 더 나눠 봄 (12/20)
        more = []
        for f in frames:
            if f.width >= f.height * 1.6:
                more += split_by_density(f, 0)
            elif f.height >= f.width * 1.6:
                more += split_by_density(f, 1)
            else:
                more.append(f)
        if len(more) > len(frames):
            if len(frames) == 1:
                grid = True
            frames = more
    if len(frames) == 1:
        return img, 1
    if grid:
        # 격자 시트는 첫 칸(보통 기본 자세)을 대표로. 불투명 픽셀 최대로 고르면 공격 이펙트 프레임이 뽑힘
        return frames[0], len(frames)
    if STRIP_MODE == "bright":
        best = max(frames, key=brightness_score)
    else:
        best = max(frames, key=lambda f: int((np.asarray(f)[:, :, 3] > 0).sum()))
    return best, len(frames)


def to_clip_input(img: Image.Image, upscale: bool = True, size: int = 224,
                  bg=(128, 128, 128)) -> Image.Image:
    """투명 배경을 단색으로 채우고, 정사각형 캔버스 가운데에 놓는다.
    upscale=True면 도트가 뭉개지지 않게 NEAREST로 키운다 (실험 ②: 원본 크기 vs 확대)."""
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    if upscale:
        k = max(1, (size - 16) // max(img.width, img.height))
        img = img.resize((img.width * k, img.height * k), Image.NEAREST)
    side = max(img.width, img.height, size if upscale else 1)
    canvas = Image.new("RGBA", (side, side), bg + (255,))
    canvas.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
    return canvas.convert("RGB")


# ---------- 인코더 ----------
# 이미지·영어: clip-ViT-B-32 / 한국어 등 다국어 텍스트: clip-ViT-B-32-multilingual-v1 (이미지 좌표계가 같음)
IMAGE_MODEL = "clip-ViT-B-32"
TEXT_MODELS = {
    "clip": "clip-ViT-B-32",
    "multilingual": "sentence-transformers/clip-ViT-B-32-multilingual-v1",
}
# (12/20) 모델 바꿔 보기: 학습 없이 더 큰 CLIP으로 갈아 끼움. 인덱스마다 어떤 모델로 만들었는지 {name}_model.txt에 적어 둠
MODELS = {"b32": "clip-ViT-B-32", "l14": "clip-ViT-L-14",
          # (09:30) 모델 비교 계속: SigLIP2 = 구글의 CLIP 개선판, 여러 언어로 학습 → 한국어를 번역 없이 넣어 볼 수도 있음
          "sig2_b": "google/siglip2-base-patch16-224",
          "sig2_l": "google/siglip2-large-patch16-256",
          "sig2_so": "google/siglip2-so400m-patch14-384"}


def use_model(key: str) -> None:
    """이미지·영어 텍스트 모델을 함께 바꿈 (같은 CLIP이어야 같은 공간). 다국어 모델은 B-32 전용"""
    global IMAGE_MODEL
    IMAGE_MODEL = MODELS[key]
    TEXT_MODELS["clip"] = MODELS[key]


def _feat(f) -> np.ndarray:
    """transformers 새 버전은 get_*_features가 텐서 대신 출력 객체를 돌려줌 → pooler_output(=정렬된 임베딩)을 꺼냄"""
    if not hasattr(f, "float"):
        f = f.pooler_output
    return f.float().cpu().numpy()


class Encoder:
    def __init__(self, text_model: str = "clip", fake: bool = False):
        self.fake = fake
        if fake:  # 모델 없이 흐름만 점검할 때
            return
        if IMAGE_MODEL.startswith("google/"):
            self._hf_load(IMAGE_MODEL)
            return
        self.hf = None
        from sentence_transformers import SentenceTransformer
        self.img_model = SentenceTransformer(IMAGE_MODEL)
        name = TEXT_MODELS[text_model]
        self.txt_model = self.img_model if name == IMAGE_MODEL else SentenceTransformer(name)

    def _hf_load(self, name: str) -> None:
        import torch
        from transformers import AutoModel, AutoProcessor
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"[모델] {name} · 장치 {self.dev}")
        self.hf = AutoModel.from_pretrained(name, dtype=torch.float16 if self.dev == "cuda" else torch.float32).to(self.dev).eval()
        self.proc = AutoProcessor.from_pretrained(name)

    def _hf_images(self, imgs) -> np.ndarray:
        import torch
        out = []
        for i in range(0, len(imgs), 16):
            x = self.proc(images=imgs[i:i + 16], return_tensors="pt").to(self.dev)
            with torch.no_grad():
                f = self.hf.get_image_features(**{k: v.to(self.hf.dtype) if v.is_floating_point() else v for k, v in x.items()})
            out.append(_feat(f))
            print(f"\r  그림 {min(i + 16, len(imgs))}/{len(imgs)}", end="")
        print()
        return np.concatenate(out)

    def _hf_texts(self, texts) -> np.ndarray:
        import torch
        x = self.proc(text=[t.lower() for t in texts], padding="max_length", max_length=64,
                      truncation=True, return_tensors="pt").to(self.dev)
        with torch.no_grad():
            f = self.hf.get_text_features(**x)
        return _feat(f)

    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    def images(self, imgs: list[Image.Image]) -> np.ndarray:
        if self.fake:
            return self._norm(np.stack([_fake_vec(np.asarray(i.resize((8, 8))).tobytes()) for i in imgs]))
        if getattr(self, "hf", None) is not None:
            return self._norm(self._hf_images(imgs))
        return self._norm(self.img_model.encode(imgs, batch_size=32, convert_to_numpy=True, show_progress_bar=True))

    def texts(self, texts: list[str]) -> np.ndarray:
        if self.fake:
            return self._norm(np.stack([_fake_vec(t.encode()) for t in texts]))
        if getattr(self, "hf", None) is not None:
            return self._norm(self._hf_texts(texts))
        return self._norm(self.txt_model.encode(texts, convert_to_numpy=True))


def _fake_vec(b: bytes, dim: int = 512) -> np.ndarray:
    seed = int(hashlib.md5(b).hexdigest()[:8], 16)
    return np.random.default_rng(seed).standard_normal(dim).astype(np.float32)
