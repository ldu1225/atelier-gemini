"""Models, limits and enriched luxury sample wardrobe for Atelier Gemini v12.0."""

from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
ASSETS_DIR = FRONTEND_DIR / "assets"

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
GLOBAL_LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global").strip() or "global"
US_CENTRAL_LOCATION = os.environ.get("VERTEX_AI_LOCATION", "us-central1").strip() or "us-central1"
GCLOUD_ACCOUNT = os.environ.get("GCLOUD_ACCOUNT", "").strip()
GEMINI_API_KEY_SECRET = os.environ.get("GEMINI_API_KEY_SECRET", "").strip()
PUBLIC_APP_URL = os.environ.get("PUBLIC_APP_URL", "").strip().rstrip("/")

# Newest generation only. On failure the same model is retried; there is no fallback to an older one.
TEXT_PRIMARY_MODEL = "gemini-4-hydrogen"      # trend analysis, complex reasoning
TEXT_FAST_MODEL = "gemini-helium"             # product search, visual QA, detection, sizing
TEXT_FALLBACK_MODELS = ("gemini-helium", "gemini-4-neon")
IMAGE_PRIMARY_MODEL = "gemini-nano-banana-3"  # try-on, mannequin, 360 views, product photos
LIVE_PRIMARY_MODEL = "gemini-live-1"
EMBED_MODEL = "gemini-embedding-2"            # fashion library search
EMBED_DIM = 768
MOTION_MODEL = "gemini-omni-1.2-flash"        # living avatar: idle loop + full turn
MOTION_RESOLUTION = os.environ.get("MOTION_RESOLUTION", "720p").strip()  # 1080p is sharper but ~20 s slower and 1.5x the price
MOTION_CACHE_BUCKET = os.environ.get("MOTION_CACHE_BUCKET", "").strip()

MAX_IMAGE_BYTES = 7 * 1024 * 1024  # 7 MB
ALLOWED_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})

CATEGORIES = ("top", "outer", "bottom", "dress", "legwear", "shoes", "accessory")
LAYER_ORDER = {"legwear": 0, "dress": 1, "bottom": 2, "top": 3, "outer": 4, "shoes": 5, "accessory": 6}
ACCESSORY_SLOTS = ("headwear", "neckwear", "eyewear", "bag", "wrist", "waist", "earrings", "other")
BODY_SLOTS = ("top", "outer", "bottom", "dress", "legwear", "shoes", *ACCESSORY_SLOTS)
MAX_WORN_SLOTS = len(BODY_SLOTS) - 1  # 13 simultaneous distinct slots (dress mutually excludes top+bottom)
STYLES_BY_SLOT: dict[str, tuple[str, ...]] = {
    "outer": ("auto", "open", "closed", "draped"),
    "top": ("auto", "tucked", "untucked"),
    "bag": ("auto", "left_hand", "right_hand", "left_shoulder", "right_shoulder", "crossbody"),
}
VALID_STYLES: frozenset[str] = frozenset(s for vals in STYLES_BY_SLOT.values() for s in vals)

# Optional unpacked/published Chrome extension ID (32 lowercase a-p chars) allowed in CSP frame-ancestors.
EXTENSION_ID = os.environ.get("EXTENSION_ID", "").strip().lower()

# Optional outbound SMTP for emailing looks/lists (allowlist is mandatory on public Cloud Run to prevent open relay).
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").strip()
SMTP_FROM = (os.environ.get("SMTP_FROM", "") or SMTP_USER).strip()
EMAIL_ALLOWED_RECIPIENTS = frozenset(
    addr.strip().lower() for addr in os.environ.get("EMAIL_ALLOWED_RECIPIENTS", "").split(",") if addr.strip()
)
EMAIL_CONFIGURED = bool(SMTP_HOST and SMTP_FROM and EMAIL_ALLOWED_RECIPIENTS)

