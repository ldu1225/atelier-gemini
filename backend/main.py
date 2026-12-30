"""Atelier Gemini v12:
- Flagship 2K Nano Banana 3 rendering (mannequin, try-on, 360° turntable & Seolhyun back-glance pose)
- Mandatory Gemini Helium (~1.3s) Visual QA Verification Gate BEFORE exposing any fitted image or angle
- Canonical body-slot metadata enabling up to 12 simultaneous items (zero cross-slot deletion)
- Full closet item deletion (+ restore defaults) across desktop & mobile
- Mobile PWA Showcase Mode + Desktop QR Code Launcher + Resilient Gemini Live 1 Stylist
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import html
import io
import json
import logging
import re
import smtplib
import threading
import time
import zipfile
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager
from email.message import EmailMessage
from typing import Annotated, Any, Callable
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from backend.config import (
    ACCESSORY_SLOTS,
    ASSETS_DIR,
    BASE_DIR,
    BODY_SLOTS,
    CATEGORIES,
    EMAIL_ALLOWED_RECIPIENTS,
    EMAIL_CONFIGURED,
    EXTENSION_ID,
    FRONTEND_DIR,
    GARMENTS_BY_ID,
    GARMENTS_CATALOG,
    IMAGE_PRIMARY_MODEL,
    LAYER_ORDER,
    LIVE_PRIMARY_MODEL,
    MAX_IMAGE_BYTES,
    MAX_WORN_SLOTS,
    MODELS_BY_ID,
    MODELS_CATALOG,
    PRESET_LOOKS,
    PROJECT_ID,
    PUBLIC_APP_URL,
    SMTP_FROM,
    SMTP_HOST,
    SMTP_PASS,
    SMTP_PORT,
    SMTP_USER,
    STYLES_BY_SLOT,
    TEXT_FAST_MODEL,
    TEXT_PRIMARY_MODEL,
)
from backend.services import design_studio, fashion_ai, imaging, loop_watch, motion, weather, web_fetch
from backend.services.live_bridge import handle_live_websocket

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("atelier.main")

EXTENSION_DIR = BASE_DIR / "extension"
HOST_SPIN = json.loads((ASSETS_DIR / "host" / "spin.json").read_text(encoding="utf-8"))
BOXES = json.loads((ASSETS_DIR / "cut" / "boxes.json").read_text(encoding="utf-8"))

_VALID_EXTENSION_ID = EXTENSION_ID if re.fullmatch(r"[a-p]{32}", EXTENSION_ID) else ""
_EXTENSION_APP_PLACEHOLDER = 'const APP = "https://YOUR_CLOUD_RUN_URL";'
_CONCRETE_BAG_STYLES = frozenset(s for s in STYLES_BY_SLOT["bag"] if s != "auto")


def _safe_public_origin(raw: str) -> str:
    if not raw or any(ch.isspace() or ord(ch) < 32 for ch in raw):
        return ""
    try:
        sp = urlsplit(raw)
        port = sp.port
    except ValueError:
        return ""
    if not sp.hostname or sp.username or sp.password or not re.fullmatch(r"[a-z0-9.-]+", sp.hostname):
        return ""
    is_local = sp.hostname in ("localhost", "127.0.0.1")
    if sp.scheme == "https" or (sp.scheme == "http" and is_local):
        netloc = f"{sp.hostname}:{port}" if port else sp.hostname
        return f"{sp.scheme}://{netloc}"
    return ""


_PUBLIC_ORIGIN = _safe_public_origin(PUBLIC_APP_URL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=imaging.warm_up, daemon=True).start()
    motion.cache.hydrate_async()
    if PROJECT_ID:
        threading.Thread(target=_warm_trend_boards, daemon=True, name="trend-boards").start()
    watcher = asyncio.create_task(loop_watch.watch_loop())
    yield
    watcher.cancel()


app = FastAPI(title="Atelier Gemini", version="15.0.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    frame_ancestors = f"chrome-extension://{_VALID_EXTENSION_ID}" if _VALID_EXTENSION_ID else "'none'"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "img-src 'self' data: blob:; connect-src 'self' ws: wss:; media-src 'self' blob:; "
        f"frame-ancestors {frame_ancestors}; object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith(("/js/", "/css/")) or request.url.path == "/":
        response.headers["Cache-Control"] = "no-cache"
    else:
        response.headers["Cache-Control"] = "public, max-age=86400"
    return response


_hits: dict[str, deque] = defaultdict(deque)
_ws_active: dict[str, int] = defaultdict(int)
_hits_lock = threading.Lock()
RATE_LIMIT, RATE_WINDOW = 1200, 600
MAX_WS_PER_IP = 12


def rate_limit(request: Request) -> None:
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[-1].strip() or (request.client.host if request.client else "?")
    now = time.monotonic()
    with _hits_lock:
        if len(_hits) > 5000:
            _hits.clear()
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            raise HTTPException(429, "잠시 후 다시 시도해 주세요.")
        q.append(now)


def _run(label: str, fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except (fashion_ai.UserError, web_fetch.FetchError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except (ValueError, OSError) as exc:
        logger.warning("%s rejected: %s", label, exc)
        raise HTTPException(400, "읽을 수 없는 이미지입니다. JPG나 PNG로 다시 시도해 주세요.") from exc
    except Exception as exc:
        logger.exception("%s failed", label)
        raise HTTPException(502, "처리하지 못했습니다. 잠시 후 다시 시도해 주세요.") from exc


def _read(upload: UploadFile) -> bytes:
    raw = upload.file.read(MAX_IMAGE_BYTES * 2 + 1)
    if not raw or len(raw) > MAX_IMAGE_BYTES * 2:
        raise HTTPException(413, "이미지는 14MB 이하만 사용할 수 있습니다.")
    return raw


def _decode(data_url: str, max_bytes: int = MAX_IMAGE_BYTES) -> bytes:
    head, _, b64 = data_url.partition(",")
    if not head.startswith("data:image/") or ";base64" not in head:
        raise HTTPException(400, "잘못된 이미지 형식입니다.")
    try:
        raw = base64.b64decode(b64, validate=True)
    except binascii.Error as exc:
        raise HTTPException(400, "잘못된 이미지 형식입니다.") from exc
    if not raw or len(raw) > max_bytes:
        raise HTTPException(413, "이미지 용량이 허용 범위를 초과했습니다.")
    return raw


IMAGE_FIELD = Field(max_length=MAX_IMAGE_BYTES * 2)
FaceRefDataUrl = Annotated[str, Field(max_length=2 * 1024 * 1024)]


class AppearanceProfile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    gender_presentation: str = Field(default="", max_length=32)
    skin_tone: str = Field(default="", max_length=80)
    personal_color: str = Field(default="", max_length=60)
    hair_style: str = Field(default="", max_length=120)
    face_features: str = Field(default="", max_length=120)
    build_summary: str = Field(default="", max_length=120)
    base_outfit: str = Field(default="", max_length=260)


class ExtractRequest(BaseModel):
    crop: str = IMAGE_FIELD
    name: str = Field(max_length=60)
    category: str = Field(max_length=10)
    clean: bool = False


class Layer(BaseModel):
    category: str = Field(max_length=10)
    id: str = Field(default="", max_length=60)
    name: str = Field(default="", max_length=60)
    slot: str = Field(default="", max_length=20)
    acc_slot: str = Field(default="", max_length=20)
    image: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)
    style: str = Field(default="auto", max_length=20)
    visible: bool = True


class TryOnRequest(BaseModel):
    person_id: str = Field(default="", max_length=40)
    person: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)
    face_refs: list[FaceRefDataUrl] = Field(default_factory=list, max_length=3)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)
    layers: list[Layer] = Field(min_length=1, max_length=MAX_WORN_SLOTS)
    allow_existing_outer: bool = False
    film: bool = False  # the customer is waiting for this one: film it as soon as the picture exists
    full_body: bool = True
    visit: str = Field(default="", max_length=40)
    turn: int = Field(default=0, ge=0)


class RequiredItem(BaseModel):
    name: str = Field(default="", max_length=60)
    category: str = Field(default="", max_length=12)
    slot: str = Field(default="", max_length=20)
    style: str = Field(default="auto", max_length=20)


class DetectBagSideRequest(BaseModel):
    photo: str = IMAGE_FIELD
    angle: str = Field(default="0", max_length=24)


class HologramAngleRequest(BaseModel):
    photo: str = IMAGE_FIELD
    angle: str = Field(max_length=24)
    face_refs: list[FaceRefDataUrl] = Field(default_factory=list, max_length=3)
    outfit_summary: str = Field(default="", max_length=260)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)
    has_outer: bool = False
    required_items: list[RequiredItem] = Field(default_factory=list, max_length=MAX_WORN_SLOTS)


class SizeItem(BaseModel):
    name: str = Field(max_length=80)
    category: str = Field(max_length=12)
    brand: str = Field(default="", max_length=40)
    price: str = Field(default="", max_length=30)
    page: str = Field(default="", max_length=500)


class SizeRecommendRequest(BaseModel):
    items: list[SizeItem] = Field(min_length=1, max_length=MAX_WORN_SLOTS)
    height_cm: int | None = Field(default=None, ge=120, le=220)
    weight_kg: int | None = Field(default=None, ge=30, le=180)
    fit_pref: str = Field(default="regular", max_length=16)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)


class TrendAskRequest(BaseModel):
    query: str = Field(default="", max_length=160)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)
    favorites: list[Annotated[str, Field(max_length=24)]] = Field(default_factory=list, max_length=16)


class WebGarmentSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=160)
    category: str = Field(default="", max_length=12)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": app.version,
        "models": {
            "image": IMAGE_PRIMARY_MODEL,
            "image_resolution": "2K",
            "motion": motion.MOTION_MODEL,
            "motion_resolution": motion.MOTION_RESOLUTION,
            "motion_kinds": list(motion.KINDS),
            "motion_cache_gcs": bool(motion.MOTION_CACHE_BUCKET),
            "text": TEXT_PRIMARY_MODEL,
            "text_fast": TEXT_FAST_MODEL,
            "live": LIVE_PRIMARY_MODEL,
        },
        "features": {
            "guided_card_avatar_wizard": True,
            "head_crop_clothing_erased_mannequin": True,
            "appearance_memory": True,
            "zero_ghosting_360": True,
            "per_item_size_recommendation": True,
            "trend_to_closet_with_brands": True,
            "live_web_search_and_wear": True,
            "slim_non_overlapping_card": True,
            "blocked_url_search_resolution": True,
            "live_gangnam_weather": True,
            "accessories_and_legwear": True,
            "gemini_shoe_tryon": True,
            "user_name_gender_memory": True,
            "chat_product_cards": True,
            "accessory_slot_replacement": True,
            "real_product_photo_search": True,
            "no_pedestal_ring": True,
            "live_chat_progress": True,
            "clean_catalog_no_stockings": True,
            "seolhyun_back_glance_pose": True,
            "strict_no_coat_hallucination_lock": True,
            "auto_gliding_layer_tray": True,
            "mobile_pwa_and_qr": True,
            "nano_banana_3_2k_tryon": True,
            "helium_visual_qa_gate": True,
            "unworn_slot_hallucination_lock": True,
            "unlimited_distinct_slot_stacking": True,
            "full_closet_item_deletion": True,
            "voice_take_off": True,
            "search_first_live": True,
            "live_session_resumption": True,
            "social_share_sheet": True,
            "live_share_look": True,
            "browse_items_list": True,
            "adjust_wearing": True,
            "fit_correlation": True,
            "design_studio": True,
            "email_configured": EMAIL_CONFIGURED,
        },
    }


@app.get("/api/weather", dependencies=[Depends(rate_limit)])
def get_weather() -> dict[str, Any]:
    return weather.get_gangnam_weather()


_SEARCH_ENGINE_HOSTS = ("google.", "search.naver.com", "bing.com", "pinterest.", "search.daum.net", "yahoo.")


def _is_search_engine_host(raw: str) -> bool:
    s = (raw or "").strip().lower()
    if not s:
        return False
    try:
        host = (urlsplit(s).hostname or "").lower() if "://" in s else s
    except ValueError:
        return False
    return bool(host) and any(tok in host for tok in _SEARCH_ENGINE_HOSTS)


@app.get("/api/catalog")
def catalog() -> dict[str, Any]:
    hide = {"rel_path"}
    spin = {"model_host": HOST_SPIN}
    return {
        "models": [{k: v for k, v in m.items() if k not in hide} | {"box": BOXES[m["id"]]} | ({"spin": spin[m["id"]]} if m["id"] in spin else {}) for m in MODELS_CATALOG],
        "garments": [{k: v for k, v in g.items() if k not in hide} for g in GARMENTS_CATALOG],
        "presets": PRESET_LOOKS,
        "motion": True,
        "motion_kinds": list(motion.KINDS),
        "extension_origin": f"chrome-extension://{_VALID_EXTENSION_ID}" if _VALID_EXTENSION_ID else "",
        "public_app_url": f"{_PUBLIC_ORIGIN}/" if _PUBLIC_ORIGIN else "",
        "has_mobile_qr": (ASSETS_DIR / "mobile_qr.png").is_file(),
        "email_configured": EMAIL_CONFIGURED,
    }


def _film_base_async(res: dict[str, Any]) -> dict[str, Any]:
    """Start filming a freshly created/uploaded avatar right away (memory-only, never persisted to disk/GCS)."""
    try:
        raw = _decode(res["cutout"])
        box = list(res["box"])
        full = bool(res.get("full_body", True))
        for kind in (motion.CORE_KINDS if full else ("idle",)):
            _film_pool.submit(_film, kind, raw, box, full, [], False, lambda: False)
    except Exception as exc:
        logger.warning("early base film skipped: %s", str(exc)[:120])
    return res


@app.post("/api/person", dependencies=[Depends(rate_limit)])
def person(file: UploadFile = File()) -> dict[str, Any]:
    raw = _read(file)
    return _run("person", lambda: _film_base_async(fashion_ai.prepare_person(raw)))


@app.post("/api/avatar/create", dependencies=[Depends(rate_limit)])
def avatar_create(
    file: UploadFile = File(),
    file_left: UploadFile | None = File(default=None),
    file_right: UploadFile | None = File(default=None),
    mode: str = Form(default="mannequin", max_length=20),
    height_cm: str = Form(default="", max_length=6),
    weight_kg: str = Form(default="", max_length=6),
) -> dict[str, Any]:
    if mode not in {"mannequin", "original"}:
        raise HTTPException(400, "지원하지 않는 아바타 모드입니다.")
    front_raw = _read(file)
    if mode == "original":
        return _run("person", lambda: _film_base_async(fashion_ai.prepare_person(front_raw)))
    left_raw = _read(file_left) if file_left is not None else None
    right_raw = _read(file_right) if file_right is not None else None
    h_val = int(height_cm) if height_cm.isascii() and height_cm.isdigit() and 120 <= int(height_cm) <= 220 else None
    w_val = int(weight_kg) if weight_kg.isascii() and weight_kg.isdigit() and 30 <= int(weight_kg) <= 180 else None
    return _run(
        "mannequin",
        lambda: _film_base_async(fashion_ai.create_mannequin(front_raw, left_raw, right_raw, h_val, w_val)),
    )


@app.post("/api/import/detect", dependencies=[Depends(rate_limit)])
def import_detect(
    file: UploadFile | None = File(default=None),
    url: str = Form(default="", max_length=2000),
    title: str = Form(default="", max_length=200),
    referer: str = Form(default="", max_length=2000),
    page: str = Form(default="", max_length=2000),
    brand: str = Form(default="", max_length=60),
    price: str = Form(default="", max_length=40),
    retailer: str = Form(default="", max_length=60),
    allow_search_fallback: bool = Form(default=True),
) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        if file is not None:
            found = web_fetch.Fetched(image=_read(file))
            items = fashion_ai.detect_garments(found.image, title)
            first = items[0]
            raw_page = page.strip() or referer.strip()
            sanitized_page = "" if _is_search_engine_host(raw_page) else fashion_ai._sanitize_public_url(raw_page, keep_query=True)
            eff_brand = brand.strip() or first.get("brand", "")
            eff_price = fashion_ai.one_price(price) or first.get("price", "")
            eff_retailer = "" if _is_search_engine_host(retailer) else retailer.strip()
            eff_retailer = eff_retailer or first.get("retailer", "")
            if not eff_price or not eff_brand or not eff_retailer:
                meta = fashion_ai.enrich_garment_metadata(
                    first.get("name", ""), eff_brand, title, sanitized_page, eff_price, eff_retailer
                )
                eff_brand = eff_brand or meta.get("brand", "")
                eff_price = eff_price or meta.get("price", "")
                eff_retailer = eff_retailer or meta.get("retailer", "")
                sanitized_page = sanitized_page or meta.get("page", "")
                if not first.get("brand"):
                    first["brand"] = eff_brand
                if not first.get("price"):
                    first["price"] = eff_price
                if not first.get("retailer"):
                    first["retailer"] = eff_retailer
            return {
                "items": items,
                "title": title,
                "brand": eff_brand if len(items) == 1 else "",
                "price": eff_price if len(items) == 1 else "",
                "retailer": eff_retailer if len(items) == 1 else "",
                "page": sanitized_page,
            }
        if not url:
            raise HTTPException(400, "이미지나 링크가 필요합니다.")
        try:
            found = web_fetch.fetch_product(url, referer=referer)
        except web_fetch.FetchError as exc:
            if not (allow_search_fallback and exc.allow_search_fallback and exc.canonical_url):
                raise
            logger.info("Direct fetch declined for %s; resolving via Google Search grounding", exc.canonical_url[:80])
            return fashion_ai.resolve_blocked_product_url(exc.canonical_url)
        items = fashion_ai.detect_garments(found.image, found.title or title)
        first = items[0]
        raw_page = page.strip() or referer.strip() or url
        sanitized_page = "" if _is_search_engine_host(raw_page) else fashion_ai._sanitize_public_url(raw_page, keep_query=True)
        eff_brand = brand.strip() or first.get("brand", "")
        eff_price = price.strip() or found.price or first.get("price", "")
        eff_retailer = "" if _is_search_engine_host(retailer) else retailer.strip()
        eff_retailer = eff_retailer or first.get("retailer", "")
        if not eff_price or not eff_brand or not eff_retailer:
            meta = fashion_ai.enrich_garment_metadata(
                first.get("name", ""), eff_brand, found.title or title, sanitized_page, eff_price, eff_retailer
            )
            eff_brand = eff_brand or meta.get("brand", "")
            eff_price = eff_price or meta.get("price", "")
            eff_retailer = eff_retailer or meta.get("retailer", "")
            sanitized_page = sanitized_page or meta.get("page", "")
            if not first.get("brand"):
                first["brand"] = eff_brand
            if not first.get("price"):
                first["price"] = eff_price
            if not first.get("retailer"):
                first["retailer"] = eff_retailer
        return {
            "items": items,
            "title": found.title or title,
            "brand": eff_brand if len(items) == 1 else "",
            "price": eff_price if len(items) == 1 else "",
            "retailer": eff_retailer if len(items) == 1 else "",
            "page": sanitized_page,
        }

    return _run("detect", work)


@app.post("/api/import/extract", dependencies=[Depends(rate_limit)])
def import_extract(req: ExtractRequest) -> dict[str, Any]:
    if req.category not in CATEGORIES:
        raise HTTPException(400, "지원하지 않는 종류입니다.")
    raw = _decode(req.crop)
    return _run("extract", lambda: fashion_ai.extract_garment(raw, req.name, req.category, req.clean))


@app.post("/api/import/search", dependencies=[Depends(rate_limit)])
def import_search(req: WebGarmentSearchRequest) -> dict[str, Any]:
    if req.category and req.category not in CATEGORIES:
        raise HTTPException(400, "지원하지 않는 종류입니다.")
    return _run(
        "search_garment",
        lambda: fashion_ai.search_and_create_garment(req.query, req.category, req.appearance.model_dump()),
    )


@app.post("/api/tryon", dependencies=[Depends(rate_limit)])
def tryon(req: TryOnRequest) -> dict[str, Any]:
    if req.person:
        person_raw = _decode(req.person)
    elif req.person_id in MODELS_BY_ID:
        person_raw = (ASSETS_DIR / MODELS_BY_ID[req.person_id]["rel_path"]).read_bytes()
    else:
        raise HTTPException(400, "내 마네킹을 먼저 골라 주세요.")

    face_raws = [_decode(f, max_bytes=1_500_000) for f in req.face_refs if f]
    items: list[dict[str, Any]] = []
    for layer in sorted((l for l in req.layers if l.visible), key=lambda l: LAYER_ORDER.get(l.category, 9)):
        if layer.category not in CATEGORIES:
            raise HTTPException(400, "지원하지 않는 종류입니다.")
        if layer.acc_slot and layer.acc_slot not in ACCESSORY_SLOTS:
            raise HTTPException(400, "지원하지 않는 액세서리 부위입니다.")
        if layer.slot and layer.slot not in BODY_SLOTS:
            raise HTTPException(400, "지원하지 않는 착용 부위입니다.")
        if layer.id in GARMENTS_BY_ID:
            g_meta = GARMENTS_BY_ID[layer.id]
            raw = (ASSETS_DIR / g_meta["rel_path"]).read_bytes()
            name = g_meta["name"]
            category = g_meta["category"]
            acc_slot = g_meta.get("acc_slot", "")
            slot = g_meta.get("slot", acc_slot or category)
        elif layer.image:
            raw = _decode(layer.image)
            name = layer.name or layer.category
            category = layer.category
            if category == "accessory":
                acc_slot = layer.acc_slot or (layer.slot if layer.slot in ACCESSORY_SLOTS else "")
                slot = acc_slot or fashion_ai.infer_accessory_slot(name)
            else:
                acc_slot = ""
                slot = category
        else:
            raise HTTPException(400, "옷 정보를 찾을 수 없습니다.")
        if layer.style not in STYLES_BY_SLOT.get(slot, ("auto",)):
            raise HTTPException(400, "지원하지 않는 스타일 옵션입니다.")
        items.append({"raw": raw, "category": category, "name": name, "slot": slot, "acc_slot": acc_slot, "style": layer.style})

    if not items:
        raise HTTPException(400, "표시할 옷을 하나 이상 선택해 주세요.")
    def _is_public_layer(l: Layer) -> bool:
        if l.id in GARMENTS_BY_ID:
            return True
        return bool(l.image) and motion.cache.get(motion.digest("pubgarment", l.image)) is not None

    public = not req.person and not face_raws and all(_is_public_layer(l) for l in req.layers if l.visible)
    key = motion.digest(
        "tryon", person_raw, *face_raws, req.allow_existing_outer,
        *[part for i in items for part in (i["raw"], i["category"], i["slot"], i["style"])],
    )

    visit_id = req.visit.strip()
    if req.film and visit_id:
        motion.visits.note(visit_id, req.turn)

    def _is_current() -> bool:
        return True if not visit_id else motion.visits.current(visit_id, req.turn)

    def work() -> dict[str, Any]:
        t0 = time.monotonic()
        hit = motion.cache.get(key)
        if hit:
            cached_data = json.loads(hit[0])
            cached_data.setdefault("bag_side", "")
            cached_data.setdefault("resolved_styles", {})
            return {**cached_data, "cached": True, "server_s": round(time.monotonic() - t0, 2)}

        def film_early(cutout: str, box: list[float], bag_side: str = "") -> None:
            if not req.film or not _is_current():
                return  # a guess drawn ahead of time, or the customer has already picked something else
            raw = _decode(cutout)
            wanted = [
                {"name": i["name"], "category": i["category"], "slot": i["slot"], "style": i["style"]}
                for i in items
            ]
            outer = any(i["category"] == "outer" for i in items)
            eff_bag_side = _resolve_motion_bag_side(bag_side, wanted)
            for kind in motion.CORE_KINDS if req.full_body else ("idle",):
                def _run_film(k: str = kind) -> None:
                    if not _is_current():
                        return
                    _film(k, raw, box, req.full_body, wanted, outer, lambda: public, bag_side=eff_bag_side)

                _film_pool.submit(_run_film)

        def render() -> dict[str, Any]:
            result = fashion_ai.try_on(
                person_raw,
                items,
                face_raws,
                req.appearance.model_dump(),
                req.allow_existing_outer,
                on_candidate=None,
                is_current=_is_current,
            )
            if result["verified"]:
                motion.cache.put(key, json.dumps(result).encode(), {}, public)
                if public:  # lets the matching clips be kept on disk as well
                    motion.cache.put(motion.digest("public", result["cutout"]), b"1", {}, True)
                box = result.get("box") or []
                if len(box) == 4 and box[3] <= 0.985:
                    film_early(result["cutout"], box, str(result.get("bag_side") or ""))
            return result

        return {**motion.cache.once(key, render), "cached": False, "server_s": round(time.monotonic() - t0, 2)}

    return _run("tryon", work)


@app.post("/api/detect-bag-side", dependencies=[Depends(rate_limit)])
def detect_bag_side(req: DetectBagSideRequest) -> dict[str, str]:
    if req.angle != "0" and req.angle not in fashion_ai.HOLOGRAM_ANGLES and req.angle not in fashion_ai.MOTION_POSES:
        raise HTTPException(400, "지원하지 않는 각도입니다.")
    raw = _decode(req.photo)
    return _run("detect_bag_side", lambda: {"bag_side": fashion_ai.detect_bag_side(raw, req.angle)})


class MotionRequest(BaseModel):
    kind: str = Field(max_length=8)
    person_id: str = Field(default="", max_length=40)
    cutout: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)
    box: list[float] = Field(default_factory=list, max_length=4)
    full_body: bool = True
    has_outer: bool = False
    required_items: list[RequiredItem] = Field(default_factory=list, max_length=MAX_WORN_SLOTS)
    bag_side: str = Field(default="", max_length=24)
    cached_only: bool = False
    again: bool = False  # the previous take was not a clean full turn; film it once more


Take = tuple[bytes, dict[str, Any]]


def _normalize_bag_side(bag_side: str) -> str:
    s = (bag_side or "").strip().lower()
    return s if s in _CONCRETE_BAG_STYLES else ""


def _item_slot(item: dict[str, Any]) -> str:
    slot = str(item.get("slot") or "").strip()
    if slot:
        return slot
    cat = str(item.get("category") or "").strip()
    if cat == "accessory":
        return fashion_ai.infer_accessory_slot(str(item.get("name") or ""))
    return cat


def _resolve_motion_bag_side(bag_side: str, items: list[dict[str, Any]]) -> str:
    eff = _normalize_bag_side(bag_side)
    if eff:
        return eff
    for it in items:
        if _item_slot(it) == "bag":
            eff = _normalize_bag_side(str(it.get("style") or ""))
            if eff:
                return eff
    return ""


def _is_good_take(take: Take | None) -> bool:
    return bool(take and take[1].get("ok") is True and take[1].get("dressed") is not False)


def _clip_key(kind: str, raw: bytes, bag_side: str = "") -> str:
    bs = _normalize_bag_side(bag_side)
    if not bs:
        return motion.digest("clip", motion.MOTION_RESOLUTION, kind, raw)
    return motion.digest("clip", motion.MOTION_RESOLUTION, kind, raw, bs)


def _film(
    kind: str,
    raw: bytes,
    box: list[float],
    full_body: bool,
    items: list[dict[str, Any]],
    has_outer: bool,
    public: Callable[[], bool],
    again: bool = False,
    bag_side: str = "",
) -> Take:
    """Film one clip, or join the take already under way for the same picture."""
    del again  # rejected clips are never cached, and poisoned legacy entries are treated as misses
    eff_bag_side = _resolve_motion_bag_side(bag_side, items)
    has_bag = bool(eff_bag_side) or any(_item_slot(it) == "bag" for it in items)
    key = _clip_key(kind, raw, eff_bag_side)

    def work() -> Take:
        hit = motion.cache.get(key)
        if _is_good_take(hit):
            assert hit is not None
            return hit
        with Image.open(io.BytesIO(raw)) as im:
            rgba = im.convert("RGBA")

        def dressed(frame: Image.Image, angle: str) -> bool:
            if not items:
                return True
            # The front still already passed strict 2K QA; on the back view check major garments + bag (with styles).
            major_slots = {"outer", "dress", "bottom", "bag"} | (set() if has_outer else {"top"})
            check = []
            for i in items:
                slot = _item_slot(i)
                if slot not in major_slots:
                    continue
                st = str(i.get("style") or "auto").strip().lower()
                if slot == "bag" and st == "auto" and eff_bag_side:
                    st = eff_bag_side
                check.append({"name": i.get("name", ""), "category": i.get("category", ""), "slot": slot, "style": st})
            if not check:
                return True
            qa = fashion_ai._verify_rendered_outfit(frame, check, has_outer, angle=angle, forbidden_slots=[])
            passed = bool(qa["passed"] or qa["qa_error"])
            if not passed:
                logger.info("clip rear QA failed missing=%s issues=%s", qa.get("missing_items"), qa.get("placement_issues"))
            return passed

        max_attempts = 2 if (kind == "turn" or has_bag) else 1
        take: Take | None = None
        for attempt in range(max_attempts):
            clip = motion.make_clip(
                rgba,
                box,
                kind,
                not full_body,
                fashion_ai._ask_json,
                dressed,
                has_bag=has_bag,
                bag_side=eff_bag_side,
            )
            take = (clip["video"], clip["meta"])
            if _is_good_take(take):
                motion.cache.put(key, *take, public())
                return take
            if attempt + 1 < max_attempts:
                logger.warning(
                    "clip %s attempt %d rejected (ok=%s dressed=%s); retrying once",
                    kind,
                    attempt + 1,
                    clip["meta"].get("ok"),
                    clip["meta"].get("dressed"),
                )
        assert take is not None
        return take

    return motion.cache.once(key, work)


_film_pool = ThreadPoolExecutor(12, thread_name_prefix="film")


@app.post("/api/motion", dependencies=[Depends(rate_limit)])
def motion_clip(req: MotionRequest) -> Response:
    if req.kind not in motion.KINDS:
        raise HTTPException(400, "지원하지 않는 움직임입니다.")
    if req.person_id:
        if req.person_id not in MODELS_BY_ID:
            raise HTTPException(400, "마네킹 정보를 찾을 수 없습니다.")
        raw = (ASSETS_DIR / "cut" / f"{req.person_id}.webp").read_bytes()
        box, public = BOXES[req.person_id], True
    else:
        raw = _decode(req.cutout)
        box = req.box
        public = motion.cache.get(motion.digest("public", req.cutout)) is not None
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1.001 and 0 <= box[1] < box[3] <= 1.001):
        raise HTTPException(400, "사진 위치 정보가 올바르지 않습니다.")

    def reply(take: Take, cached: bool) -> Response:
        meta = {**take[1], "cached": cached}
        if not _is_good_take(take):
            return Response(
                status_code=204,
                headers={
                    "X-Motion": json.dumps(meta),
                    "X-Motion-Status": "rejected",
                    "Cache-Control": "no-store",
                },
            )
        return Response(take[0], media_type="video/mp4", headers={"X-Motion": json.dumps(meta)})

    def work() -> Response:
        items = [i.model_dump() for i in req.required_items]
        eff_bag_side = _resolve_motion_bag_side(req.bag_side, items)
        hit = motion.cache.get(_clip_key(req.kind, raw, eff_bag_side))
        if _is_good_take(hit):
            assert hit is not None
            return reply(hit, True)
        if req.cached_only:
            return Response(status_code=204)
        return reply(
            _film(req.kind, raw, box, req.full_body, items, req.has_outer, lambda: public, req.again, bag_side=eff_bag_side),
            False,
        )

    return _run(f"motion:{req.kind}", work)


@app.post("/api/hologram/angle", dependencies=[Depends(rate_limit)])
def hologram_angle(req: HologramAngleRequest) -> dict[str, Any]:
    if req.angle not in fashion_ai.HOLOGRAM_ANGLES and req.angle not in fashion_ai.MOTION_POSES:
        raise HTTPException(400, "지원하지 않는 회전 각도입니다.")
    raw = _decode(req.photo)
    face_raws = [_decode(f, max_bytes=1_500_000) for f in req.face_refs if f]
    return _run(
        f"hologram:{req.angle}",
        lambda: fashion_ai.generate_hologram_angle(
            raw,
            req.angle,
            face_raws,
            req.outfit_summary,
            req.appearance.model_dump(),
            req.has_outer,
            [i.model_dump() for i in req.required_items],
        ),
    )


@app.post("/api/size-recommend", dependencies=[Depends(rate_limit)])
def size_recommend(req: SizeRecommendRequest) -> dict[str, Any]:
    if req.fit_pref not in {"slim", "regular", "loose"}:
        raise HTTPException(400, "지원하지 않는 핏 옵션입니다.")
    if any(i.category not in CATEGORIES for i in req.items):
        raise HTTPException(400, "지원하지 않는 의류 종류입니다.")
    return _run(
        "size",
        lambda: fashion_ai.recommend_size(
            [i.model_dump() for i in req.items],
            req.height_cm,
            req.weight_kg,
            req.fit_pref,
            req.appearance.model_dump(),
        ),
    )


_trends_cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
_trends_lock = threading.Lock()


def _cached_trends(query: str, appearance: dict[str, Any] | None = None, favorites: list[str] | None = None) -> dict[str, Any]:
    clean_app = fashion_ai.clean_appearance(appearance)
    gender = clean_app.get("gender_presentation", "")
    pcolor = clean_app.get("personal_color", "")
    skintone = clean_app.get("skin_tone", "")
    liked = [" ".join(f.split()) for f in favorites or [] if f.strip()]
    key = f"{gender}|{pcolor}|{skintone}|{','.join(liked)}|{' '.join((query or '').strip().lower().split())[:160]}"
    now = time.monotonic()
    with _trends_lock:
        hit = _trends_cache.get(key)
        if hit and now - hit[0] < 3600:
            _trends_cache.move_to_end(key)
            return hit[1]
    result = _run("trends", lambda: fashion_ai.fetch_trends(query, clean_app, liked))
    with _trends_lock:
        _trends_cache[key] = (now, result)
        _trends_cache.move_to_end(key)
        while len(_trends_cache) > 16:
            _trends_cache.popitem(last=False)
    return result


@app.get("/api/trends", dependencies=[Depends(rate_limit)])
def trends(q: str = Query(default="", max_length=160)) -> dict[str, Any]:
    return _cached_trends(q)


@app.post("/api/trends/ask", dependencies=[Depends(rate_limit)])
def trends_ask(req: TrendAskRequest) -> dict[str, Any]:
    return _cached_trends(req.query, req.appearance.model_dump(), req.favorites)


# ---------------------------------------------------------------- design studio (customer sketches are never stored)


class DesignColor(BaseModel):
    name: str = Field(default="", max_length=40)
    hex: str = Field(default="", max_length=9)


class DesignElement(BaseModel):
    title: str = Field(default="", max_length=40)
    visual: str = Field(default="", max_length=300)


class DesignPiece(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    category: str = Field(max_length=12)
    color: str = Field(default="", max_length=40)
    closed: bool = False


class DesignConcept(BaseModel):
    title: str = Field(default="", max_length=40)
    point: str = Field(default="", max_length=80)
    visual: str = Field(min_length=1, max_length=900)
    pieces: list[DesignPiece] = Field(min_length=1, max_length=design_studio.MAX_PIECES)


class DesignPin(BaseModel):
    n: int = Field(ge=1, le=99)
    text: str = Field(default="", max_length=300)


class DesignBoardRequest(BaseModel):
    query: str = Field(default="", max_length=160)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)


class DesignConceptsRequest(BaseModel):
    brief: str = Field(default="", max_length=600)
    colors: list[DesignColor] = Field(default_factory=list, max_length=8)
    designs: list[DesignElement] = Field(default_factory=list, max_length=8)
    count: int = Field(default=4, ge=1, le=design_studio.MAX_SKETCHES)
    reference: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)
    appearance: AppearanceProfile = Field(default_factory=AppearanceProfile)


class DesignSketchRequest(BaseModel):
    concept: DesignConcept
    reference: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)


class DesignReadRequest(BaseModel):
    image: str = IMAGE_FIELD


class DesignReviseRequest(BaseModel):
    image: str = IMAGE_FIELD
    marked: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)
    comment: str = Field(default="", max_length=800)
    pins: list[DesignPin] = Field(default_factory=list, max_length=12)
    colors: list[Annotated[str, Field(max_length=9)]] = Field(default_factory=list, max_length=16)
    pieces: list[DesignPiece] = Field(default_factory=list, max_length=design_studio.MAX_PIECES)
    title: str = Field(default="", max_length=40)


class DesignGarmentRequest(BaseModel):
    image: str = IMAGE_FIELD
    piece: DesignPiece


_boards: OrderedDict[str, dict[str, Any]] = OrderedDict()
_boards_lock = threading.Lock()


def _trend_board(query: str, appearance: dict[str, Any]) -> dict[str, Any]:
    """One board per question and week. Only the default question is kept beyond this process; customers' own wording never is."""
    topic = " ".join((query or "").split())[:160]
    gender = fashion_ai.clean_appearance(appearance).get("gender_presentation", "")
    gender = gender if gender in ("남성", "여성") else ""  # free text never reaches the shared board
    key = motion.digest("trend-board", topic.lower(), gender, design_studio.season_year(), list(date.today().isocalendar()[:2]))
    with _boards_lock:
        if key in _boards:
            _boards.move_to_end(key)
            return _boards[key]
    kept = motion.cache.get(key) if not topic else None

    def ask() -> dict[str, Any]:
        board = design_studio.trend_board(topic, {"gender_presentation": gender})
        if not topic:
            motion.cache.put(key, json.dumps(board, ensure_ascii=False).encode(), {}, True)
        return board

    board = json.loads(kept[0]) if kept else motion.cache.once(key, ask)
    with _boards_lock:
        _boards[key] = board
        while len(_boards) > 32:
            _boards.popitem(last=False)
    return board


