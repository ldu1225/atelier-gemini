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
    # leaked tool-call markup must never reach the browser (even streamed 1 char at a time) and must rescue-execute
    exact_leak = '원하시는 느낌을 살리기 어렵지만, 요청하신 페도라를 찾아 바로 착용해 드릴게요. <function_calls> <tool_code> {"items": [{"category": "headwear", "query": "남성 클래식 울 페도라"}]} </tool_code> </function_calls>'
    scrubber = L._TranscriptScrubber()
    streamed = "".join(scrubber.feed(ch) for ch in exact_leak) + scrubber.flush_end()
    ok("<function_calls>" not in streamed and "tool_code" not in streamed and "headwear" not in streamed and streamed.strip().endswith("착용해 드릴게요.") and scrubber.leaked, f"1글자 스트리밍 태그 차단 {streamed!r}")
    for sample in (
        '좋아요. <function_calls><tool_code>{"items":[{"query":"a"',
        '잠시만요 <thought>숨긴 생각</thought> 네.',
        '볼게요 ```tool_code\n{"items":[{"query":"x"}]}\n```',
        '볼게요 print(default_api.search_and_try_on(items=[]))',
        '볼게요 <call:search_and_try_on{"items":[{"query":"y"}]}>',
        '볼게요 {"items": [{"query": "z", "category": "headwear"}]}',
    ):
        sc = L._TranscriptScrubber()
        out_s = "".join(sc.feed(ch) for ch in sample) + sc.flush_end()
        ok(not any(tok in out_s for tok in ("function_calls", "tool_code", "thought", "default_api", "search_and_try_on", "headwear", "```")), f"변형 누출 차단 {sample[:20]!r} -> {out_s!r}")
    sc_ko = L._TranscriptScrubber()
    ok(("".join(sc_ko.feed(ch) for ch in "<샤넬> 신상이에요.") + sc_ko.flush_end()) == "<샤넬> 신상이에요.", "정상 한글 꺾쇠 보존")
    ok(L._normalize_category("headwear", "남성 페도라") == "accessory" and L._normalize_category("bag") == "accessory", "세부 슬롯 카테고리 정규화")
    for yes in ("그래도 페도라를 하나 씌워 줘 봐.", "아니, 페도라 씌워 달라고.", "블랙 코트 입혀 줘", "로퍼 신겨 주세요"):
        ok(L.wants_try_on(yes), f"시착 요청 감지: {yes}")
    for no in ("페도라는?", "페도라 씌우면 어때?", "페도라 쓰지 마", "옷장에 있는 코트 입혀 줘", "코트 찾아 줘", "가방 추천해 줘", "모자 벗겨 줘", "페도라 가격 알려줘"):
        ok(not L.wants_try_on(no), f"시착 오탐 방지: {no}")
    # live bridge end-to-end: streamed leak is stripped from WS AND triggers rescue search with normalized accessory category
    rescued: list[tuple[str, str]] = []
    F.search_and_create_garment = lambda q, cat, *a: (rescued.append((q, cat)), garment)[1]
    out_before = len(ws.out)
    for m in (HEARD("아니, 페도라 씌워 달라고."), *[SAID(ch) for ch in exact_leak], SC(turn_complete=True)):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35)
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    shown_txt = "".join(m["text"] for m in ws.out[out_before:] if m["type"] == "transcript" and m["role"] == "stylist")
    ok("function_calls" not in shown_txt and "tool_code" not in shown_txt and "착용해 드릴게요." in shown_txt, f"WS 자막 누출 0건 {shown_txt!r}")
    ok(rescued == [("남성 클래식 울 페도라", "accessory")], f"누출 툴콜 자동 구제 실행 {rescued}")
    # model refuses explicit try-on without even leaking markup -> transcript rescue runs search
    rescued.clear()
    for m in (HEARD("그래도 페도라를 하나 씌워 줘 봐."), SAID("볼캡이 더 자연스러워요."), SC(turn_complete=True)):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35)
    c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    ok(len(rescued) == 1 and "페도라" in rescued[0][0] and rescued[0][1] == "accessory", f"시착 거절 시 자동 구제 실행 {rescued}")
    # interrupted mid-leak drops stub and does not trigger rescue or corrupt next turn
    rescued.clear()
    out_int = len(ws.out)
    for m in (HEARD("페도라 씌워 줘"), SAID("잠시만요 <function_calls><tool_code>{\"items\":[{\"query\":\"x\""), SC(interrupted=True)):
        c.script.put_nowait(m)
    await asyncio.sleep(0.1)
    int_txt = "".join(m["text"] for m in ws.out[out_int:] if m["type"] == "transcript" and m["role"] == "stylist")
    ok("function_calls" not in int_txt and "잠시만요" in int_txt and not rescued, f"인터럽트 중 미완성 태그 차단 {int_txt!r}")
    c.script.put_nowait(SAID("정상 응답이에요.")); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.1)
    ok("정상 응답이에요." in "".join(m["text"] for m in ws.out[out_int:] if m["type"] == "transcript"), "인터럽트 후 다음 턴 정상 출력")
    # persona & anti-refusal rules present in system instruction
    inst = L._instruction({}, {}, {}, [], {}, [], {})
    ok("빈말·아부는 절대 하지 않습니다" in inst and "시착 거절 절대 금지" in inst and "<function_calls>" not in inst and "꺾쇠 태그" in inst and "browse_items" in inst and "OO 스타일" in inst, "직설 첨언·거절금지·보기전용·정품브랜드 지시 포함")
    # browse-only intent & multi-item count helpers
    for yb in ("입히진 말고 보여주기만 해 봐.", "입히지 말고 리스트만 보여줘", "미우미우 가방을 좀 몇 개 보고 싶어.", "여러 개 알려줘", "후보 비교해 줘"):
        ok(L.wants_browse_only(yb) and not L.wants_try_on(yb), f"보기 전용 감지: {yb}")
    ok(L.requested_count("미우미우 가방 몇 개 보고 싶어") == 3 and L.requested_count("가방 4개 보여줘") == 4 and L.requested_count("코트 두 벌") == 2, "다중 개수 파싱")
    # hard override: even if model calls search_and_try_on on a view-only request, it MUST emit browse_item (never import_and_wear)
    orig_expand = F.expand_product_queries
    F.expand_product_queries = lambda q, c, n, a=None: [(f"{q} 모델{i}", c or "accessory") for i in range(1, n + 1)]
    F.search_and_create_garment = lambda q, cat, *a: {"name": q[-20:], "brand": "Miu Miu", "category": "accessory", "price": "3,200,000원", "retailer": "미우미우 공식몰", "slot": "bag", "image": "", "cutout": ""}
    out_br = len(ws.out)
    for m in (HEARD("입히진 말고 보여주기만 해 봐."), CALL("search_and_try_on", {"items": [{"query": "미우미우 미니백", "category": "accessory"}]}, "br1")):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    br_msgs = ws.out[out_br:]
    br_kinds = [m["type"] for m in br_msgs]
    ok(br_kinds.count("browse_item") == 3 and "import_and_wear" not in br_kinds, f"보기 전용 강제 전환(입힘0, 카드3): {br_kinds}")
    # empty-promise / followup '찾아봐.' rescue for Miu Miu bags (even right after previous search's search_done)
    out_mm = len(ws.out)
    for m in (HEARD("난 프라다 말고 미우미우 가방을 좀 몇 개 보고 싶어."), SAID("네, 바로 미우미우 가방으로 찾아볼게요."), SC(turn_complete=True)):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    mm_msgs = [m for m in ws.out[out_mm:] if m["type"] == "browse_item"]
    ok(len(mm_msgs) == 3 and all("프라다" not in m["garment"]["name"] and "미우미우" in m["garment"]["name"] for m in mm_msgs), f"빈말 시 미우미우 3개 자동 검색: {[m['garment']['name'] for m in mm_msgs]}")
    # followup '찾아봐.' keeps browse-only mode (wear=False) and count=3 even if model invokes search_and_try_on
    out_fu = len(ws.out)
    for m in (HEARD("찾아봐."), CALL("search_and_try_on", {"items": [{"query": "미우미우 가방", "category": "accessory"}]}, "fu1")):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    fu_kinds = [m["type"] for m in ws.out[out_fu:]]
    ok(fu_kinds.count("browse_item") == 3 and "import_and_wear" not in fu_kinds, f"후속 찾아봐 보기전용 유지: {fu_kinds}")
    # slotless '입히진 말고 보여주기만 해 봐.' extracts only the last question sentence from prev_stylist_said
    b.prev_stylist_said = "크롭 니트와 스커트 비율이 돋보여요. 가볍게 들 미니백도 함께 볼까요?"
    b.last_request_text = ""
    b._garment_id_by_sig.clear()
    b.closet["live-reused-1"] = {"name": "여성 미니백 모델1", "brand": "Miu Miu", "category": "accessory", "price": "3,200,000원", "retailer": "미우미우 공식몰", "price_checked": False}
    b.profile["gender"] = "여성"
    out_sl = len(ws.out)
    for m in (HEARD("입히진 말고 보여주기만 해 봐."), SAID("알겠어요, 가벼운 미니백 보여드릴게요."), SC(turn_complete=True)):
        c.script.put_nowait(m)
    await asyncio.sleep(0.35); c.script.put_nowait(SC(turn_complete=True)); await asyncio.sleep(0.05)
    sl_msgs = [m for m in ws.out[out_sl:] if m["type"] == "browse_item"]
    sl_names = [m["garment"]["name"] for m in sl_msgs]
    sl_ids = {m["garment"]["id"] for m in sl_msgs}
    ok(len(sl_msgs) == 3 and all("미니백" in n and "니트" not in n for n in sl_names) and "live-reused-1" in sl_ids, f"직전 제안 문장 추출 + live ID 재사용: {sl_names} {sl_ids}")
    # duplicate brand phrase cleanup
    q_dup, c_dup = L._extract_try_on_query("미우미우 감성이 아닌 미우미우 브랜드의 가방을 찾으라고.", "여성")
    ok(q_dup == "여성 미우미우 가방" and c_dup == "accessory", f"중복 브랜드명 정리: {q_dup!r} {c_dup!r}")
    # email_look tool sends WS event with truthful compose message when SMTP is not configured
    b.has_look = True
    out_em = len(ws.out); say_em = len(say)
    c.script.put_nowait(CALL("email_look", {"to": "dulee 골뱅이 google.com", "note": "오늘 룩"}, "em1"))
    await asyncio.sleep(0.1)
    em_ws = [m for m in ws.out[out_em:] if m["type"] == "email_look"]
    em_tool = [s[1] for s in say[say_em:] if s[0] == "tool"]
    ok(em_ws == [{"type": "email_look", "to": "dulee@google.com", "note": "오늘 룩"}] and any("SMTP" in str(x) for x in em_tool), f"이메일 툴 전달: {em_ws}")
    # adjust_wearing leak scrubbing, intent exclusion, and style-preserving _clean_worn
    sc_adj = L._TranscriptScrubber()
    out_adj = "".join(sc_adj.feed(ch) for ch in '옮겨 드릴게요. adjust_wearing(slot="bag", style="left_hand")') + sc_adj.flush_end()
    ok("adjust_wearing" not in out_adj and "left_hand" not in out_adj and sc_adj.leaked, f"adjust_wearing 누출 차단 {out_adj!r}")
    ok(L._infer_tool_from_obj({"slot": "bag", "style": "left_hand", "garment_id": "b1"}) == ("adjust_wearing", {"slot": "bag", "style": "left_hand", "garment_id": "b1"}), "adjust_wearing JSON 추론")
    ok(not L.wants_take_off("셔츠 밖으로 빼 줘") and not L.wants_try_on("코트 어깨에 걸쳐 줘"), "착용 스타일 조정 문구 오탐 방지")
    cw = L._clean_worn([{"id": "b1", "slot": "bag", "name": "토트백", "category": "accessory", "style": "left_hand", "bag_side": "left_hand"}])
    ok(cw[0]["style"] == "left_hand" and cw[0]["bag_side"] == "left_hand", "_clean_worn style/bag_side 보존")
    ok("adjust_wearing" in inst, "시스템 지시에 adjust_wearing 포함")
    F.expand_product_queries = orig_expand
    # restore fast dummy garment search for subsequent tests
    F.search_and_create_garment = lambda *a: (a[3]("Chanel", "새 재킷"), garment)[1]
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