_MODELS = [
    ("model_host", "기본 남성 모델", True, {
        "gender_presentation": "남성",
        "skin_tone": "건강한 내추럴 베이지",
        "personal_color": "뉴트럴 웜",
        "hair_style": "앞머리를 옆으로 넘긴 짧은 블랙 헤어",
        "build_summary": "어깨가 반듯한 표준 체형",
        "base_outfit": "plain white short-sleeve crewneck t-shirt tucked in, dark brown leather belt, straight medium-blue jeans, white leather sneakers (NO jacket, NO coat)",
    }),
    ("model_muse", "기본 여성 모델", True, {
        "gender_presentation": "여성",
        "skin_tone": "건강한 내추럴 웜 베이지",
        "personal_color": "뉴트럴 웜",
        "hair_style": "한쪽 귀 뒤로 자연스럽게 넘긴 다크 브라운 롱 스트레이트 헤어",
        "build_summary": "균형 잡힌 슬림 체형",
        "base_outfit": "plain white short-sleeve crewneck t-shirt tucked in, slim brown leather belt, straight medium-blue jeans, white leather sneakers (NO jacket, NO coat)",
    }),
    ("model_warm", "샘플 모델 1", True, {
        "gender_presentation": "여성",
        "skin_tone": "밝은 웜톤 아이보리",
        "personal_color": "봄 웜 라이트",
        "hair_style": "어깨 길이 다크 브라운 C컬 단발",
        "build_summary": "균형 잡힌 표준 체형",
        "base_outfit": "white short-sleeve crewneck t-shirt, beige straight trousers, and tan leather loafers (NO jacket, NO coat)",
    }),
    ("model_cool", "샘플 모델 2", True, {
        "gender_presentation": "여성",
        "skin_tone": "맑은 쿨톤 페어",
        "personal_color": "겨울 쿨 클리어",
        "hair_style": "턱선 길이 블랙 스트레이트 단발",
        "build_summary": "슬림한 직선 체형",
        "base_outfit": "black mock-neck long-sleeve top and charcoal slim jeans (NO jacket, NO coat)",
    }),
    ("model_autumn", "샘플 모델 3", False, {
        "gender_presentation": "여성",
        "skin_tone": "차분한 웜 베이지",
        "personal_color": "가을 웜 뮤트",
        "hair_style": "어깨 아래 자연스러운 브라운 웨이브",
        "build_summary": "우아한 표준 체형",
        "base_outfit": "ivory short-sleeve knit top and taupe tailored trousers (NO jacket, NO coat)",
    }),
    ("model_winter", "샘플 모델 4", False, {
        "gender_presentation": "여성",
        "skin_tone": "깨끗한 쿨 아이보리",
        "personal_color": "여름 쿨 소프트",
        "hair_style": "깔끔하게 묶은 블랙 로우번",
        "build_summary": "단정한 슬림 체형",
        "base_outfit": "white sleeveless top and black tailored trousers (NO jacket, NO coat)",
    }),
]