def _element_picture(title: str, visual: str) -> str:
    key = motion.digest("trend-element", title, visual)
    hit = motion.cache.get(key)
    if hit:
        return hit[0].decode()

    def draw() -> str:
        url = design_studio.element_picture(title, visual)
        with _boards_lock:  # only pictures of the shared default boards outlive this process
            shared = any(not b["query"] and any(d["title"] == title and d["visual"] == visual for d in b["designs"]) for b in _boards.values())
        motion.cache.put(key, url.encode(), {}, shared)
        return url

    return motion.cache.once(key, draw)


def _warm_trend_boards() -> None:
    for gender in ("남성", "여성"):
        try:
            board = _trend_board("", {"gender_presentation": gender})
            with ThreadPoolExecutor(3, thread_name_prefix="trend-art") as pool:
                list(pool.map(lambda d: _element_picture(d["title"], d["visual"]), board["designs"]))
        except Exception as exc:
            logger.warning("trend board warm-up skipped (%s): %s", gender, str(exc)[:140])


@app.post("/api/design/board", dependencies=[Depends(rate_limit)])
def design_board(req: DesignBoardRequest) -> dict[str, Any]:
    return _run("design board", lambda: _trend_board(req.query, req.appearance.model_dump()))


@app.post("/api/design/element", dependencies=[Depends(rate_limit)])
def design_element(req: DesignElement) -> dict[str, Any]:
    if not req.title.strip() or not req.visual.strip():
        raise HTTPException(400, "디자인 요소 설명이 필요합니다.")
    return _run("design element", lambda: {"image": _element_picture(req.title, req.visual)})


