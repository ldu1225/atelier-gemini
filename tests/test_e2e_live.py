#!/usr/bin/env python3
"""Zero-Mercy E2E & Security Test Suite for Atelier Gemini v12:
- Flagship 2K Nano Banana 3 rendering (verified pixel dimensions >= 1600px!)
- Mandatory Gemini Helium Visual QA Verification Gate (zero dropped cap/bag/sunglasses/scarf, zero hallucinated coats)
- Multi-slot simultaneous wearing (hat + sunglasses + scarf + bag + watch + clothing = up to 12 items, ZERO cross-slot eviction)
- Zero legacy models (gemini-2.5 etc.), SSRF defense, PWA icons, Live WS mid-speech isolation
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import httpx
import websockets
from PIL import Image

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099"
WS_BASE = BASE_URL.replace("https://", "wss://").replace("http://", "ws://")
ASSETS = Path(__file__).resolve().parent.parent / "frontend" / "assets"
OUT_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def ok(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)
    print(f"  [PASS] {msg}", flush=True)


def img_size_from_data_url(data_url: str) -> tuple[int, int]:
    raw = base64.b64decode(data_url.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        return im.size


async def test_live_ws(garments: list[dict], weather_data: dict) -> None:
    print("\n=== 9. WebSocket /ws/live (Mid-Speech Context Isolation + Zero Trench Coat Hallucination + Search) ===", flush=True)
    person_jpg = (ASSETS / "models/model_warm.jpg").read_bytes()
    b64_img = base64.b64encode(person_jpg).decode("ascii")
    closet = [
        {"id": g["id"], "name": g["name"], "brand": g.get("brand", ""), "category": g["category"], "price": g.get("price", ""), "retailer": g.get("retailer", "")}
        for g in garments[:12]
    ]
    worn_no_outer = [
        {"brand": "Dior", "name": "화이트 실크 셔츠", "category": "top", "price": "2,100,000원", "retailer": "디올 공식몰"},
        {"brand": "Dior", "name": "그레이 울 스커트", "category": "bottom", "price": "2,400,000원", "retailer": "디올 공식몰"},
        {"brand": "Tod's", "name": "베이지 누벅 로퍼", "category": "shoes", "price": "1,270,000원", "retailer": "토즈 공식몰"},
    ]

    async with websockets.connect(f"{WS_BASE}/ws/live", open_timeout=25, close_timeout=10) as ws:
        await ws.send(
            json.dumps(
                {
                    "type": "hello",
                    "closet": closet,
                    "profile": {"name": "서연", "gender": "여성", "height_cm": 165, "weight_kg": 54, "fit_pref": "regular"},
                    "appearance": {
                        "gender_presentation": "여성",
                        "skin_tone": "맑은 뉴트럴 웜톤",
                        "personal_color": "봄 웜 라이트",
                        "hair_style": "어깨 길이 다크 브라운 보브",
                    },
                    "weather": weather_data,
                    "worn": worn_no_outer,
                    "size_rec": {"recommended_size": "상의 FR36 · 하의 FR36"},
                    "saved_looks": [],
                }
            )
        )
        ready = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        model = ready.get("model", "")
        ok(ready.get("type") == "ready", f"WS ready received (model={model})")
        ok(model == "gemini-live-1", f"Latest Live model: {model}")

        await ws.send(json.dumps({"type": "video", "data": b64_img}))
        await asyncio.sleep(0.3)

        await ws.send(json.dumps({"type": "text", "text": "지금 내 착장이 오늘 서울 강남 날씨에 맞는지 짧게 알려 줘."}))

        turn1_audio = 0
        turn1_text = ""
        sent_mid_ctx = False
        turn1_done = False
        for _ in range(260):
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=30)
            except asyncio.TimeoutError:
                break
            m = json.loads(raw)
            t = m.get("type")
            if t == "audio":
                turn1_audio += len(base64.b64decode(m["data"]))
                if not sent_mid_ctx:
                    sent_mid_ctx = True
                    await ws.send(
                        json.dumps(
                            {
                                "type": "context",
                                "profile": {"name": "서연", "gender": "여성", "height_cm": 165, "weight_kg": 54, "fit_pref": "regular"},
                                "weather": weather_data,
                                "worn": worn_no_outer,
                                "size_rec": {"recommended_size": "상의 FR36 · 하의 FR36 · 신발 240mm"},
                            }
                        )
                    )
            elif t == "transcript" and m.get("role") == "stylist":
                turn1_text += m.get("text", "")
            elif t == "error":
                raise AssertionError(f"Live WS errored mid-turn: {m}")
            elif t == "turn_complete" and turn1_audio > 0:
                turn1_done = True
                break

        ok(sent_mid_ctx, "Injected mid-speech context update during Turn 1")
        ok(turn1_done and turn1_audio > 12_000, f"Turn 1 completed cleanly without cutoff ({turn1_audio} bytes, text={turn1_text[:140]})")
        ok("입고 계신 트렌치코트" not in turn1_text and "매치하신 트렌치코트" not in turn1_text, f"Zero hallucinated trench coat: {turn1_text[:140]}")

        await ws.send(
            json.dumps(
                {
                    "type": "text",
                    "text": "인터넷에서 토즈 베이지 여성 로퍼 찾아서 바로 신겨 주고 정확한 가격도 말해 줘.",
                }
            )
        )
        turn2_audio = 0
        saw_status = ""
        imported_garment: dict | None = None
        for _ in range(360):
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=45)
            except asyncio.TimeoutError:
                break
            m = json.loads(raw)
            t = m.get("type")
            if t == "audio":
                turn2_audio += len(base64.b64decode(m["data"]))
            elif t == "status":
                saw_status = m.get("text", "")
                print(f"    -> Status: {saw_status}", flush=True)
            elif t == "import_and_wear":
                imported_garment = m.get("garment")
                print(
                    f"    -> Tool Call import_and_wear: {imported_garment.get('brand')} / {imported_garment.get('name')} ({imported_garment.get('category')}/{imported_garment.get('slot')}, {imported_garment.get('price')})",
                    flush=True,
                )
            elif t == "turn_complete" and turn2_audio > 0 and imported_garment is not None:
                break

        ok(bool(saw_status), f"Turn 2 live search progress emitted ({saw_status})")
        ok(imported_garment is not None and imported_garment.get("category") == "shoes", "Turn 2 executed search_and_try_on for Tod's shoes cleanly")
        ok("만원대" not in (imported_garment.get("price") or ""), f"Exact numeric pricing enforced: {imported_garment.get('price')}")
        await ws.send(json.dumps({"type": "stop"}))


def main() -> None:
    print(f"Target: {BASE_URL}", flush=True)
    with httpx.Client(base_url=BASE_URL, timeout=180.0) as client:
        print("=== 1. Health v12 (2K Nano Banana 3 + Helium QA + 12-Slot Metadata + PWA) ===", flush=True)
        h = client.get("/api/health").json()
        ok(h["status"] == "ok" and h["version"] == "13.1.1", f"Health OK v{h['version']}")
        ok("2.5" not in json.dumps(h), "Zero legacy 2.5 models")
        ok(h["models"]["image"] == "gemini-nano-banana-3" and h["models"]["image_resolution"] == "2K", f"2K Nano Banana 3 active: {h['models']}")
        ok(h["models"]["text_fast"] == "gemini-helium", f"Gemini Helium fast model active: {h['models']}")
        for flag in ("nano_banana_3_2k_tryon", "helium_visual_qa_gate", "unworn_slot_hallucination_lock", "unlimited_distinct_slot_stacking", "full_closet_item_deletion"):
            ok(h["features"][flag] is True, f"Feature {flag} enabled")

        mf = client.get("/manifest.webmanifest")
        ok(mf.status_code == 200 and mf.json().get("display") == "standalone", "PWA /manifest.webmanifest HTTP 200 & standalone")
        for icon_path in ("/assets/icon-192.png", "/assets/icon-512.png"):
            ic = client.get(icon_path)
            ok(ic.status_code == 200 and len(ic.content) > 1000, f"PWA icon {icon_path} HTTP 200")
        for removed in ("/assets/garments/29_wolford_stockings.jpg", "/assets/garments/30_dior_tights.jpg"):
            ok(client.get(removed).status_code == 404, f"Removed creepy asset {removed} returns HTTP 404")

        w = client.get("/api/weather").json()
        ok(w.get("location") == "서울 강남" and "°C" in w.get("summary", ""), f"Live Gangnam Weather OK: {w.get('summary')}")

        cat = client.get("/api/catalog").json()
        ok(len(cat["garments"]) == 39 and all(g.get("slot") for g in cat["garments"]), "39 curated items all carry canonical body slot metadata")

        print("\n=== 2. SSRF & Input Validation Defenses ===", flush=True)
        for bad_url in (
            "http://127.0.0.1:8098/api/health",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "https://localhost/secret",
        ):
            rr = client.post("/api/import/detect", data={"url": bad_url})
            ok(rr.status_code in (400, 422), f"SSRF blocked for {bad_url} (HTTP {rr.status_code})")

        print("\n=== 3. 2K Nano Banana 3 + Helium QA Gate: 5 Accessories (Cap+Sunglasses+Scarf+Bag+Watch) + Top + Skirt + Loafers ===", flush=True)
        req_items = [
            {"name": "화이트 포플린 셔츠", "category": "top", "slot": "top"},
            {"name": "블랙 플리츠 미디 스커트", "category": "bottom", "slot": "bottom"},
            {"name": "탄 레더 로퍼", "category": "shoes", "slot": "shoes"},
            {"name": "캐시미어 베이스볼 캡", "category": "accessory", "slot": "headwear"},
            {"name": "트리옹프 01 선글라스", "category": "accessory", "slot": "eyewear"},
            {"name": "카레 90 실크 스카프", "category": "accessory", "slot": "neckwear"},
            {"name": "켈리 28 에토프 백", "category": "accessory", "slot": "bag"},
            {"name": "탱크 루이 골드 워치", "category": "accessory", "slot": "wrist"},
        ]
        combo = client.post(
            "/api/tryon",
            json={
                "person_id": "model_warm",
                "layers": [
                    {"category": "bottom", "id": "19_black_skirt", "slot": "bottom", "style": "auto", "visible": True},
                    {"category": "top", "id": "14_white_shirt", "slot": "top", "style": "auto", "visible": True},
                    {"category": "shoes", "id": "23_tan_loafers", "slot": "shoes", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "26_lp_cap", "slot": "headwear", "acc_slot": "headwear", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "28_celine_sunglasses", "slot": "eyewear", "acc_slot": "eyewear", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "27_hermes_scarf", "slot": "neckwear", "acc_slot": "neckwear", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "25_hermes_kelly", "slot": "bag", "acc_slot": "bag", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "24_cartier_watch", "slot": "wrist", "acc_slot": "wrist", "style": "auto", "visible": True},
                ],
            },
        )
        ok(combo.status_code == 200, f"8-item simultaneous try-on HTTP 200 (got {combo.status_code})")
        cj = combo.json()
        front_size = img_size_from_data_url(cj["photo"])
        ok(front_size[1] >= 1600, f"Crisp 2K resolution verified on try-on: {front_size} (verified={cj.get('verified')}, attempts={cj.get('attempts')})")
        ok(cj.get("verified") is True, f"Helium Visual QA gate PASSED for all 8 items (attempts={cj.get('attempts')})")
        look_photo = cj["photo"]
        if OUT_DIR:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            (OUT_DIR / "v11_front_8items_2k.jpg").write_bytes(base64.b64decode(look_photo.split(",", 1)[1]))

        print("\n=== 4. 2K Verified Seolhyun Back-Glance Pose (Cap + Bag + Scarf MUST NOT vanish!) & Side Pose ===", flush=True)
        seol = client.post(
            "/api/hologram/angle",
            json={
                "photo": look_photo,
                "angle": "pose_back_glance",
                "outfit_summary": "화이트 셔츠, 블랙 스커트, 탄 로퍼, 베이스볼 캡, 선글라스, 실크 스카프, 켈리 백, 워치 — NO outer coat",
                "has_outer": False,
                "required_items": req_items,
            },
        )
        ok(seol.status_code == 200, f"Seolhyun pose_back_glance verified HTTP 200 (got {seol.status_code})")
        sj = seol.json()
        seol_size = img_size_from_data_url(sj["photo"])
        ok(seol_size[1] >= 1600 and sj.get("verified") is True, f"2K Seolhyun pose PASSED Helium QA (size={seol_size}, attempts={sj.get('attempts')})")
        if OUT_DIR:
            (OUT_DIR / "v11_seolhyun_8items_2k.jpg").write_bytes(base64.b64decode(sj["photo"].split(",", 1)[1]))

        side = client.post(
            "/api/hologram/angle",
            json={
                "photo": look_photo,
                "angle": "pose_side",
                "outfit_summary": "화이트 셔츠, 블랙 스커트, 탄 로퍼, 베이스볼 캡, 선글라스, 실크 스카프, 켈리 백, 워치 — NO outer coat",
                "has_outer": False,
                "required_items": req_items,
            },
        )
        ok(side.status_code == 200, f"Side pose_side verified HTTP 200 (got {side.status_code})")
        sdj = side.json()
        side_size = img_size_from_data_url(sdj["photo"])
        ok(side_size[1] >= 1600 and sdj.get("verified") is True, f"2K Side pose PASSED Helium QA (size={side_size}, attempts={sdj.get('attempts')})")
        if OUT_DIR:
            (OUT_DIR / "v11_side_8items_2k.jpg").write_bytes(base64.b64decode(sdj["photo"].split(",", 1)[1]))

        print("\n=== 5. Exact User Repro: 7 Items (Cap+Scarf+Bag+Watch+Turtleneck+Jeans+Slingback, NO Sunglasses!) -> ZERO Hallucinated Sunglasses ===", flush=True)
        no_sunglasses = client.post(
            "/api/tryon",
            json={
                "person_id": "model_warm",
                "layers": [
                    {"category": "bottom", "id": "18_indigo_jeans", "slot": "bottom", "style": "auto", "visible": True},
                    {"category": "top", "id": "13_cream_turtleneck", "slot": "top", "style": "auto", "visible": True},
                    {"category": "shoes", "id": "22_black_slingback", "slot": "shoes", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "25_hermes_kelly", "slot": "bag", "acc_slot": "bag", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "26_lp_cap", "slot": "headwear", "acc_slot": "headwear", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "27_hermes_scarf", "slot": "neckwear", "acc_slot": "neckwear", "style": "auto", "visible": True},
                    {"category": "accessory", "id": "24_cartier_watch", "slot": "wrist", "acc_slot": "wrist", "style": "auto", "visible": True},
                ],
            },
        )
        ok(no_sunglasses.status_code == 200, f"7-item NO-sunglasses try-on HTTP 200 (got {no_sunglasses.status_code})")
        nsj = no_sunglasses.json()
        ok(nsj.get("verified") is True and not nsj.get("hallucinated_items"), f"ZERO hallucinated sunglasses verified by Helium QA (attempts={nsj.get('attempts')}, hal={nsj.get('hallucinated_items')})")
        if OUT_DIR:
            (OUT_DIR / "v11_1_no_sunglasses_repro.jpg").write_bytes(base64.b64decode(nsj["photo"].split(",", 1)[1]))

        print("\n=== 5b. Barefoot Shoe-Only 2K Try-On on model_cool ===", flush=True)
        shoe = client.post(
            "/api/tryon",
            json={"person_id": "model_cool", "layers": [{"category": "shoes", "id": "22_black_slingback", "slot": "shoes", "style": "auto", "visible": True}]},
        )
        ok(shoe.status_code == 200 and shoe.json().get("verified") is True, "2K Shoe-only try-on on barefoot model_cool PASSED QA")

        print("\n=== 6. Right-Click Photo + Brand/Price/Retailer Enrichment ===", flush=True)
        watch_bytes = (ASSETS / "garments/24_cartier_watch.jpg").read_bytes()
        det = client.post(
            "/api/import/detect",
            files={"file": ("watch.jpg", watch_bytes, "image/jpeg")},
            data={"title": "Cartier 탱크 루이 워치", "brand": "Cartier", "price": "18,900,000원", "retailer": "까르띠에 공식몰", "page": "https://www.cartier.com/ko-kr/"},
        )
        ok(det.status_code == 200 and det.json().get("price") == "18,900,000원" and det.json()["items"][0].get("slot") == "wrist", "Accessory photo enriched with price & slot=wrist")

        print("\n=== 7. Blocked Luxury Mall URL Resolution (Dior) ===", flush=True)
        dior = client.post("/api/import/detect", data={"url": "https://www.dior.com/ko_kr/fashion/products/841V01A1166_X9000"})
        ok(dior.status_code == 200 and len(dior.json().get("items", [])) == 1, f"Dior URL resolved: {dior.json()['items'][0].get('name')}")

        print("\n=== 8. Chrome Extension v1.3.0 Bundle ===", flush=True)
        zr = client.get("/extension.zip")
        ok(zr.status_code == 200, "GET /extension.zip HTTP 200")
        with zipfile.ZipFile(io.BytesIO(zr.content)) as zf:
            manifest = json.loads(zf.read("atelier-gemini-extension/manifest.json"))
            ok(manifest.get("version") == "1.3.0", f"Extension v{manifest.get('version')} OK")

    asyncio.run(test_live_ws(cat["garments"], w))
    print("\nALL v12 ZERO-MERCY 2K + HELIUM QA E2E CHECKS PASSED!", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nTEST FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