# (id, name, category, color, brand, price, retailer, page)
_GARMENTS = [
    ("01_tweed_jacket", "아이보리 트위드 재킷", "outer", "아이보리", "Chanel", "8,900,000원", "샤넬 부티크", "https://www.chanel.com/kr/fashion/"),
    ("13_cream_turtleneck", "크림 캐시미어 터틀넥", "top", "크림", "Loro Piana", "2,450,000원", "로로피아나 공식몰", "https://kr.loropiana.com/"),
    ("06_champagne_gala", "샴페인 새틴 드레스", "dress", "샴페인 골드", "Dior", "7,400,000원", "디올 공식 온라인 스토어", "https://www.dior.com/ko_kr/fashion"),
    ("02_butter_trench", "버터 옐로 트렌치코트", "outer", "버터 옐로", "Burberry", "3,850,000원", "버버리 공식몰", "https://kr.burberry.com/"),
    ("17_ivory_wide", "아이보리 와이드 팬츠", "bottom", "아이보리", "The Row", "1,890,000원", "마이테레사", "https://www.mytheresa.com/"),
    ("03_sheer_blouse", "핑크 오간자 리본 블라우스", "top", "파우더 핑크", "Valentino", "2,680,000원", "발렌티노 공식몰", "https://www.valentino.com/"),
    ("11_emerald_wrapcoat", "에메랄드 랩 코트", "outer", "에메랄드", "Max Mara", "4,950,000원", "막스마라 공식몰", "https://kr.maxmara.com/"),
    ("08_skyblue_shirtdress", "스카이블루 셔츠 원피스", "dress", "스카이블루", "Ralph Lauren", "1,650,000원", "랄프로렌 공식몰", "https://www.ralphlauren.co.kr/"),
    ("18_indigo_jeans", "인디고 스트레이트 데님", "bottom", "인디고", "Celine", "1,450,000원", "셀린느 공식몰", "https://www.celine.com/"),
    ("04_navy_blazer", "네이비 더블 블레이저", "outer", "네이비", "Saint Laurent", "4,650,000원", "생로랑 공식몰", "https://www.ysl.com/ko-kr"),
    ("14_white_shirt", "화이트 포플린 셔츠", "top", "화이트", "Toteme", "580,000원", "토템 공식몰", "https://toteme.com/"),
    ("05_sage_dress", "세이지 실크 원피스", "dress", "세이지", "Lemaire", "1,980,000원", "르메르 공식몰", "https://www.lemaire.fr/"),
    ("07_camel_cashmere", "카멜 캐시미어 가디건", "outer", "카멜", "Brunello Cucinelli", "3,620,000원", "브루넬로 쿠치넬리", "https://shop.brunellocucinelli.com/"),
    ("19_black_skirt", "블랙 플리츠 미디 스커트", "bottom", "블랙", "Prada", "2,850,000원", "프라다 공식몰", "https://www.prada.com/kr/ko.html"),
    ("09_coral_linen_jacket", "코랄 리넨 재킷", "outer", "코랄", "Gabriela Hearst", "3,280,000원", "네타포르테", "https://www.net-a-porter.com/"),
    ("15_black_blouse", "블랙 실크 블라우스", "top", "블랙", "Bottega Veneta", "2,150,000원", "보테가 베네타 공식몰", "https://www.bottegaveneta.com/"),
    ("12_pearl_ivory_cape", "펄 아이보리 케이프 드레스", "dress", "펄 아이보리", "Givenchy", "5,400,000원", "지방시 공식몰", "https://www.givenchy.com/"),
    ("10_burgundy_velvet", "버건디 벨벳 재킷", "outer", "버건디", "Tom Ford", "6,200,000원", "톰포드 부티크", "https://www.tomfordfashion.com/"),
    ("20_camel_skirt", "카멜 새틴 스커트", "bottom", "카멜", "Max Mara", "1,420,000원", "막스마라 공식몰", "https://kr.maxmara.com/"),
    ("16_breton_tee", "스트라이프 니트 톱", "top", "네이비 스트라이프", "Celine", "1,350,000원", "셀린느 공식몰", "https://www.celine.com/"),
    ("21_white_sneakers", "화이트 레더 스니커즈", "shoes", "화이트", "Loro Piana", "1,380,000원", "로로피아나 공식몰", "https://kr.loropiana.com/"),
    ("22_black_slingback", "블랙 슬링백", "shoes", "블랙", "Dior", "1,550,000원", "디올 공식 온라인 스토어", "https://www.dior.com/ko_kr/fashion"),
    ("23_tan_loafers", "탄 레더 로퍼", "shoes", "탄", "Hermes", "1,780,000원", "에르메스 공식몰", "https://www.hermes.com/kr/ko/"),
    ("24_cartier_watch", "탱크 루이 골드 워치", "accessory", "옐로 골드", "Cartier", "18,900,000원", "까르띠에 공식몰", "https://www.cartier.com/ko-kr/"),
    ("25_hermes_kelly", "켈리 28 에토프 백", "accessory", "에토프", "Hermes", "19,500,000원", "에르메스 부티크", "https://www.hermes.com/kr/ko/"),
    ("26_lp_cap", "캐시미어 베이스볼 캡", "accessory", "오트밀 베이지", "Loro Piana", "1,120,000원", "로로피아나 공식몰", "https://kr.loropiana.com/"),
    ("27_hermes_scarf", "카레 90 실크 스카프", "accessory", "아이보리 골드", "Hermes", "790,000원", "에르메스 공식몰", "https://www.hermes.com/kr/ko/"),
    ("28_celine_sunglasses", "트리옹프 01 선글라스", "accessory", "블랙 골드", "Celine", "750,000원", "셀린느 공식몰", "https://www.celine.com/"),
]

_GARMENT_ACC_SLOTS = {
    "24_cartier_watch": "wrist",
    "25_hermes_kelly": "bag",
    "26_lp_cap": "headwear",
    "27_hermes_scarf": "neckwear",
    "28_celine_sunglasses": "eyewear",
}

# Real products with the price and shop page found on the build date (scratch search, 2026-12-26).
_MENS = json.loads((Path(__file__).resolve().parent / "data" / "mens_closet.json").read_text(encoding="utf-8"))
_GARMENTS = [tuple(g[k] for k in ("id", "name", "category", "color", "brand", "price", "retailer", "page")) for g in _MENS] + _GARMENTS
_GARMENT_ACC_SLOTS |= {g["id"]: g["acc_slot"] for g in _MENS if g["acc_slot"]}
_UNISEX = {"13_cream_turtleneck", "18_indigo_jeans", "21_white_sneakers", "24_cartier_watch", "26_lp_cap", "28_celine_sunglasses"}