@app.post("/api/design/concepts", dependencies=[Depends(rate_limit)])
def design_concepts(req: DesignConceptsRequest) -> dict[str, Any]:
    if not (req.brief.strip() or req.colors or req.designs or req.reference):
        raise HTTPException(400, "만들고 싶은 옷을 적거나 트렌드를 골라 주세요.")
    reference = _decode(req.reference) if req.reference else None
    return _run(
        "design concepts",
        lambda: {
            "concepts": design_studio.concepts(
                req.brief,
                [c.model_dump() for c in req.colors],
                [d.model_dump() for d in req.designs],
                req.count,
                req.appearance.model_dump(),
                reference,
            )
        },
    )


@app.post("/api/design/sketch", dependencies=[Depends(rate_limit)])
def design_sketch(req: DesignSketchRequest) -> dict[str, Any]:
    reference = _decode(req.reference) if req.reference else None
    return _run("design sketch", lambda: design_studio.sketch(req.concept.model_dump(), reference))


@app.post("/api/design/read", dependencies=[Depends(rate_limit)])
def design_read(req: DesignReadRequest) -> dict[str, Any]:
    raw = _decode(req.image)
    return _run("design read", lambda: design_studio.read_design(raw))


@app.post("/api/design/revise", dependencies=[Depends(rate_limit)])
def design_revise(req: DesignReviseRequest) -> dict[str, Any]:
    raw = _decode(req.image)
    marked = _decode(req.marked) if req.marked else None
    return _run(
        "design revise",
        lambda: design_studio.revise(
            raw,
            marked,
            req.comment,
            [p.model_dump() for p in req.pins],
            [p.model_dump() for p in req.pieces],
            req.title,
            req.colors,
        ),
    )


