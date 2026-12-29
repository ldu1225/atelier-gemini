"""Offline regression for the live bridge: intent guards, prices, reconnect, lost sessions (no network)."""
import asyncio, json, os, sys, types as T
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi import WebSocketDisconnect
from google.genai import types
from backend.services import fashion_ai as F, live_bridge as L, web_fetch as W

bad = []
def ok(c, m):
    print("  PASS" if c else "  FAIL", m)
    if not c: bad.append(m)

for t in ("모자는 벗겨 줘", "선글라스 좀 빼 줘", "스카프 제거해 줘", "다 벗겨줘"): ok(L.wants_take_off(t) and L.slots_mentioned(t), f"벗기기: {t}")
for t in ("재킷 벗으면 안에 뭐가 보여?", "코트 벗었을 때 어때?", "모자 빼고 다 벗겨줘", "가방만 남기고 다 벗겨줘", "얼룩 제거하기 쉬운 셔츠 추천해줘", "코트 대신 벗기 편한 신발 추천해줘",
          "청자켓 말고 바지 벗겨줘", "벗기지는 마 모자", "지금 코트 벗기고 샤넬 재킷 찾아서 입혀줘", "모자 벗기지 마"): ok(not L.wants_take_off(t), f"보류: {t}")
for raw, want in {"20550000": "20,550,000원", "KRW 1,200,000": "1,200,000원", "1,200 HKD": "1,200 HKD", "CHF 2,300": "CHF 2,300", "2024년 1,200,000원": "1,200,000원", "100,000원-200,000원": "",
                  "1,200,000 - 1,500,000원": "", "정가 1,440,000원 / 할인가 990,000원": "990,000원", "약 530,000원 (정가 약 1,050,000원)": "530,000원", "정가 1,050,000원": "1,050,000원", "약 2,500,000원": "2,500,000원", "약 1,234만원": "12,340,000원", "$1,200": "$1,200", "530,000원 / 610,000원": "", "₩890,000": "890,000원", "30% 할인 99,000원": "99,000원", "300만원대": "", "부티크 문의": "", "1.234.000원": "1,234,000원", "69,000원": "69,000원"}.items():
    ok(F.one_price(raw) == want, f"가격 {raw!r} -> {F.one_price(raw)!r}")
for (raw, cur), want in {("0", "KRW"): "", ("1200", ""): "", ("1250,00", "EUR"): "1,250.00 EUR", ("1.250,00", "EUR"): "1,250.00 EUR", ("18800000", "KRW"): "18,800,000원", ("1,250.00", "USD"): "1,250.00 USD"}.items():
    ok(W._format_price(raw, cur) == want, f"매장 가격 {raw!r} {cur} -> {W._format_price(raw, cur)!r}")

for p_, w_ in {"17,000,000원": "천칠백만 원", "20,230,000원": "이천이십삼만 원", "69,000원": "육만 구천 원", "10,000원": "만 원", "120,500,000원": "일억 이천오십만 원", "950,000원": "구십오만 원"}.items(): ok(L.spoken_won(p_) == w_, f"읽는 가격 {p_} -> {L.spoken_won(p_)}")

class WS:
    def __init__(self): self.q = asyncio.Queue(); self.out = []
    async def accept(self): pass
    async def close(self, code=1000): self.q.put_nowait(None)
    async def receive_text(self):
        m = await self.q.get()
        if m is None: raise WebSocketDisconnect()
        return m
    async def send_json(self, m):
        if getattr(self, "dead", False): raise RuntimeError("closed")
        self.out.append(m)
    def push(self, m): self.q.put_nowait(json.dumps(m))
    def kinds(self): return [m["type"] for m in self.out]

class Session:
    def __init__(self, script): self.script = script; self.sent = []; self.wake = asyncio.Queue()
    async def receive(self):
        while True:
            m = await self.script.get()
            if isinstance(m, Exception): raise m
            yield m
            if m.server_content and m.server_content.turn_complete: return
    async def send_client_content(self, turns, turn_complete): self.sent.append(("text", turns.parts[0].text, turn_complete))
    async def send_tool_response(self, function_responses): self.sent.append(("tool", function_responses))
    async def send_realtime_input(self, **k): self.sent.append(("rt", k))