MODELS_CATALOG = [
    {
        "id": mid,
        "name": name,
        "full_body": full,
        "appearance": appearance,
        "photo": f"/assets/models/{mid}.jpg",
        "cutout": f"/assets/cut/{mid}.webp",
        "rel_path": f"models/{mid}.jpg",
    }
    for mid, name, full, appearance in _MODELS
]

GARMENTS_CATALOG = [
    {
        "id": gid,
        "name": name,
        "category": cat,
        "slot": _GARMENT_ACC_SLOTS.get(gid, cat) if cat == "accessory" else cat,
        "color": color,
        "brand": brand,
        "price": price,
        "retailer": retailer,
        "page": page,
        "acc_slot": _GARMENT_ACC_SLOTS.get(gid, ""),
        "for": "남성" if gid.startswith("m") else "" if gid in _UNISEX else "여성",
        "image": f"/assets/garments/{gid}.jpg",
        "cutout": f"/assets/cut/{gid}.webp",
        "rel_path": f"garments/{gid}.jpg",
    }
    for gid, name, cat, color, brand, price, retailer, page in _GARMENTS
]

MODELS_BY_ID = {m["id"]: m for m in MODELS_CATALOG}
GARMENTS_BY_ID = {g["id"]: g for g in GARMENTS_CATALOG}

# Curated 3-piece outfits pre-rendered (2K still + 5 motions) in GCS for instant 1-click try-on.
PRESET_LOOKS = [
    {"id": "host_paris_coat", "model_id": "model_host", "title": "파리 만찬 코트 룩", "items": ["m02_camel_coat", "m05_grey_turtleneck", "m08_charcoal_trousers"], "photo": "/assets/presets/host_paris_coat.jpg"},
    {"id": "host_navy_blazer", "model_id": "model_host", "title": "올드머니 블레이저 룩", "items": ["m03_navy_blazer", "m06_oxford_shirt", "m09_beige_chino"], "photo": "/assets/presets/host_navy_blazer.jpg"},
    {"id": "host_suede_casual", "model_id": "model_host", "title": "주말 스웨이드 룩", "items": ["m04_suede_bomber", "m07_burgundy_knit", "m08_charcoal_trousers"], "photo": "/assets/presets/host_suede_casual.jpg"},
    {"id": "host_milan_winter", "model_id": "model_host", "title": "밀라노 톤온톤 코트 룩", "items": ["m02_camel_coat", "13_cream_turtleneck", "m09_beige_chino"], "photo": "/assets/presets/host_milan_winter.jpg"},
    {"id": "host_seoul_smart", "model_id": "model_host", "title": "서울 이브닝 스마트 룩", "items": ["m03_navy_blazer", "m05_grey_turtleneck", "m08_charcoal_trousers"], "photo": "/assets/presets/host_seoul_smart.jpg"},
    {"id": "host_riviera_denim", "model_id": "model_host", "title": "리비에라 데님 룩", "items": ["m04_suede_bomber", "13_cream_turtleneck", "18_indigo_jeans"], "photo": "/assets/presets/host_riviera_denim.jpg"},
    {"id": "muse_paris_trench", "model_id": "model_muse", "title": "파리 트렌치 시크 룩", "items": ["02_butter_trench", "13_cream_turtleneck", "17_ivory_wide"], "photo": "/assets/presets/muse_paris_trench.jpg"},
    {"id": "muse_tweed_classic", "model_id": "model_muse", "title": "클래식 트위드 룩", "items": ["01_tweed_jacket", "03_sheer_blouse", "19_black_skirt"], "photo": "/assets/presets/muse_tweed_classic.jpg"},
    {"id": "muse_office_navy", "model_id": "model_muse", "title": "서울 오피스 네이비 룩", "items": ["04_navy_blazer", "14_white_shirt", "17_ivory_wide"], "photo": "/assets/presets/muse_office_navy.jpg"},
    {"id": "muse_champagne_gala", "model_id": "model_muse", "title": "샴페인 갈라 이브닝 룩", "items": ["06_champagne_gala", "22_black_slingback", "25_hermes_kelly"], "photo": "/assets/presets/muse_champagne_gala.jpg"},
    {"id": "muse_camel_autumn", "model_id": "model_muse", "title": "카멜 캐시미어 어텀 룩", "items": ["07_camel_cashmere", "15_black_blouse", "20_camel_skirt"], "photo": "/assets/presets/muse_camel_autumn.jpg"},
    {"id": "muse_velvet_dinner", "model_id": "model_muse", "title": "버건디 벨벳 디너 룩", "items": ["10_burgundy_velvet", "15_black_blouse", "18_indigo_jeans"], "photo": "/assets/presets/muse_velvet_dinner.jpg"},
]