@app.post("/api/design/garment", dependencies=[Depends(rate_limit)])
def design_garment(req: DesignGarmentRequest) -> dict[str, Any]:
    raw = _decode(req.image)
    return _run("design garment", lambda: design_studio.garment(raw, req.piece.model_dump()))


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin", "")
    host = websocket.headers.get("host", "")
    if origin:
        parsed = urlsplit(origin)
        if parsed.scheme not in ("http", "https") or parsed.netloc != host:
            await websocket.close(code=1008)
            return
    forwarded = websocket.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[-1].strip() or (websocket.client.host if websocket.client else "?")
    now = time.monotonic()
    with _hits_lock:
        if len(_hits) > 5000:
            _hits.clear()
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT or _ws_active[ip] >= MAX_WS_PER_IP:
            await websocket.close(code=1008)
            return
        q.append(now)
        _ws_active[ip] += 1
    try:
        await handle_live_websocket(websocket)
    finally:
        with _hits_lock:
            _ws_active[ip] = max(0, _ws_active[ip] - 1)
            if _ws_active[ip] == 0:
                _ws_active.pop(ip, None)


@app.get("/extension.zip")
def extension_zip() -> Response:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(EXTENSION_DIR.rglob("*")):
            if not path.is_file() or path.name.startswith(".") or ".local." in path.name:
                continue
            rel = path.relative_to(EXTENSION_DIR)
            arcname = f"atelier-gemini-extension/{rel}"
            if rel.as_posix() == "panel.js" and _PUBLIC_ORIGIN:
                text = path.read_text(encoding="utf-8").replace(
                    _EXTENSION_APP_PLACEHOLDER, f"const APP = {json.dumps(_PUBLIC_ORIGIN)};"
                )
                zf.writestr(arcname, text.encode("utf-8"))
            else:
                zf.write(path, arcname)
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="atelier-gemini-extension.zip"'},
    )


