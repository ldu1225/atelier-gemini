"""Offline regression for budgets and the design studio (no network, no model calls)."""
import asyncio
import base64
import io
import json
import os
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "test-project")

from PIL import Image, ImageDraw  # noqa: E402

from backend.services import design_studio as D, fashion_ai as F, live_bridge as L  # noqa: E402

bad: list[str] = []


def ok(cond: Any, msg: str) -> None:
    print("  PASS" if cond else "  FAIL", msg)
    if not cond:
        bad.append(msg)


def raises(kind: type[BaseException], fn: Any, *args: Any, **kw: Any) -> bool:
    try:
        fn(*args, **kw)
    except kind:
        return True
    return False


def jpeg(size: tuple[int, int] = (960, 1280), box: bool = True) -> bytes:
    img = Image.new("RGB", size, "white")
    if box:
        ImageDraw.Draw(img).rectangle((size[0] // 3, size[1] // 4, size[0] * 2 // 3, size[1] * 3 // 4), fill="#224488")
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return buf.getvalue()


def budgets() -> None:
    cases: dict[str, Any] = {
        "이런 비슷한 룩을 원하긴 하지만 내 예산은 1,000,000원밖에 없어. 좀 잘 찾아볼래?": (1_000_000, False),
        "예산 백만 원으로 맞춰줘": (1_000_000, False),
        "오십만원 이하 구두": (500_000, False),
        "예산 30만원대": (399_999, False),
        "각각 20만원 이하로": (200_000, True),
        "백오십만 원 안에서": (1_500_000, False),
        "1만 5천원 이하 양말": (15_000, False),
        "3만 5,000원 이하": (35_000, False),
        "십오만 오천원 이하": (155_000, False),
        "예산 100만원, 가방은 50만원까지": (1_000_000, False),
        "예산을 100만원에서 150만원으로 늘려줘": (1_500_000, False),
        "이 가방 300만원짜리인데 예산은 백만원이야": (1_000_000, False),
    }
    cases |= {
        text: (won, False)
        for text, won in {
            "아무리 비싸도 50만원 이하로": 500_000,
            "비싸도 백만 원 안에서": 1_000_000,
            "원래 예산은 100만원인데 50만원까지만 쓸래": 500_000,
            "예산 3백만원": 3_000_000,
            "3천만 원 이하": 30_000_000,
            "3백 50만원 이하": 3_500_000,
            "150만원짜리 가방 찾아줘": 1_500_000,
            "만원 이하 양말": 10_000,
            "가방은 50만원 이하로 찾아줘": 500_000,
            "50만원 정도로 찾아줘": 500_000,
            "50만원 내에서": 500_000,
            "100만원 이상은 안 돼": 1_000_000,
            "백만원 넘기면 안돼": 1_000_000,
            "총 100만원으로 재킷이랑 바지": 1_000_000,
            "100만원 있어": 1_000_000,
        }.items()
    }
    for text, (won, each) in cases.items():
        ok(F.parse_budget(text) == {"won": won, "each": each}, f"예산 해석: {text} -> {F.parse_budget(text)}")
    ok(F.parse_budget("예산은 상관없어") == {}, "예산 해제")
    for text, won in {"예산에서 20만원 줄여줘": 800_000, "예산 50만원 더 올려줘": 1_500_000, "예산 120만원으로 올려줘": 1_200_000}.items():
        ok((F.parse_budget(text, 1_000_000) or {}).get("won") == won, f"정한 예산에서 {text} -> {F.parse_budget(text, 1_000_000)}")
    for text in ("이 가방 300만원 있던데 어때", "친구가 300만원에 샀대 비슷한 거 찾아줘", "300만원으로 올랐네"):
        ok(F.parse_budget(text, 1_000_000) is None, f"가격 이야기는 예산이 아님: {text}")
    ok(F.parse_budget("예산은 이제 상관없어") == {}, "이제 상관없다고 하면 해제")
    ok(F.parse_budget("비싸도 괜찮아") == {}, "비싸도 괜찮다고 하면 해제")
    ok(F.parse_budget("그럼 50만원으로 줄여줘") is None and F.parse_budget("그럼 50만원으로 줄여줘", 1_000_000) == {"won": 500_000, "each": False}, "정한 예산을 나중에 바꾸기")
    for text in (
        "", "코트 찾아줘", "내 예산이 얼마일까", "2027년 트렌드 알려줘", "편하지만 무릎까지 오는 코트 보여줘", "그만 보여주고 무릎까지 오는 치마 찾아줘",
        "잠깐만 발목까지 오는 바지로 입혀줘", "이만 하면 됐어 최대한", "이거 300만원짜리네 너무 비싸", "300만원짜리 말고 더 싼 거", "얼마든지 기다릴게", "100만원 이상 되는 가방",
    ):
        ok(F.parse_budget(text) is None, f"예산 아님: {text!r}")
    for raw, won in {"9,142,700원": 9_142_700, "$395": 612_250, "HK$2,000": 0, "": 0, "부티크 문의": 0, "30,000 JPY": 330_000, "¥3,000": 675_000, "€1.290": 2_386_500, "€1.290,00": 2_386_500, "1,250.00 EUR": 2_312_500}.items():
        ok(F.price_in_won(raw) == won, f"원화 환산 {raw!r} -> {F.price_in_won(raw)}")
    outfit = [("블랙 슬립 드레스", "dress"), ("블랙 미니 숄더백", "accessory"), ("블랙 슬링백", "shoes")]
    caps = F.split_budget(outfit, {"won": 1_000_000, "each": False})
    ok(sum(caps) <= 1_000_000 and min(caps) > 100_000, f"한 벌 합계가 예산 안 {caps}")
    ok(F.split_budget([("가방 A", "accessory"), ("가방 B", "accessory")], {"won": 500_000}) == [500_000, 500_000], "같은 부위 후보는 각자 예산 전체")
    ok(F.split_budget(outfit, {"won": 200_000, "each": True}) == [200_000] * 3, "하나당 예산")
    ok(F.split_budget(outfit, {}) == [0, 0, 0], "예산 없음")


def over_budget_search() -> None:
    """The model keeps offering Dior; only the answer inside the budget may get through."""
    kept = (F._ask_json, F._product_photo, F._generate_image)
    asked: list[str] = []
    offers: list[dict[str, Any]] = []

    def fake_ask(prompt: Any, **_: Any) -> tuple[dict[str, Any], list[Any], str]:
        asked.append(prompt if isinstance(prompt, str) else "")
        return (offers.pop(0) if offers else {"found": False}), [], ""

    F._ask_json = fake_ask  # type: ignore[assignment]
    try:
        dior = {"found": True, "brand": "Dior", "name": "레이디 디올 백", "price": "9,142,700원", "category": "accessory", "retailer": "디올"}
        offers[:] = [dict(dior), dict(dior, price="가격 문의"), dict(dior, price="$5,900")]
        found: list[Any] = []
        ok(raises(F.UserError, F.search_and_create_garment, "블랙 미니 백", "accessory", {}, lambda *a: found.append(a), 300_000, "예산은 100만원"), "예산 초과 상품만 나오면 거절")
        ok(len(asked) == 3 and not found, f"세 번까지 다시 찾고, 초과 상품은 화면에 알리지 않음 ({len(asked)}회)")
        ok("300,000원 이하" in asked[0] and "9,142,700원" in asked[1], "프롬프트에 상한과 탈락 상품이 들어감")
    finally:
        F._ask_json, F._product_photo, F._generate_image = kept


def intents() -> None:
    closed: dict[str, Any] = {}
    editing = {"open": True, "stage": "edit", "sketches": [{"n": 1, "title": "A"}, {"n": 2, "title": "B"}], "selected": {"n": 1, "title": "A"}}
    picking = {"open": True, "stage": "pick", "sketches": [{"n": 1, "title": "A"}, {"n": 2, "title": "B"}]}
    for text, studio, want in (
        ("내년 트렌드로 옷 디자인해 줘", closed, "sketch"),
        ("벨벳 재킷 시안 그려 줘", closed, "sketch"),
        ("코트 찾아 입혀 줘", closed, None),
        ("디자인이 마음에 들어", closed, None),
        ("2번으로 할게", picking, "pick"),
        ("소매를 더 짧게 해 줘", editing, "edit"),
        ("여기 포켓 달아 줘", editing, "edit"),
        ("이걸로 입어 볼래", editing, "wear"),
        ("아까 걸로 되돌려 줘", editing, "previous"),
        ("이 카라 어때?", editing, None),
        ("비슷한 상품 찾아 줘", editing, None),
        ("배경을 바꿔 줘", editing, None),
        ("입혀 줘", editing, "wear"),
        ("2번으로 할게", dict(editing), "pick"),
        ("구찌 가방 입혀줘", editing, None),
        ("코트 입혀줘", editing, None),
        ("샤넬 걸로 입혀줘", editing, None),
        ("예산 100만원으로 줄여줘", editing, None),
        ("이번 시안이 마음에 들어", editing, None),
        ("디자인도 하얀 걸로 입혀줘", closed, None),
    ):
        got = L.wants_design(text, studio)
        ok((got or {}).get("action") == want, f"의도 {text!r} -> {got}")
    ok(L.wants_design("2번으로 할게", picking) == {"action": "pick", "number": 2}, "번호 인식")
    dirty = L._clean_studio({"open": "yes", "stage": "<b>", "sketches": [{"n": 999, "title": "x"}, {"n": 1, "title": "가" * 90}, 3], "marks": {"strokes": 9999, "notes": [1, "포켓"]}, "selected": {"n": True}})
    ok(dirty["open"] is False and dirty["stage"] == "trend" and len(dirty["sketches"]) == 1 and len(dirty["sketches"][0]["title"]) <= 24, "브라우저 상태 정리")
    ok(dirty["customer_marks"] == {"strokes": 99, "notes": ["포켓"]} and "selected" not in dirty, "그림·코멘트 상한")
    ok(L._clean_studio("x") == {}, "잘못된 형식 무시")


def sketches() -> None:
    rows = D.clean_pieces([{"category": "outer", "name": "재킷", "detail": "d"}, {"category": "spaceship", "name": "x"}, "x", {"category": "bottom", "name": "팬츠"}, {"category": "top", "name": "니트"}, {"category": "shoes", "name": "구두"}])
    ok(len(rows) <= 3 and all(r["category"] in F.CATEGORIES for r in rows) and all("closed" in r for r in rows), f"옷 목록 정리 {[r['category'] for r in rows]}")
    ok(D.on_sheet(Image.new("RGB", (400, 1600), "white")).size == (960, 1280) and D.on_sheet(Image.new("RGB", (1600, 400), "white")).size == (960, 1280), "어떤 비율이든 같은 종이")
    kept = (F._generate_image, D._check_edit)
    prompts: list[Any] = []
    checks: list[dict[str, Any]] = []
    F._generate_image = lambda parts, aspect: (prompts.append(parts), Image.new("RGB", (768, 1024), "white"))[1]  # type: ignore[assignment]
    D._check_edit = lambda *a: checks.pop(0)  # type: ignore[assignment]
    piece = [{"category": "outer", "name": "재킷", "detail": "", "color": "", "closed": True}]
    good = {"title": "새 재킷", "pieces": piece, "missing": [], "leftover": False, "summary": "포켓을 달았습니다."}
    try:
        checks[:] = [dict(good, missing=["포켓"], leftover=True), dict(good)]
        out = D.revise(jpeg(), jpeg(), "포켓 달아 줘", [{"n": 1, "text": "여기"}], ["#b3202c"], piece, "재킷")
        ok(out["missing"] == [] and out["title"] == "새 재킷" and len(prompts) == 2, "빠진 수정은 한 번 더 그림")
        checks[:] = [dict(good, missing=["포켓"]), dict(good, missing=["포켓", "단추"])]
        out = D.revise(jpeg(), None, "포켓과 단추", [], [], piece, "재킷")
        ok(out["missing"] == ["포켓"], "두 번 다 부족하면 나은 쪽을 쓰고 남은 요청을 알림")
        ok(raises(F.UserError, D.revise, jpeg(), None, "", [], [], piece, "재킷"), "바꿀 내용이 없으면 거절")
    finally:
        F._generate_image, D._check_edit = kept


def api() -> None:
    from fastapi.testclient import TestClient

    from backend import main

    client = TestClient(main.app)  # no lifespan: nothing is warmed up
    data = "data:image/jpeg;base64," + base64.b64encode(jpeg((64, 64))).decode()
    for path, body in (
        ("element", {"title": "", "visual": ""}),
        ("concepts", {"brief": "", "colors": [], "designs": []}),
        ("read", {"image": "https://example.com/a.jpg"}),
        ("read", {"image": "data:image/jpeg;base64,AAAA"}),
        ("revise", {"image": data, "comment": "", "pieces": []}),
        ("garment", {"image": data, "piece": {}}),
        ("garment", {"image": "", "piece": {"category": "top", "name": "니트"}}),
    ):
        res = client.post(f"/api/design/{path}", json=body)
        ok(400 <= res.status_code < 500, f"잘못된 요청 /api/design/{path} -> {res.status_code}")


class Quiet(L._Bridge):
    """A bridge whose browser and model only take notes."""

    def __init__(self) -> None:
        self.ws_out: list[dict[str, Any]] = []
        self.told: list[str] = []
        self.designing = {}
        self.studio, self.budget = {}, {}
        self.user_text, self.last_request_text = "", ""
        self.acted = self.quiet = self.has_look = False
        self.shared_at = 0.0
        self.user_text_closed = True

    async def _ws_send(self, msg: dict[str, Any]) -> bool:  # type: ignore[override]
        self.ws_out.append(msg)
        return True

    async def _tell(self, text: str, *_: Any, **__: Any) -> None:  # type: ignore[override]
        self.told.append(text)


async def bridge() -> None:
    b = Quiet()
    res = await b._design({"action": "edit", "text": "포켓 달아 줘"})
    rid = b.ws_out[-1]["request_id"]
    ok(b.ws_out[-1]["type"] == "design" and b.ws_out[-1]["action"] == "edit" and "status" in res, "수정 요청이 화면으로 전달")
    ok("error" in await b._design({"action": "wear"}) and len(b.ws_out) == 1, "진행 중에는 겹쳐 보내지 않음")
    await b._on_design_done({"request_id": "design-unknown", "ok": True})
    ok(not b.told, "모르는 요청 번호 무시")
    await b._on_design_done({"request_id": rid, "ok": True, "title": "재킷", "summary": "포켓을 달았습니다", "missing": ["단추"]})
    ok(len(b.told) == 1 and b.told[0].startswith("[디자인]") and "단추" in b.told[0], "결과와 빠진 요청을 스타일리스트에게 알림")
    await b._on_design_done({"request_id": rid, "ok": True})
    ok(len(b.told) == 1, "같은 결과를 두 번 말하지 않음")
    await b._design({"action": "wear"})
    await b._on_design_done({"request_id": b.ws_out[-1]["request_id"], "ok": False, "cancelled": True})
    ok(len(b.told) == 1 and not b.designing, "고객이 취소하면 조용히 끝")
    ok("error" in await b._design({"action": "rm -rf"}), "모르는 동작 거절")
    b.user_text, b.has_look, b.shared_at = "방금 디자인한 룩 인스타 스토리로 공유해 줘", True, -99.0
    n = len(b.ws_out)
    await b._design({"action": "share"})
    await b._design({"action": "share"})
    ok(b.ws_out[n:] == [{"type": "share_look", "format": "story", "network": "instagram", "caption": ""}], "입은 뒤 공유는 착장 사진으로, 창은 한 번만")
    b.studio, b.shared_at = L._clean_studio({"open": True, "stage": "edit", "selected": {"n": 1, "title": "A"}}), -99.0
    await b._design({"action": "share"})
    b.studio["open"], b.shared_at, b.user_text = False, -99.0, "내가 그린 시안 공유해줘"
    await b._design({"action": "share"})
    ok(b.ws_out[-1]["type"] == "design", "시안을 콕 집으면 닫혀 있어도 시안을 공유")
    b.studio["open"], b.shared_at, b.user_text = True, -99.0, "스토리로 공유해 줘"
    await b._design({"action": "share"})
    ok(b.ws_out[-1]["type"] == "design" and b.ws_out[-1]["format"] == "story" and not b.designing, "스튜디오 안에서는 시안을 공유")
    b.studio = L._clean_studio({"open": True, "stage": "edit", "sketches": [{"n": 1, "title": "A"}], "selected": {"n": 1, "title": "A"}})
    b.user_text = "소매를 더 짧게 해 줘"
    n = len(b.ws_out)
    await b._design_if_model_forgot()
    await b._design_if_model_forgot()
    ok(len(b.ws_out) == n + 1 and b.ws_out[-1]["action"] == "edit", "모델이 툴을 빼먹어도 한 번만 수정")


async def talk_without_action() -> None:
    """The stylist said it would look and called nothing (or printed a broken tag): the search still happens, once."""
    from google.genai import types

    say = lambda t: types.LiveServerContent(output_transcription=types.Transcription(text=t))  # noqa: E731
    hear = lambda t: types.LiveServerContent(input_transcription=types.Transcription(text=t))  # noqa: E731
    done = types.LiveServerContent(turn_complete=True)

    def fresh() -> tuple[Any, list[str], list[Any]]:
        b = L._Bridge(type("WS", (), {"send_json": None})(), {"profile": {"gender": "여성"}})  # type: ignore[arg-type]
        told: list[str] = []
        started: list[Any] = []

        async def quiet(*_: Any, **__: Any) -> bool:
            return True

        async def tell(text: str, still: Any = None) -> None:
            if not still or still():
                told.append(text)

        b._ws_send = b._write = quiet
        b._tell = tell
        b._start_search = lambda call, args, wear=True: (started.append((args["items"], wear)), {"status": "ok"})[1]
        return b, told, started

    async def turn(b: Any, heard: str, said: str) -> None:
        if heard:
            await b._on_content(hear(heard))
        await b._on_content(say(said))
        await b._on_content(done)
        await asyncio.sleep(0)

    b, told, started = fresh()
    await turn(b, "거기에 어울리는 바지도 찾아서 입혀줘", "네, 바로 입혀 드릴게요.\n<function_calls>")
    ok(len(started) == 1 and started[0][1] and started[0][0][0]["query"] == "여성 바지" and not told, f"어울리는 바지: 도구 태그만 나와도 검색 {started}")

    look = "이런 비슷한 룩을 원하긴 하지만 내 예산은 1,000,000원밖에 없어. 좀 잘 찾아볼래?"
    b, told, started = fresh()
    b.worn = L._clean_worn([{"id": "d", "slot": "dress", "name": "블랙 새틴 드레스", "brand": "Dior", "category": "dress", "price": "9,000,000원"}])
    await turn(b, look, "백만 원 안에서 맞춰 볼게요. 검색 결과를 확인해 보세요.")
    ok(len(told) == 1 and "browse_items" in told[0] and not started, "말만 하면 실제로 실행하라고 한 번 요청")
    await turn(b, "", "네, 찾아보겠습니다.")
    ok(started == [([{"query": "여성 블랙 새틴 드레스", "category": "dress"}], False)], f"그래도 말만 하면 직접 검색 {started}")
    await turn(b, "", "골라 봤어요.")
    ok(len(started) == 1 and len(told) == 1, "두 번 검색하지 않음")

    b, told, started = fresh()
    await turn(b, look, "맞춰 볼게요.")
    await b._run_tool(types.FunctionCall(id="x", name="browse_items", args={"items": [{"query": "여성 드레스", "category": "dress"}]}))
    await turn(b, "", "찾는 중이에요.")
    ok(len(started) == 1, "요청을 받고 실행했으면 끼어들지 않음")

    for heard, said, why in (
        ("이런 룩 좀 찾아볼래?", "어떤 자리에 입으실 건가요?", "되묻는 답"),
        ("이 재킷 어때?", "어깨선이 좋네요.", "감상 질문"),
        ("내년 트렌드 좀 찾아봐", "내년엔 파란색이에요.", "트렌드 질문"),
        ("배경 좀 골라 줘", "해변이 좋겠어요.", "배경"),
        ("고마워 다음에 또 찾아올게", "언제든 오세요.", "인사"),
    ):
        b, told, started = fresh()
        await turn(b, heard, said)
        ok(not told and not started, f"끼어들지 않음: {why}")


async def budget_steps_once() -> None:
    """'50만원 더' is one step, however often the same sentence is read, even while its transcript is still growing."""
    from google.genai import types

    for text, won in (("예산 50만원 더 올려줘 바지도 입혀줘", 1_500_000), ("예산에서 20만원 줄여줘 바지도 입혀줘", 800_000)):
        b = L._Bridge(type("WS", (), {"send_json": None})(), {})  # type: ignore[arg-type]

        async def quiet(*_: Any, **__: Any) -> bool:
            return True

        b._ws_send = b._tell = b._write = b._search = quiet  # type: ignore[method-assign,assignment]
        call = type("Call", (), {"id": "s1"})()
        hear = lambda t: b._on_content(types.LiveServerContent(input_transcription=types.Transcription(text=t)))  # noqa: E731,B023

        async def answer() -> None:
            await b._on_content(types.LiveServerContent(output_transcription=types.Transcription(text="네, 찾아볼게요.")))

        await hear("예산은 100만원이야 재킷 찾아 입혀줘")
        b._start_search(call, {"items": [{"query": "재킷", "category": "outer"}]})
        await answer()
        await b._on_content(types.LiveServerContent(turn_complete=True))
        await hear(text[:-3])
        b._start_search(call, {"items": [{"query": "팬츠", "category": "bottom"}]})
        await hear(text[-3:])
        b._start_search(call, {"items": [{"query": "팬츠", "category": "bottom"}]})
        await answer()
        await b._on_content(types.LiveServerContent(turn_complete=True))
        ok(b.budget["won"] == won, f"한 번만 더하고 뺌: {text} -> {b.budget['won']:,}")
        await hear("예산 50만원 더 올려줘")
        b._start_search(call, {"items": [{"query": "팬츠", "category": "bottom"}]})
        ok(b.budget["won"] == won + 500_000, f"다음 발화에서는 바뀐 예산에서 다시 계산 -> {b.budget['won']:,}")
        await asyncio.sleep(0)


async def budget_across_turns() -> None:
    """Browse then wear, a raised budget, and two searches at once: the outfit never costs more than the customer said."""
    kept = F.search_and_create_garment
    shop = {"재킷": ("outer", "900,000원"), "팬츠": ("bottom", "800,000원"), "저렴한 팬츠": ("bottom", "90,000원"), "토트백": ("bag", "900,000원"), "새 재킷": ("outer", "500,000원")}
    gate = asyncio.Event()
    loop = asyncio.get_running_loop()

    def garment(q: str) -> dict[str, Any]:
        slot, price = shop[q]
        cat = "accessory" if slot == "bag" else slot
        return {"name": q, "brand": "브랜드", "category": cat, "slot": slot, "acc_slot": "", "price": price, "retailer": "몰", "page": "", "image": "x", "cutout": "x"}

    def fake(query: str, *_: Any) -> dict[str, Any]:
        asyncio.run_coroutine_threadsafe(gate.wait(), loop).result(5)
        return garment(query)

    F.search_and_create_garment = fake  # type: ignore[assignment]

    def fresh() -> tuple[Any, list[dict[str, Any]], list[str]]:
        b = L._Bridge(type("WS", (), {"send_json": None})(), {})  # type: ignore[arg-type]
        out: list[dict[str, Any]] = []
        told: list[str] = []

        async def send(msg: dict[str, Any]) -> bool:
            out.append(msg)
            return True

        async def tell(text: str, *_: Any, **__: Any) -> None:
            told.append(text)

        b._ws_send, b._tell = send, tell
        return b, out, told

    n = 0

    def ask(b: Any, text: str, *items: tuple[str, str], wear: bool = True) -> Any:
        nonlocal n
        n += 1
        b.user_text = text
        return b._start_search(type("Call", (), {"id": f"t{n}"})(), {"items": [{"query": q, "category": c} for q, c in items]}, wear=wear)

    async def settle(b: Any) -> None:
        await asyncio.gather(*b.tool_tasks.values())
        await asyncio.gather(*b.replies)

    def put_on(out: list[dict[str, Any]]) -> list[str]:
        return [m["garment"]["name"] for m in out if m["type"] == "import_and_wear"]

    try:
        gate.set()
        b, out, _ = fresh()
        ask(b, "예산은 100만원이야 가방 보여줘", ("토트백", "accessory"), wear=False)
        await settle(b)
        bag = next(m["garment"]["id"] for m in out if m["type"] == "browse_item")
        b.user_text = "첫 번째 거 입혀줘"
        ok("result" in await b._wear_from_closet(bag), "보여준 가방 입기")
        ask(b, "바지도 찾아 입혀줘", ("팬츠", "bottom"))
        await settle(b)
        ok(put_on(out) == [], "목록에서 골라 입은 가방 값도 예산에 셈")

        b, out, _ = fresh()
        ask(b, "예산은 100만원이야 재킷 찾아 입혀줘", ("재킷", "outer"))
        await settle(b)
        b.closet["bag1"] = {"name": "토트백", "brand": "브랜드", "category": "accessory", "price": "900,000원", "retailer": ""}
        b.live_ids.add("bag1")
        b.user_text = "어울리게 더해 줘"
        ok("error" in await b._wear_from_closet("bag1"), "합쳐서 넘는 옷을 알아서 더하지 않음")
        ask(b, "예산 120만원으로 올려줘 바지도 입혀줘", ("팬츠", "bottom"))
        await settle(b)
        ok(b.budget["won"] == 1_200_000 and put_on(out) == ["재킷"], "예산을 올려도 이미 입은 옷 값은 남음")
        ask(b, "더 저렴한 바지로 입혀줘", ("저렴한 팬츠", "bottom"))
        await settle(b)
        ok(put_on(out) == ["재킷", "저렴한 팬츠"], "남은 예산 안의 옷은 정상 착용")

        b, out, told = fresh()
        gate.clear()
        ask(b, "예산은 100만원이야 재킷 찾아 입혀줘", ("재킷", "outer"))
        ask(b, "바지도 찾아 입혀줘", ("팬츠", "bottom"))
        await asyncio.sleep(0.05)
        gate.set()
        await settle(b)
        ok(len(put_on(out)) == 1, f"동시에 찾아도 합계는 예산 안 {put_on(out)}")

        b, out, told = fresh()
        ask(b, "예산은 100만원이야 재킷 찾아 입혀줘", ("재킷", "outer"))
        await settle(b)
        ask(b, "재킷이랑 바지 다시 찾아 입혀줘", ("저렴한 팬츠", "bottom"), ("새 재킷", "outer"))
        await settle(b)
        ok(sorted(put_on(out)[1:]) == ["새 재킷", "저렴한 팬츠"] and "오십구만 원" in told[-1], "통째로 바꿀 때는 옛 재킷 값을 빼고 셈")
    finally:
        F.search_and_create_garment = kept


async def budget_in_session() -> None:
    """The whole outfit stays inside the budget, across searches and whatever slot a product really belongs to."""
    kept = F.search_and_create_garment
    shop = {
        "재킷": ("outer", "", "600,000원"), "팬츠": ("bottom", "", "300,000원"), "벨벳 팬츠": ("bottom", "", "450,000원"),
        "러브 링": ("accessory", "other", "500,000원"), "클래식 플랩": ("accessory", "bag", "600,000원"),
    }
    caps: list[int] = []

    def fake(query: str, category: str, *rest: Any) -> dict[str, Any]:
        caps.append(rest[2] if len(rest) > 2 else 0)
        cat, slot, price = shop[query]
        return {"name": query, "brand": "브랜드", "category": cat, "slot": slot or cat, "acc_slot": slot, "price": price, "retailer": "몰", "page": "", "image": "x", "cutout": "x"}

    F.search_and_create_garment = fake  # type: ignore[assignment]
    b = L._Bridge(type("WS", (), {"send_json": None})(), {})  # type: ignore[arg-type]
    out: list[dict[str, Any]] = []
    told: list[str] = []

    async def send(msg: dict[str, Any]) -> bool:
        out.append(msg)
        return True

    async def tell(text: str, *_: Any, **__: Any) -> None:
        told.append(text)

    b._ws_send, b._tell = send, tell  # type: ignore[method-assign,assignment]
    call = lambda i: type("Call", (), {"id": f"c{i}"})()  # noqa: E731

    async def search(i: int, text: str, items: list[tuple[str, str]], **args: Any) -> dict[str, Any]:
        b.user_text = text
        res = b._start_search(call(i), {"items": [{"query": q, "category": c} for q, c in items], **args})
        await asyncio.gather(*b.tool_tasks.values())
        await asyncio.gather(*b.replies)
        return res or {}

    def wear_all() -> None:
        b.worn = L._clean_worn([{k: v for k, v in m["garment"].items() if k not in ("image", "cutout")} for m in out if m["type"] == "import_and_wear"])

    try:
        await search(1, "예산은 100만원이야 재킷 찾아 입혀줘", [("재킷", "outer")])
        wear_all()
        await search(2, "바지도 찾아 입혀줘", [("팬츠", "bottom")])
        ok(caps == [1_000_000, 400_000], f"입고 있는 재킷 값을 뺀 만큼만 바지에 씀 {caps}")
        ok("구십만 원" in told[-1] and "백만 원" in told[-1], "합계는 앞서 고른 옷까지 포함해 말함")
        wear_all()
        await search(3, "바지를 벨벳으로 바꿔 입혀줘", [("벨벳 팬츠", "bottom")])
        ok(caps[-1] == 400_000 and not any(m["type"] == "import_and_wear" and m["garment"]["name"] == "벨벳 팬츠" for m in out), "바꿔 입어도 합계가 넘으면 보여주지 않음")
        b.worn = []
        n = len(out)
        await search(4, "예산은 100만원이야 반지랑 가방 추천해줘", [("러브 링", "accessory"), ("클래식 플랩", "accessory")])
        shown = [m["garment"]["name"] for m in out[n:] if m["type"] in ("import_and_wear", "browse_item")]
        ok(len(shown) == 1, f"부위를 잘못 짐작해도 합계 상한은 지킴 {shown}")
        await search(5, "그럼 50만원으로 줄여줘", [("팬츠", "bottom")], budget_won=500_000)
        ok(b.budget == {"won": 500_000, "each": False}, "대화 중에 예산 변경")
        b.closet["dior"] = {"name": "레이디 디올 미니 백", "brand": "Dior", "category": "accessory", "price": "7,500,000원", "retailer": ""}
        b.live_ids.add("dior")
        b.user_text = "어울리는 가방도 입혀줘"
        ok("error" in await b._wear_from_closet("dior"), "예산을 넘는 옛 상품을 알아서 입히지 않음")
        b.user_text = "아까 그 디올 백 한번 입혀줘"
        ok("result" in await b._wear_from_closet("dior"), "고객이 콕 집으면 입어볼 수 있음")
    finally:
        F.search_and_create_garment = kept


def main() -> int:
    budgets()
    over_budget_search()
    intents()
    sketches()
    api()
    asyncio.run(bridge())
    asyncio.run(budget_in_session())
    asyncio.run(budget_across_turns())
    asyncio.run(budget_steps_once())
    asyncio.run(talk_without_action())
    print("RESULT", "ALL PASS" if not bad else f"FAILED {json.dumps(bad, ensure_ascii=False)}")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
