"""Real spoken/text conversation against /ws/live covering the reported failures."""
import asyncio, base64, json, sys, time, os
import websockets
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = sys.argv[1].replace("http", "ws", 1); MODE = sys.argv[2] if len(sys.argv) > 2 else "text"
CLOSET = [{"id": "01_tweed_jacket", "name": "아이보리 트위드 재킷", "brand": "Chanel", "category": "outer", "price": "8,900,000원", "retailer": "샤넬 부티크"},
          {"id": "26_lp_cap", "name": "캐시미어 베이스볼 캡", "brand": "Loro Piana", "category": "accessory", "price": "890,000원", "retailer": "로로피아나"},
          {"id": "14_white_shirt", "name": "화이트 셔츠", "brand": "The Row", "category": "top", "price": "1,200,000원", "retailer": "더로우"}]
WORN = [{"id": "26_lp_cap", "slot": "headwear", "name": "캐시미어 베이스볼 캡", "brand": "Loro Piana", "category": "accessory"},
        {"id": "28_celine_sunglasses", "slot": "eyewear", "name": "트리옹프 01 선글라스", "brand": "Celine", "category": "accessory"},
        {"id": "14_white_shirt", "slot": "top", "name": "화이트 셔츠", "brand": "The Row", "category": "top", "price": "1,320,000원", "retailer": "더로우"}]
hello = lambda sid="": {"type": "hello", "sid": sid, "closet": CLOSET, "profile": {"name": "지은", "gender": "여성"}, "worn": WORN, "weather": {"location": "서울 강남", "summary": "-2도 흐림"}}
fails = []
def ok(c, m): print("  PASS" if c else "  FAIL", m, flush=True); (None if c else fails.append(m))
_tts = {}
def tts(text):
    from backend.services.auth import make_gemini_live_client
    from google.genai import types
    async def go():
        c = make_gemini_live_client(); out = b""
        cfg = types.LiveConnectConfig(response_modalities=["AUDIO"], system_instruction="사용자가 준 문장을 그대로 한 번만 자연스럽게 소리 내어 읽으세요. 다른 말은 하지 마세요.")
        async with c.aio.live.connect(model="gemini-live-1", config=cfg) as s:
            await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=f"읽기: {text}")]), turn_complete=True)
            async for r in s.receive():
                if r.data: out += r.data
        return out
    return go()
def down(pcm24):
    import numpy as np
    a = np.frombuffer(pcm24, dtype=np.int16).astype(float); n = int(len(a) * 16 / 24)
    return np.interp(np.arange(n) * 1.5, np.arange(len(a)), a).astype(np.int16).tobytes()
async def say(ws, text):
    if MODE == "text":
        await ws.send(json.dumps({"type": "text", "text": text})); return None
    pcm = down(await tts(text)); step = 2560
    async def feed():
        for i in range(0, len(pcm), step):
            await ws.send(json.dumps({"type": "audio", "data": base64.b64encode(pcm[i:i+step]).decode()})); await asyncio.sleep(0.08)
        while True:
            await ws.send(json.dumps({"type": "audio", "data": base64.b64encode(b"\0" * step).decode()})); await asyncio.sleep(0.08)
    return asyncio.create_task(feed())
async def turn(ws, text, until=None, limit=75):
    print(f"\n고객[{MODE}]: {text}", flush=True)
    feeder = await say(ws, text); t = time.monotonic(); ev, said, heard = [], "", ""
    try:
        while time.monotonic() - t < limit:
            try: m = json.loads(await asyncio.wait_for(ws.recv(), limit))
            except asyncio.TimeoutError: break
            k = m["type"]
            if k == "transcript":
                if m["role"] == "stylist": said += m["text"]
                else: heard += m["text"]
            elif k != "audio":
                m["t"] = round(time.monotonic() - t, 1); ev.append(m)
                g = m.get("garment") or {}
                print(f"   {m['t']:5}s {k}", m.get("text") or m.get("garment_ids") or m.get("garment_id") or " ".join(str(g.get(x, "")) for x in ("brand", "name", "price", "category", "photo_source")), {x: m[x] for x in ("remaining", "found", "missed") if x in m}, flush=True)
            if k == "turn_complete" and MODE == "audio" and not heard: said = ""; continue  # tail of the previous turn
            if k == "turn_complete" and (until is None or until(ev)) and said: break
    finally:
        if feeder: feeder.cancel()
    if heard: print("   인식:", heard)
    print("   스타일리스트:", said, flush=True)
    return ev, said