class Client:
    def __init__(self): self.sessions = []; self.script = asyncio.Queue(); self.aio = self; self.live = self
    def connect(self, model, config):
        c = self
        class CM:
            async def __aenter__(s): c.sessions.append(Session(c.script)); return c.sessions[-1]
            async def __aexit__(s, *a): return False
        return CM()
SC = lambda **k: types.LiveServerMessage(server_content=types.LiveServerContent(**k))
CALL = lambda name, args, i="c1": types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[types.FunctionCall(id=i, name=name, args=args)]))
HEARD = lambda t: SC(input_transcription=types.Transcription(text=t))
SAID = lambda t: SC(output_transcription=types.Transcription(text=t))
WORN = [{"id": "cap", "slot": "headwear", "name": "캡", "category": "accessory"}, {"id": "coat", "slot": "outer", "name": "코트", "category": "outer"}]
HELLO = {"type": "hello", "closet": [{"id": "01", "name": "재킷", "category": "outer"}], "worn": WORN}

async def start(client, hello=None):
    L.make_gemini_live_client = lambda: client
    ws = WS(); ws.push(hello or HELLO); task = asyncio.create_task(L.handle_live_websocket(ws)); await asyncio.sleep(0.1)
    return ws, task
async def main():
    garment = {"name": "새 재킷", "brand": "Chanel", "category": "outer", "price": "1원", "retailer": "r", "slot": "outer", "image": "", "cutout": ""}
    # model forgot the tool -> applied once; a tool ran -> never applied
    c = Client(); ws, t = await start(c)
    for m in (HEARD("모자는 "), HEARD("벗겨 줘"), SAID("네"), SC(turn_complete=True)): c.script.put_nowait(m)
    await asyncio.sleep(0.1); ok([m["garment_ids"] for m in ws.out if m["type"] == "take_off"] == [["cap"]], "모델이 말만 해도 모자를 벗김")
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05); ok(ws.kinds().count("take_off") == 1, "두 번 벗기지 않음")
    F.search_and_create_garment = lambda *a: (a[3]("Chanel", "새 재킷"), garment)[1]
    for m in (HEARD("코트 벗겨 줘 새로"), CALL("search_and_try_on", {"items": [{"query": "재킷", "category": "outer"}]})): c.script.put_nowait(m)
    await asyncio.sleep(0.3); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.1)
    ok("import_and_wear" in ws.kinds() and ws.kinds().count("take_off") == 1, "방금 입힌 옷은 벗기지 않음")
    for m in (HEARD("가방 추천해 줘"), CALL("wear_from_closet", {"garment_id": "01"}, "c2")): c.script.put_nowait(m)
    await asyncio.sleep(0.1); ok("try_on" not in ws.kinds(), "요청하지 않은 옷장 옷은 거절")
    # details, prices and links are always shown as cards
    n = ws.kinds().count("item_info")
    for m in (HEARD("각각 상세 정보"), CALL("show_item_info", {}, "c9")): c.script.put_nowait(m)
    await asyncio.sleep(0.1); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    ok(ws.kinds().count("item_info") == n + 1, "상세 정보를 카드로 한 번 표시")
    for m in (HEARD("주문할 수 있는 링크 각각 알려 줘"), SAID("네"), SC(turn_complete=True)): c.script.put_nowait(m)
    await asyncio.sleep(0.1); ok(ws.kinds().count("item_info") == n + 2, "모델이 말만 해도 링크 카드 표시")
    for m in (HEARD("오늘 날씨 정보 알려 줘"), SAID("네"), SC(turn_complete=True)): c.script.put_nowait(m)
    await asyncio.sleep(0.1); ok(ws.kinds().count("item_info") == n + 2, "날씨 질문에는 카드 없음")
    ok(L.spoken_won("1,320,000원") == "백삼십이만 원", "가격 읽기 백삼십이만 원")
    ok("'지은 님'" in L._instruction({}, {"name": "지은"}, {}, [], {}, [], {}) and L._call_name({"name": "사모님"}) == "사모님", "이름 호칭")
    # nothing is said into the customer's sentence
    import base64, numpy as np
    MIC = lambda amp: {"type": "audio", "data": base64.b64encode((np.random.default_rng(0).normal(0, amp, 1280)).astype(np.int16).tobytes()).decode()}
    b = next(iter(L._live.values())); say = c.sessions[-1].sent
    for _ in range(5): ws.push(MIC(40))
    for _ in range(4): ws.push(MIC(3000))
    await asyncio.sleep(0.05); n = len([s for s in say if s[0] == "text"]); note = asyncio.create_task(b._tell("[진행 상황] x"))
    b._absorb_context(HELLO | {"profile": {"name": "새이름"}}); await b._flush_ctx(); await asyncio.sleep(1.5)
    ok(len([s for s in say if s[0] == "text"]) == n, "고객이 말하는 동안 아무것도 끼어들지 않음")
    c.script.put_nowait(SAID("네")); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(1.4)
    ok(note.done() and any("[진행 상황] x" in s[1] for s in say if s[0] == "text"), "고객 말이 끝나고 답한 뒤에 이어서 말함")
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    # brief and quiet: one comment per outfit, no second question, silence when asked for it
    ok(L.wants_quiet("조용히 해 줘") and L.wants_quiet("말이 너무 많아") and not L.wants_quiet("조용한 색 코트 찾아 줘"), "조용히 해 달라는 말 구분")
    b.voice_at = -99; b.unanswered = False
    async def fit(q, said):
        c.script.put_nowait(HEARD(q)); c.script.put_nowait(SAID(said)); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.1)
        n = len(say); b._start_fitting(); await b._on_fitted(True); return [s for s in say[n:] if s[0] == "text"]
    r = await fit("코트 찾아 줘", "어디 입고 가세요?"); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    ok(len(r) == 1 and r[0][2] and "질문은 하지 마세요" in r[0][1], "답을 안 한 질문이 있으면 더 묻지 않음")
    r = await fit("조용히 해", "네"); ok(len(r) == 1 and not r[0][2], "조용히 하라면 입힌 뒤에도 말하지 않음")
    r = await fit("신발도 찾아 줘", "네"); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05); ok(r[0][2], "다음 요청부터 다시 말함")
    # backdrop
    F.paint_backdrop = lambda place, portrait: b"jpg"
    c.script.put_nowait(CALL("change_background", {"scene": "pink"}, "b1")); c.script.put_nowait(CALL("change_background", {"scene": "pink"}, "b0")); await asyncio.sleep(0.1)
    ok(len([m for m in ws.out if m["type"] == "backdrop"]) == 1, "같은 배경 요청은 한 번만"); b.backdrop_at = -99; c.script.put_nowait(CALL("change_background", {"scene": "custom", "place": "파리 거리"}, "b2")); await asyncio.sleep(0.2)
    got = [m for m in ws.out if m["type"] == "backdrop"]; ok(got[0].get("scene") == "pink" and got[1]["image"].startswith("data:image/jpeg"), "말로 배경 바꾸기")
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    ok("로로피아나" in L._instruction({}, L._clean_profile({"brands": ["로로피아나"], "colors": ["카멜", 3]}), {}, [], {}, [], {}), "선호 브랜드와 컬러 전달")
    ok("share_look" in L._instruction({}, {}, {}, [], {}, [], {}) and "Instagram" in L._instruction({}, {}, {}, [], {}, [], {}), "시스템 지시에 SNS 공유 기능 포함")
    # share_look tool: works with a fitted look, refuses without one
    b.has_look = True
    c.script.put_nowait(CALL("share_look", {"format": "story", "network": "instagram", "caption": "가을 산책\n\n#OOTD"}, "s1"))
    await asyncio.sleep(0.1)
    sh = [m for m in ws.out if m["type"] == "share_look"]
    ok(len(sh) == 1 and sh[0] == {"type": "share_look", "format": "story", "network": "instagram", "caption": "가을 산책\n\n#OOTD"}, f"말로 공유 창 열기 {sh}")
    b.has_look = False; b.saved_looks = []
    n_sent = len(say)
    c.script.put_nowait(CALL("share_look", {"format": "bad"}, "s2"))
    await asyncio.sleep(0.1)
    ok(len([m for m in ws.out if m["type"] == "share_look"]) == 1 and any(s[0] == "tool" and "error" in str(s[1]) for s in say[n_sent:]), "입은 룩 없으면 공유 거부")
    b.has_look = True
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    # mid-session avatar switch: emits explicit persona directive and drops stale resumption handle
    L._remember_handle(b.sid, "stale-handle")
    b._absorb_context(HELLO | {"profile": {"name": "이동욱", "gender": "남성", "height_cm": 178, "weight_kg": 78}, "appearance": {"gender_presentation": "남성"}})
    await b._flush_ctx()
    ok(L._recall_handle(b.sid) is None, "아바타 전환 시 이전 세션 재개 핸들 제거")
    n_sw = len(say)
    b._absorb_context(HELLO | {"profile": {"name": "김자연", "gender": "여성", "height_cm": 168, "weight_kg": 52}, "appearance": {"gender_presentation": "여성"}})
    await b._flush_ctx()
    sw_txt = [s[1] for s in say[n_sw:] if s[0] == "text"]
    ok(len(sw_txt) == 1 and "[중요: 아바타·고객 전환" in sw_txt[0] and "'자연 님'" in sw_txt[0] and "여성, 168cm, 52kg" in sw_txt[0], f"여성 전환 시 페르소나 지시 전달 {sw_txt}")
    n_same = len(say)
    b._absorb_context(HELLO | {"profile": {"name": "김자연", "gender": "여성", "height_cm": 168, "weight_kg": 52}, "appearance": {"gender_presentation": "여성"}})
    await b._flush_ctx()
    ok(len(say) == n_same and b.pending_notice is None, "동일 페르소나 재전송 시 중복 전환 알림 없음")
    # stale session resumption handle must not be saved while persona differs from initial session instruction
    await b._on_response(types.LiveServerMessage(session_resumption_update=types.LiveServerSessionResumptionUpdate(resumable=True, new_handle="old-sys-handle")))
    ok(L._recall_handle(b.sid) is None, "전환 직후 구 시스템 지시 핸들 저장 차단")
    n_back = len(say)
    b._absorb_context(HELLO | {"profile": {"name": "이동욱", "gender": "남성", "height_cm": 178, "weight_kg": 78}, "appearance": {"gender_presentation": "남성"}})
    await b._flush_ctx()
    bk_txt = [s[1] for s in say[n_back:] if s[0] == "text"]
    ok(len(bk_txt) == 1 and "'동욱 님'" in bk_txt[0] and "남성, 178cm, 78kg" in bk_txt[0], f"남성 복귀 시 페르소나 지시 전달 {bk_txt}")
    # eight sessions that each worked and then died: the customer never sees an error
    for i in range(8):
        c.script.put_nowait(SAID("네")); c.script.put_nowait(SC(turn_complete=True)); c.script.put_nowait(RuntimeError("1011 internal")); await asyncio.sleep(0.05)
    ok("error" not in ws.kinds() and len(c.sessions) >= 9, f"세션이 {len(c.sessions)-1}번 끊겨도 오류 없음")
    # browser drops in the middle of a search; the result is delivered after it returns
    gate = __import__("threading").Event()
    F.search_and_create_garment = lambda *a: (gate.wait(5), garment)[1]
    sid = ws.out[0]["sid"]; n = len(c.sessions)
    c.script.put_nowait(CALL("search_and_try_on", {"items": [{"query": "재킷", "category": "outer"}]}, "c3")); await asyncio.sleep(0.1)
    ws.dead = True; ws.q.put_nowait(None); await asyncio.sleep(0.1); ok(t.done(), "끊긴 소켓 정리"); gate.set(); await asyncio.sleep(0.2)
    ws2, t2 = await start(c, {**HELLO, "sid": sid})
    k = ws2.kinds(); ok(k[0] == "ready" and "import_and_wear" in k and "search_done" in k, f"재접속 후 검색 결과 전달 {k}")
    ok(len(c.sessions) == n and any(s[0] == "tool" for s in c.sessions[-1].sent), "Gemini 대화가 그대로 유지됨")
    ws2.push({"type": "stop"}); await asyncio.sleep(0.1); ok(t2.done() and not L._live, "종료 시 남는 작업 없음")
    # really unreachable -> one clear message
    class Down(Client):
        def connect(self, model, config): raise RuntimeError("down")
    real = asyncio.sleep; L.asyncio = T.SimpleNamespace(**{**vars(asyncio), "sleep": lambda s: real(0)})
    ws3, t3 = await start(Down()); await real(0.1); ok(ws3.kinds() == ["error"] and t3.done(), "접속 불가면 안내 1회 후 종료")
asyncio.run(main())
print("RESULT", "ALL PASS" if not bad else f"FAILED {bad}"); sys.exit(bool(bad))