_email_hits: dict[str, deque] = defaultdict(deque)
_EMAIL_RE = re.compile(r"^[^@\s<>\"';,]+@[^@\s<>\"';,]+\.[^@\s<>\"';,]{2,}$")


class EmailItem(BaseModel):
    brand: str = Field(default="", max_length=60)
    name: str = Field(default="", max_length=120)
    price: str = Field(default="", max_length=40)
    retailer: str = Field(default="", max_length=60)
    size: str = Field(default="", max_length=40)
    page: str = Field(default="", max_length=500)


class EmailLookRequest(BaseModel):
    to: str = Field(min_length=5, max_length=120)
    subject: str = Field(default="", max_length=160)
    caption: str = Field(default="", max_length=2000)
    items: list[EmailItem] = Field(default_factory=list, max_length=16)
    image_data_url: str = Field(default="", max_length=MAX_IMAGE_BYTES * 2)


def _send_smtp_email(to: str, subject: str, text_body: str, html_body: str, jpg_bytes: bytes | None) -> None:
    msg = EmailMessage()
    msg["From"] = re.sub(r"[\r\n]+", "", SMTP_FROM)
    msg["To"] = re.sub(r"[\r\n]+", "", to)
    msg["Subject"] = re.sub(r"[\r\n]+", " ", subject).strip()[:160]
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")
    if jpg_bytes:
        msg.add_attachment(jpg_bytes, maintype="image", subtype="jpeg", filename="atelier-gemini-look.jpg")
    if SMTP_PORT == 465:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            if SMTP_USER and SMTP_PASS:
                s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            s.ehlo()
            s.starttls()
            s.ehlo()
            if SMTP_USER and SMTP_PASS:
                s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)