kinds = lambda ev, k: [e for e in ev if e["type"] == k]
async def main():
    async with websockets.connect(B + "/ws/live", max_size=30_000_000) as ws:
        await ws.send(json.dumps(hello())); r = json.loads(await ws.recv()); ok(r["type"] == "ready" and r.get("sid"), f"ready {r.get('model')}")
        sid = r["sid"]
        ev, said = await turn(ws, "모자는 벗겨 줘", lambda e: kinds(e, "take_off"), 25)
        ids = [i for e in kinds(ev, "take_off") for i in e["garment_ids"]]
        ok(ids == ["26_lp_cap"], f"모자만 벗김 {ids}")
        ev, said = await turn(ws, "샤넬 아우터랑 가방 하나씩 추천해 줘서 입혀 줘", lambda e: kinds(e, "search_done"), 90)
        got = [e["garment"]["category"] for e in kinds(ev, "import_and_wear")]
        ok(sorted(got) == ["accessory", "outer"], f"인터넷에서 두 품목 모두 {got}")
        ok(not kinds(ev, "try_on"), "옷장 옷으로 대신하지 않음")
        ok("죄송" not in said, "사과 문구 없음")
        ok(not kinds(ev, "error"), "오류 없음")
        ev, said = await turn(ws, "옷장에 있는 아이보리 트위드 재킷 입혀 줘", lambda e: kinds(e, "try_on"), 30)
        ok([e["garment_id"] for e in kinds(ev, "try_on")] == ["01_tweed_jacket"], "옷장을 직접 말하면 옷장 옷")
        ev, said = await turn(ws, "지금 입은 옷들 가격이랑 구매 링크 알려 줘", lambda e: kinds(e, "item_info"), 30)
        ok(len(kinds(ev, "item_info")) == 1, "상세 카드 한 번"); ok("어렵" not in said, "링크 거절 없음")
        ok("일백" not in said and "일천" not in said, "가격 앞에 '일'을 붙이지 않음"); ok("고객님" not in said, "딱딱한 호칭 없음")
        await turn(ws, "내가 제일 좋아하는 색은 라벤더색이야. 기억해 줘", None, 20)
    # drop the browser socket and resume
    async with websockets.connect(B + "/ws/live", max_size=30_000_000) as ws:
        await ws.send(json.dumps(hello(sid))); r = json.loads(await ws.recv()); ok(r["type"] == "ready" and r["sid"] == sid, "재접속")
        ev, said = await turn(ws, "내가 제일 좋아하는 색이 뭐라고 했지?", None, 20); ok("라벤더" in said, "재접속 후 대화 이어짐")
        if MODE == "text":
            print("\n130초 무입력 (Gemini가 세션을 닫는 시점 이후)", flush=True)
            t = time.monotonic(); extra = []
            while time.monotonic() - t < 130:
                try: extra.append(json.loads(await asyncio.wait_for(ws.recv(), 5))["type"])
                except asyncio.TimeoutError: pass
            ok(not extra, f"고객에게 끊김 표시 없음 {extra}")
            ev, said = await turn(ws, "선글라스도 빼 줘", lambda e: kinds(e, "take_off"), 25)
            ok([i for e in kinds(ev, "take_off") for i in e["garment_ids"]] == ["28_celine_sunglasses"], "유휴 후에도 바로 동작")
    print("\nRESULT", "ALL PASS" if not fails else f"FAILED {fails}")
asyncio.run(main())