@app.post("/api/share/email")
def share_email(req: EmailLookRequest, request: Request) -> dict[str, Any]:
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[-1].strip() or (request.client.host if request.client else "local")
    now = time.monotonic()
    with _hits_lock:
        if len(_email_hits) > 2000:
            _email_hits.clear()
        q = _email_hits[ip]
        while q and now - q[0] > 600:
            q.popleft()
        if len(q) >= 8:
            raise HTTPException(429, "이메일 발송 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.")
        q.append(now)

    to = req.to.strip()
    if not _EMAIL_RE.fullmatch(to) or "\r" in to or "\n" in to:
        raise HTTPException(400, "올바른 이메일 주소를 입력해 주세요.")
    if not EMAIL_CONFIGURED:
        return {"sent": False, "mode": "compose", "to": to, "message": "서버 자동 이메일 발송(SMTP)이 아직 설정되지 않아 메일 작성 창으로 연결합니다."}
    if to.lower() not in EMAIL_ALLOWED_RECIPIENTS:
        raise HTTPException(403, "허용된 수신자 목록에 없는 이메일 주소입니다.")

    subject = (req.subject or "[Atelier Gemini] 오늘의 룩").strip()
    lines = [req.caption.strip()] if req.caption.strip() else ["Atelier Gemini에서 정리한 추천 룩입니다."]
    html_rows: list[str] = []
    if req.items:
        lines.append("")
        lines.append("[아이템 목록]")
        for it in req.items:
            title = f"{it.brand} {it.name}".strip()
            meta = " · ".join(x for x in (it.price, it.retailer, f"추천 {it.size}" if it.size else "") if x)
            safe_url = it.page if it.page.startswith(("https://", "http://")) else ""
            lines.append(f"- {title}" + (f" ({meta})" if meta else "") + (f"\n  {safe_url}" if safe_url else ""))
            link_html = f' — <a href="{html.escape(safe_url, quote=True)}">구매처</a>' if safe_url else ""
            html_rows.append(
                f"<li><strong>{html.escape(title)}</strong>"
                + (f" ({html.escape(meta)})" if meta else "")
                + f"{link_html}</li>"
            )
    text_body = "\n".join(lines)
    html_body = (
        "<html><body style='font-family:sans-serif;color:#14171b;line-height:1.6'>"
        f"<p>{html.escape(req.caption.strip() or 'Atelier Gemini에서 정리한 추천 룩입니다.').replace(chr(10), '<br>')}</p>"
        + (f"<ul>{''.join(html_rows)}</ul>" if html_rows else "")
        + "<p style='color:#57606a;font-size:12px'>Sent from Atelier Gemini</p></body></html>"
    )
    jpg_bytes = _decode(req.image_data_url) if req.image_data_url else None
    try:
        _send_smtp_email(to, subject, text_body, html_body, jpg_bytes)
    except Exception as exc:
        logger.warning("SMTP send failed: %s: %s", type(exc).__name__, str(exc)[:160])
        raise HTTPException(502, "이메일 전송에 실패했습니다. SMTP 설정을 확인해 주세요.")
    return {"sent": True, "mode": "smtp", "to": to}


for name in ("assets", "css", "js", "fonts"):
    app.mount(f"/{name}", StaticFiles(directory=str(FRONTEND_DIR / name)), name=name)


@app.get("/manifest.webmanifest")
def manifest() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "manifest.webmanifest"), media_type="application/manifest+json")


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(str(ASSETS_DIR / "favicon.png"), media_type="image/png")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "index.html"))
