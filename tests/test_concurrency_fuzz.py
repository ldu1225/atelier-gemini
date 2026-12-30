"""Comprehensive offline regression & randomized state-machine fuzzing for backend fixes (no network)."""

from __future__ import annotations

import asyncio
import base64
import importlib
import io
import json
import os
import random
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient
from google.genai import types
from PIL import Image

from backend import config as C
from backend import main as M
from backend.services import fashion_ai as F
from backend.services import fashion_knowledge as FK
from backend.services import live_bridge as L
from backend.services import loop_watch as LW
from backend.services import motion as MO

failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    print("  PASS" if cond else "  FAIL", msg)
    if not cond:
        failures.append(msg)


def _tiny_data_url(fmt: str = "PNG", size: tuple[int, int] = (32, 48), color: tuple[int, int, int, int] = (200, 180, 160, 255)) -> str:
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format=fmt)
    mime = "image/png" if fmt == "PNG" else "image/webp" if fmt == "WEBP" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"


class FakeWS:
    def __init__(self, on_send: Any = None) -> None:
        self.q: asyncio.Queue[str | None] = asyncio.Queue()
        self.out: list[dict[str, Any]] = []
        self.on_send = on_send
        self.dead = False

    async def accept(self) -> None:
        pass

    async def close(self, code: int = 1000) -> None:
        self.q.put_nowait(None)

    async def receive_text(self) -> str:
        item = await self.q.get()
        if item is None:
            raise WebSocketDisconnect()
        return item

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self.dead:
            raise RuntimeError("closed")
        if self.on_send:
            self.on_send(payload)
        self.out.append(payload)

    def push(self, payload: dict[str, Any]) -> None:
        self.q.put_nowait(json.dumps(payload))


class FakeSession:
    def __init__(self, script: asyncio.Queue[Any]) -> None:
        self.script = script
        self.sent: list[tuple[Any, ...]] = []

    async def receive(self):
        while True:
            msg = await self.script.get()
            if isinstance(msg, Exception):
                raise msg
            yield msg
            if msg.server_content and msg.server_content.turn_complete:
                return

    async def send_client_content(self, turns: Any, turn_complete: bool) -> None:
        self.sent.append(("text", turns.parts[0].text, turn_complete))

    async def send_tool_response(self, function_responses: Any) -> None:
        self.sent.append(("tool", function_responses))

    async def send_realtime_input(self, **kwargs: Any) -> None:
        self.sent.append(("rt", kwargs))


class FakeClient:
    def __init__(self) -> None:
        self.sessions: list[FakeSession] = []
        self.script: asyncio.Queue[Any] = asyncio.Queue()
        self.aio = self
        self.live = self

    def connect(self, model: str, config: Any):
        parent = self

        class _CM:
            async def __aenter__(self):
                sess = FakeSession(parent.script)
                parent.sessions.append(sess)
                return sess

            async def __aexit__(self, *args: Any):
                return False

        return _CM()


SC = lambda **kw: types.LiveServerMessage(server_content=types.LiveServerContent(**kw))
CALL = lambda name, args, cid="c1": types.LiveServerMessage(
    tool_call=types.LiveServerToolCall(function_calls=[types.FunctionCall(id=cid, name=name, args=args)])
)
HEARD = lambda txt: SC(input_transcription=types.Transcription(text=txt))
SAID = lambda txt: SC(output_transcription=types.Transcription(text=txt))


async def _start_bridge(client: FakeClient, hello: dict[str, Any], on_send: Any = None) -> tuple[FakeWS, asyncio.Task[None], L._Bridge]:
    L.make_gemini_live_client = lambda: client
    ws = FakeWS(on_send=on_send)
    ws.push(hello)
    task = asyncio.create_task(L.handle_live_websocket(ws))
    await asyncio.sleep(0.08)
    sid = ws.out[0]["sid"]
    bridge = L._live[sid]
    return ws, task, bridge


def test_styles_and_fashion_ai() -> None:
    print("[styles & fashion_ai]")
    check(F.STYLES_BY_SLOT is C.STYLES_BY_SLOT, "fashion_ai re-exports STYLES_BY_SLOT")
    check(F.VALID_STYLES is C.VALID_STYLES, "fashion_ai re-exports VALID_STYLES")
    check(set(C.STYLES_BY_SLOT["bag"]) == {"auto", "left_hand", "right_hand", "left_shoulder", "right_shoulder", "crossbody"}, "bag styles complete")
    for bag_name in ("벨트백", "범백", "웨이스트백", "호보백", "메신저백", "에코백", "더플백", "사첼백", "브리프케이스", "보스턴백", "leather belt bag"):
        check(F.infer_accessory_slot(bag_name) == "bag", f"slot bag: {bag_name}")
    for waist_name in ("켈리 벨트", "레더 벨트", "허리띠", "classic leather belt"):
        check(F.infer_accessory_slot(waist_name) == "waist", f"slot waist: {waist_name}")
    check("free (empty) hand" in F.MOTION_POSES["pose_back_glance"], "pose_back_glance specifies free (empty) hand")

    d_left = F._describe_layer(2, {"category": "accessory", "acc_slot": "bag", "name": "토트백", "style": "left_hand"}, False, False)
    check("anatomical LEFT hand" in d_left and "viewer's RIGHT" in d_left, "bag left_hand dual coords")
    d_right = F._describe_layer(2, {"category": "accessory", "acc_slot": "bag", "name": "토트백", "style": "right_hand"}, False, False)
    check("anatomical RIGHT hand" in d_right and "viewer's LEFT" in d_right, "bag right_hand dual coords")
    d_drape = F._describe_layer(2, {"category": "outer", "name": "코트", "style": "draped"}, True, False)
    check("drape" in d_drape.lower(), "outer draped wording")
    d_untuck = F._describe_layer(2, {"category": "top", "name": "셔츠", "style": "untucked"}, True, False)
    check("UNTUCKED" in d_untuck, "top untucked wording even without explicit bottom layer")

    orig_ask = F._ask_json
    orig_gen = F._generate_image
    orig_cut = F._cut_keyed
    try:
        img = Image.new("RGB", (64, 96), (220, 220, 220))
        prompts: list[str] = []

        def fake_ask_mismatch(contents: Any, **kw: Any):
            prompts.append(contents[1])
            return {"passed": True, "missing_items": [], "hallucinated_slots": [], "placement_issues": [], "observed_bag_style": "right_hand"}, None, "gemini-helium"

        F._ask_json = fake_ask_mismatch
        qa0 = F._verify_rendered_outfit(
            img,
            [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "left_hand"}],
            has_outer=False,
            angle="0",
            forbidden_slots=[],
        )
        check(not qa0["passed"] and qa0["observed_bag_style"] == "right_hand", "QA rejects bag hand mismatch")
        check(any("viewer's RIGHT" in x and "viewer's LEFT" in x for x in qa0["placement_issues"]), "QA mismatch includes dual coordinates")
        check("wearer's anatomical LEFT = viewer's RIGHT" in prompts[-1], "QA front legend")

        qa180 = F._verify_rendered_outfit(
            img,
            [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "right_hand"}],
            has_outer=False,
            angle="180",
            forbidden_slots=[],
        )
        check(qa180["passed"] and "wearer's anatomical LEFT = viewer's LEFT" in prompts[-1], "QA rear legend & match passes")

        # _bag_side_from_box2d deterministic geometry (zero VLM mirror inversion)
        pbox = [100, 350, 900, 650]  # pcx = 500
        left_img_bag = [450, 200, 650, 360]   # bcx = 280 < 500
        right_img_bag = [450, 640, 650, 800]  # bcx = 720 > 500
        center_bag = [450, 460, 650, 560]     # bcx = 510, |diff| = 10 < 20
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": left_img_bag, "facing": "front", "carry_type": "hand"}, "0") == "right_hand", "box2d front viewer-left -> right_hand")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "front", "carry_type": "hand"}, "0") == "left_hand", "box2d front viewer-right -> left_hand")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": left_img_bag, "facing": "back", "carry_type": "shoulder"}, "180") == "left_shoulder", "box2d rear viewer-left -> left_shoulder")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "back", "bag_carry_type": "shoulder"}, "180") == "right_shoulder", "box2d rear viewer-right -> right_shoulder")
        # Trusts angle '0'/'180' over erroneous VLM facing
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "back", "carry_type": "hand"}, "0") == "left_hand", "box2d trusts angle=0 over VLM facing=back")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "front", "carry_type": "hand"}, "180") == "right_hand", "box2d trusts angle=180 over VLM facing=front")
        # Unspecified angle consults facing
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "back", "carry_type": "hand"}, "") == "right_hand", "box2d unknown angle uses facing=back")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "side", "carry_type": "hand"}, "") == "unknown", "box2d unknown angle + facing=side -> unknown")
        # Crossbody, none, centered, side profile, malformed
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": center_bag, "carry_type": "crossbody"}, "0") == "crossbody", "box2d crossbody")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": left_img_bag, "carry_type": "none"}, "0") == "unknown", "box2d none -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": center_bag, "carry_type": "hand"}, "0") == "unknown", "box2d centered -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "carry_type": "hand"}, "90") == "unknown", "box2d side angle 90 -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "carry_type": "hand"}, "270") == "unknown", "box2d side angle 270 -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": pbox, "bag_box_2d": None, "carry_type": "hand"}, "0") == "unknown", "box2d null bag -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": [100, 650, 900, 350], "bag_box_2d": right_img_bag, "carry_type": "hand"}, "0") == "unknown", "box2d inverted -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": [True, 0, 100, 100], "bag_box_2d": right_img_bag, "carry_type": "hand"}, "0") == "unknown", "box2d bool -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": [0, 0, 1200, 100], "bag_box_2d": right_img_bag, "carry_type": "hand"}, "0") == "unknown", "box2d out of range -> unknown")
        check(F._bag_side_from_box2d({"person_box_2d": [0, 0, 10**400, 100], "bag_box_2d": right_img_bag, "carry_type": "hand"}, "0") == "unknown", "box2d huge int no OverflowError -> unknown")
        check(F._bag_side_from_box2d("not-a-dict", "0") == "unknown", "box2d malformed root -> unknown")

        # _verify_rendered_outfit overrides wrong VLM observed_bag_style with box_2d math
        F._ask_json = lambda contents, **kw: ({
            "passed": True, "missing_items": [], "hallucinated_slots": [], "placement_issues": [],
            "person_box_2d": pbox, "bag_box_2d": left_img_bag, "bag_carry_type": "hand",
            "observed_bag_style": "left_hand",  # VLM mentally flipped!
        }, None, "gemini-helium")
        qa_override = F._verify_rendered_outfit(
            img, [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "left_hand"}],
            has_outer=False, angle="0", forbidden_slots=[],
        )
        check(not qa_override["passed"] and qa_override["observed_bag_style"] == "right_hand", f"QA box2d overrides wrong VLM text: {qa_override}")

        # detect_bag_side
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        raw_jpg = buf.getvalue()
        F._ask_json = lambda contents, **kw: ({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "front", "carry_type": "shoulder"}, None, "gemini-helium")
        check(F.detect_bag_side(raw_jpg, "0") == "left_shoulder", "detect_bag_side front box2d -> left_shoulder")
        F._ask_json = lambda contents, **kw: ({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "back", "carry_type": "shoulder"}, None, "gemini-helium")
        check(F.detect_bag_side(raw_jpg, "180") == "right_shoulder", "detect_bag_side rear box2d -> right_shoulder")
        F._ask_json = lambda contents, **kw: ({"person_box_2d": pbox, "bag_box_2d": right_img_bag, "facing": "side", "carry_type": "hand", "bag_side": "right_hand"}, None, "gemini-helium")
        check(F.detect_bag_side(raw_jpg, "90") == "right_hand", "detect_bag_side side profile falls back to text")
        F._ask_json = lambda contents, **kw: ({"bag_side": "nonsense", "carry_type": "none"}, None, "gemini-helium")
        check(F.detect_bag_side(raw_jpg, "0") == "unknown", "detect_bag_side normalizes unknown")

        # try_on: on_candidate NOT called before QA passes, called only after QA pass; qa_error penalty +20; is_current stops retries
        events: list[str] = []
        attempt_no = [0]

        def fake_gen(contents: Any, aspect: str, fast: bool = False, hi_res: bool = False):
            attempt_no[0] += 1
            events.append(f"gen:{attempt_no[0]}")
            return Image.new("RGB", (64, 96), (0, 177, 64))

        def fake_cut(im: Image.Image, key_name: str):
            return Image.new("RGBA", (64, 96), (120, 120, 120, 255)), [0.2, 0.1, 0.8, 0.9]

        def fake_ask_tryon(contents: Any, **kw: Any):
            events.append(f"qa:{attempt_no[0]}")
            if attempt_no[0] == 1:
                raise RuntimeError("qa boom")
            if attempt_no[0] == 2:
                return {"passed": False, "missing_items": ["토트백"], "hallucinated_slots": [], "placement_issues": [], "observed_bag_style": "unknown"}, None, "gemini-helium"
            return {"passed": True, "missing_items": [], "hallucinated_slots": [], "placement_issues": [], "observed_bag_style": "left_hand"}, None, "gemini-helium"

        F._generate_image = fake_gen
        F._cut_keyed = fake_cut
        F._ask_json = fake_ask_tryon
        res = F.try_on(
            raw_jpg,
            [{"raw": raw_jpg, "category": "accessory", "slot": "bag", "name": "토트백", "style": "left_hand"}],
            on_candidate=lambda u, b: events.append(f"cand:{attempt_no[0]}"),
        )
        check(res["verified"] and res["bag_side"] == "left_hand" and res["resolved_styles"] == {"bag": "left_hand"}, "try_on returns bag_side & resolved_styles")
        check(events == ["gen:1", "qa:1", "gen:2", "qa:2", "gen:3", "qa:3", "cand:3"], f"on_candidate called only after QA pass: {events}")

        # qa_error must lose to a real missing-1 candidate (score 20+ vs 3)
        attempt_no[0] = 0
        def fake_ask_err_vs_miss(contents: Any, **kw: Any):
            if attempt_no[0] == 1:
                raise RuntimeError("boom")
            return {"passed": False, "missing_items": ["토트백"], "hallucinated_slots": [], "placement_issues": [], "observed_bag_style": "unknown"}, None, "gemini-helium"

        F._ask_json = fake_ask_err_vs_miss
        cands: list[str] = []
        res_fail = F.try_on(
            raw_jpg,
            [{"raw": raw_jpg, "category": "accessory", "slot": "bag", "name": "토트백", "style": "left_hand"}],
            on_candidate=lambda u, b: cands.append(u),
        )
        check(not res_fail["verified"] and not cands and res_fail["missing_items"] == ["토트백"], f"qa_error loses to real candidate: {res_fail}")

        # is_current=False stops before attempt 2
        attempt_no[0] = 0
        F.try_on(
            raw_jpg,
            [{"raw": raw_jpg, "category": "accessory", "slot": "bag", "name": "토트백", "style": "auto"}],
            is_current=lambda: attempt_no[0] < 1,
        )
        check(attempt_no[0] == 1, f"is_current stops retry before attempt 2: {attempt_no[0]}")
    finally:
        F._ask_json = orig_ask
        F._generate_image = orig_gen
        F._cut_keyed = orig_cut


def test_motion_and_main_api() -> None:
    print("[motion & main API]")
    raw_cut = base64.b64decode(_tiny_data_url("PNG").split(",", 1)[1])
    cut_url = _tiny_data_url("PNG")

    # _clip_key backwards compatibility with legacy m2 key
    legacy = MO.digest("clip", MO.MOTION_RESOLUTION, "turn", raw_cut)
    check(M._clip_key("turn", raw_cut) == legacy, "_clip_key empty preserves legacy m2 key")
    check(M._clip_key("turn", raw_cut, "auto") == legacy, "_clip_key auto preserves legacy m2 key")
    check(M._clip_key("turn", raw_cut, "unknown") == legacy, "_clip_key unknown preserves legacy m2 key")
    check(M._clip_key("turn", raw_cut, "left_hand") != legacy, "_clip_key concrete bag_side differs")
    check(M._clip_key("turn", raw_cut, "left_hand") != M._clip_key("turn", raw_cut, "right_hand"), "_clip_key distinguishes left/right")

    # _LOCK and all 5 _PROMPTS mention keeping bag on same anatomical hand/shoulder
    check("EXACT SAME anatomical" in MO._LOCK and "FREE" in MO._LOCK, "_LOCK enforces anatomical bag & free hand")
    for k in MO.KINDS:
        check("anatomical" in MO._PROMPTS[k] and "frame #0" in MO._PROMPTS[k], f"_PROMPTS[{k}] enforces anatomical lock")

    # make_clip: _check_turn 3-tuple, bag_consistent=False -> ok=False, rear verify picks middle B frame, idle 0 RPC when no bag
    orig_gen = MO._generate
    orig_fin = MO._finish
    orig_cache = MO.cache
    orig_make = MO.make_clip
    orig_tryon = F.try_on
    orig_detect = F.detect_bag_side
    orig_pool_submit = M._film_pool.submit
    try:
        rgba = Image.new("RGBA", (64, 96), (180, 120, 100, 255))
        frames = [Image.new("RGB", (64, 96), (i * 10, i * 10, i * 10)) for i in range(10)]
        MO._generate = lambda frame, kind, key_name, bag_side="": b"fake-mp4"
        MO._finish = lambda raw, kind, fps=4: (b"enc-mp4", frames)
        verified_colors: list[tuple[int, int, int]] = []

        facing = ["F", "FL", "L", "BL", "B", "B", "B", "BR", "R", "FR"]  # B indices: 4, 5, 6 -> middle = 5
        clip_ok = MO.make_clip(
            rgba, [0.1, 0.1, 0.9, 0.9], "turn", False,
            ask=lambda *a, **kw: ({"facing": facing, "bag_img_side": ["R", "R", "N", "C", "L", "L", "L", "C", "N", "R"]}, None, "gemini-helium"),
            verify=lambda im, ang: (verified_colors.append(im.getpixel((0, 0))), True)[1],
            has_bag=True,
            bag_side="left_hand",
        )
        check(clip_ok["meta"]["ok"] and verified_colors == [(50, 50, 50)], f"rear verify uses middle B frame: {verified_colors}")

        clip_bad_bag = MO.make_clip(
            rgba, [0.1, 0.1, 0.9, 0.9], "turn", False,
            ask=lambda *a, **kw: ({"facing": facing, "bag_img_side": ["L", "L", "N", "C", "R", "R", "R", "C", "N", "L"]}, None, "gemini-helium"),
            has_bag=True,
            bag_side="left_hand",
        )
        check(clip_bad_bag["meta"]["ok"] is False, "turn flipped bag_img_side -> ok=False")
        # Length mismatch skips shifted pairing (still rejects if duplicate "2" appears)
        clip_short_sides = MO.make_clip(
            rgba, [0.1, 0.1, 0.9, 0.9], "turn", False,
            ask=lambda *a, **kw: ({"facing": facing, "bag_img_side": ["L", "L", "L"]}, None, "gemini-helium"),
            has_bag=True,
            bag_side="left_hand",
        )
        check(clip_short_sides["meta"]["ok"] is True, "turn bag_img_side length mismatch skips shifted pairing")
        clip_short_dup = MO.make_clip(
            rgba, [0.1, 0.1, 0.9, 0.9], "turn", False,
            ask=lambda *a, **kw: ({"facing": facing, "bag_img_side": ["R", "2"]}, None, "gemini-helium"),
            has_bag=True,
            bag_side="left_hand",
        )
        check(clip_short_dup["meta"]["ok"] is False, "turn bag_img_side length mismatch still rejects duplicate 2")

        ask_calls = [0]
        def counting_ask(*a: Any, **kw: Any):
            ask_calls[0] += 1
            return {"frames": [{"bag_img_side": "R", "facing": "F"}, {"bag_img_side": "L", "facing": "F"}]}, None, "gemini-helium"

        MO.make_clip(rgba, [0.1, 0.1, 0.9, 0.9], "idle", False, ask=counting_ask, has_bag=False, bag_side="")
        MO.make_clip(rgba, [0.1, 0.1, 0.9, 0.9], "idle", False, ask=counting_ask, has_bag=True, bag_side="crossbody")
        check(ask_calls[0] == 0, f"idle without bag or crossbody does 0 RPC: {ask_calls[0]}")
        clip_idle_ref_bad = MO.make_clip(rgba, [0.1, 0.1, 0.9, 0.9], "idle", False, ask=counting_ask, has_bag=True, bag_side="")
        check(ask_calls[0] == 1 and clip_idle_ref_bad["meta"]["ok"] is False, f"idle with has_bag & empty bag_side checks vs ref_frame: calls={ask_calls[0]}")
        clip_idle_bad = MO.make_clip(rgba, [0.1, 0.1, 0.9, 0.9], "idle", False, ask=counting_ask, has_bag=True, bag_side="left_hand")
        check(ask_calls[0] == 2 and clip_idle_bad["meta"]["ok"] is False, "idle with concrete bag_side checks consistency")

        # Per-key serialized GCS upload with monotonic sequence
        with tempfile.TemporaryDirectory() as td:
            rc = MO.ResultCache(Path(td))
            order: list[str] = []
            gate = threading.Event()
            started = threading.Event()

            class FakeGcs:
                def put(self, name: str, data: bytes, content_type: str = "") -> bool:
                    tag = f"{name}:{data.decode()}"
                    order.append(tag)
                    if data == b"v1" and name.endswith(".bin"):
                        started.set()
                        gate.wait(2.0)
                    return True

            rc._gcs = FakeGcs()  # type: ignore[assignment]
            rc._upload_pool = ThreadPoolExecutor(4)
            rc.put("k1", b"v1", {"v": 1}, public=True)
            started.wait(1.0)
            rc.put("k1", b"v2", {"v": 2}, public=True)
            rc.put("k1", b"v3", {"v": 3}, public=True)
            gate.set()
            rc._upload_pool.shutdown(wait=True)
            # v1.bin may have started first, v1.json MUST NOT overwrite, v2 skipped, v3.bin then v3.json written
            check(order[-2:] == ["k1.bin:v3", 'k1.json:{"v": 3}'], f"GCS monotonic upload final state: {order}")
            check(all(not x.startswith("k1.bin:v2") and not x.startswith("k1.json:{\"v\": 1") for x in order), f"GCS skipped stale seqs: {order}")

            # FastAPI integration with isolated ResultCache
            MO.cache = MO.ResultCache(Path(td) / "api")
            client = TestClient(M.app)
            M._hits.clear()

            # Health features
            h = client.get("/api/health").json()
            check(h["features"].get("adjust_wearing") is True and h["features"].get("fit_correlation") is True, "/api/health features")

            # Invalid style -> 400
            bad_req = {
                "person": cut_url,
                "layers": [{"category": "outer", "image": cut_url, "name": "코트", "style": "left_hand"}],
            }
            check(client.post("/api/tryon", json=bad_req).status_code == 400, "tryon rejects outer+left_hand with 400")
            bad_shoe = {
                "person": cut_url,
                "layers": [{"category": "shoes", "image": cut_url, "name": "구두", "style": "open"}],
            }
            check(client.post("/api/tryon", json=bad_shoe).status_code == 400, "tryon rejects shoes+open with 400")
            bad_belt = {
                "person": cut_url,
                "layers": [{"category": "accessory", "image": cut_url, "name": "켈리 벨트", "style": "left_hand"}],
            }
            check(client.post("/api/tryon", json=bad_belt).status_code == 400, "tryon rejects 켈리 벨트 (waist)+left_hand with 400")

            # film_early skipped on verified=False, executed on verified=True, and empty visit does not call visits.note
            submitted: list[Any] = []
            M._film_pool.submit = lambda fn, *a, **kw: submitted.append((fn, a, kw))  # type: ignore[assignment]
            note_calls: list[tuple[str, int]] = []
            orig_note = MO.visits.note
            MO.visits.note = lambda v, t: (note_calls.append((v, t)), orig_note(v, t))[1]  # type: ignore[assignment]
            try:
                F.try_on = lambda *a, **kw: {
                    "photo": cut_url, "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9],
                    "render_s": 1.0, "size": [64, 96], "verified": False,
                    "missing_items": ["코트"], "hallucinated_items": [], "bag_side": "", "resolved_styles": {}, "attempts": 3,
                }
                r_unv = client.post("/api/tryon", json={"person": cut_url, "layers": [{"category": "outer", "image": cut_url, "name": "코트", "style": "open"}], "film": True, "visit": "   ", "turn": 1})
                check(r_unv.status_code == 200 and not submitted and not note_calls, f"failed QA skips film_early & blank visit skips note: sub={len(submitted)} notes={note_calls}")

                F.try_on = lambda *a, **kw: {
                    "photo": cut_url, "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9],
                    "render_s": 1.0, "size": [64, 96], "verified": True,
                    "missing_items": [], "hallucinated_items": [], "bag_side": "right_hand", "resolved_styles": {"bag": "right_hand"}, "attempts": 2,
                }
                r_ok = client.post("/api/tryon", json={"person": cut_url, "layers": [{"category": "accessory", "image": cut_url, "name": "벨트백", "style": "right_hand"}], "film": True, "visit": "v1", "turn": 2})
                check(r_ok.status_code == 200 and len(submitted) == 2 and note_calls == [("v1", 2)], f"verified tryon submits film_early & notes visit: sub={len(submitted)} notes={note_calls}")
                # Supersede visit before queued task runs -> _film must NOT execute
                MO.visits.note("v1", 3)
                film_ran = [0]
                MO.make_clip = lambda *a, **kw: (film_ran.__setitem__(0, film_ran[0] + 1), {"video": b"x", "meta": {"ok": True, "dressed": True}})[1]
                for fn, a, kw in submitted:
                    fn(*a, **kw)
                check(film_ran[0] == 0, "stale film_early skipped after visits.note advanced")
            finally:
                MO.visits.note = orig_note  # type: ignore[assignment]

            # POST /api/detect-bag-side
            F.detect_bag_side = lambda raw, angle="0": f"right_hand" if angle == "0" else "left_hand"
            rd = client.post("/api/detect-bag-side", json={"photo": cut_url, "angle": "0"})
            check(rd.status_code == 200 and rd.json() == {"bag_side": "right_hand"}, "POST /api/detect-bag-side")

            # Motion: ok=False never cached, retries turn once, returns HTTP 204 + headers
            calls = [0]
            def bad_clip(*a: Any, **kw: Any):
                calls[0] += 1
                return {"video": b"broken", "meta": {"kind": "turn", "ok": False, "dressed": True, "path": []}}

            MO.make_clip = bad_clip
            mkey = M._clip_key("turn", raw_cut, "")
            # Seed legacy poisoned cache entry
            MO.cache.put(mkey, b"poison", {"kind": "turn", "ok": False, "dressed": True}, public=True)
            rm_cached = client.post("/api/motion", json={"kind": "turn", "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9], "cached_only": True})
            check(rm_cached.status_code == 204, "cached_only ignores poisoned ok=False entry")

            # Clear poisoned cache and test fresh bad generation -> retried once (2 calls), never cached, HTTP 204
            MO.cache = MO.ResultCache(Path(td) / "api2")
            rm = client.post("/api/motion", json={"kind": "turn", "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9]})
            check(
                rm.status_code == 204
                and rm.headers.get("x-motion-status") == "rejected"
                and rm.headers.get("cache-control") == "no-store"
                and "x-motion" in rm.headers
                and calls[0] == 2
                and MO.cache.get(mkey) is None,
                f"rejected turn retried once, HTTP 204, never cached: status={rm.status_code} calls={calls[0]} hdrs={dict(rm.headers)}",
            )

            # once(key) dedup across again=False and again=True
            dedup_calls = [0]
            def slow_good(*a: Any, **kw: Any):
                dedup_calls[0] += 1
                time.sleep(0.15)
                return {"video": b"good", "meta": {"kind": "idle", "ok": True, "dressed": True, "path": []}}

            MO.make_clip = slow_good
            outs: list[Any] = []
            ts = [
                threading.Thread(target=lambda ag=ag: outs.append(M._film("idle", raw_cut, [0.1, 0.1, 0.9, 0.9], True, [], False, lambda: False, again=ag)))
                for ag in (False, True, False, True)
            ]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            check(dedup_calls[0] == 1 and len(outs) == 4, f"once(key) deduplicates again=False/True: calls={dedup_calls[0]}")

            # bag idle retries once when ok=False then succeeds and caches
            bag_calls = [0]
            def flip_then_ok(*a: Any, **kw: Any):
                bag_calls[0] += 1
                return {"video": b"ok", "meta": {"kind": "idle", "ok": bag_calls[0] >= 2, "dressed": True, "path": []}}

            MO.make_clip = flip_then_ok
            rb = client.post("/api/motion", json={
                "kind": "idle", "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9],
                "bag_side": "left_hand",
                "required_items": [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "left_hand"}],
            })
            check(rb.status_code == 200 and bag_calls[0] == 2, f"bag idle retried once and succeeded: status={rb.status_code} calls={bag_calls[0]}")

            # bag idle with empty bag_side (legacy preset) also retries once inside _film
            bag_auto_calls = [0]
            def flip_auto(*a: Any, **kw: Any):
                bag_auto_calls[0] += 1
                return {"video": b"ok", "meta": {"kind": "walk", "ok": bag_auto_calls[0] >= 2, "dressed": True, "path": []}}

            MO.make_clip = flip_auto
            rb_auto = client.post("/api/motion", json={
                "kind": "walk", "cutout": cut_url, "box": [0.1, 0.1, 0.9, 0.9],
                "bag_side": "",
                "required_items": [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "auto"}],
            })
            check(rb_auto.status_code == 200 and bag_auto_calls[0] == 2, f"has_bag walk with empty bag_side retried once: status={rb_auto.status_code} calls={bag_auto_calls[0]}")

            # _film rear QA includes bag with concrete style in major_slots
            orig_ver = F._verify_rendered_outfit
            seen_check: list[Any] = []
            try:
                F._verify_rendered_outfit = lambda frame, chk, ho, angle="0", forbidden_slots=None: (
                    seen_check.append((angle, chk)),
                    {"passed": True, "missing_items": [], "hallucinated_items": [], "hallucinated_outer": False, "placement_issues": [], "observed_bag_style": "left_hand", "qa_error": False},
                )[1]
                def call_verify(rgba, box, kind, cut_off, ask, verify=None, has_bag=False, bag_side=""):
                    assert has_bag and bag_side == "left_hand"
                    ok_v = verify(Image.new("RGB", (16, 16)), "180") if verify else True
                    return {"video": b"ok", "meta": {"kind": kind, "ok": True, "dressed": ok_v, "path": [[0, 0], [1, 180], [2, 360]]}}
                MO.make_clip = call_verify
                M._film(
                    "turn", raw_cut, [0.1, 0.1, 0.9, 0.9], True,
                    [{"name": "토트백", "category": "accessory", "slot": "bag", "style": "auto"}],
                    has_outer=False, public=lambda: False, bag_side="left_hand",
                )
                check(
                    len(seen_check) == 1 and seen_check[0][0] == "180" and seen_check[0][1][0]["slot"] == "bag" and seen_check[0][1][0]["style"] == "left_hand",
                    f"_film rear QA checks bag with resolved style: {seen_check}",
                )
            finally:
                F._verify_rendered_outfit = orig_ver
    finally:
        MO._generate = orig_gen
        MO._finish = orig_fin
        MO.cache = orig_cache
        MO.make_clip = orig_make
        F.try_on = orig_tryon
        F.detect_bag_side = orig_detect
        M._film_pool.submit = orig_pool_submit  # type: ignore[assignment]


async def test_live_bridge_scenarios() -> None:
    print("[live_bridge scenarios]")
    orig_search = F.search_and_create_garment
    orig_fk = FK.search
    orig_client_fn = L.make_gemini_live_client
    try:
        # Intent guards
        check(not L.wants_take_off("셔츠 밖으로 빼 줘"), "shirt untuck != take_off")
        check(not L.wants_take_off("셔츠 빼 입어 줘"), "shirt untuck2 != take_off")
        check(L.wants_take_off("선글라스 좀 빼 줘"), "sunglasses remove == take_off")
        check(not L.wants_try_on("코트 어깨에 걸쳐 줘"), "coat drape != try_on")
        check(not L.wants_try_on("셔츠 넣어 입어 봐"), "shirt tuck != try_on")
        check(not L.wants_try_on("가방 반대 손으로 걸쳐 줘"), "bag opposite != try_on")

        # Opposite resolution helper
        check(L.resolve_opposite_style("bag", "right_hand", "opposite") == "left_hand", "bag right_hand -> left_hand")
        check(L.resolve_opposite_style("bag", "left_shoulder", "opposite") == "right_shoulder", "bag left_shoulder -> right_shoulder")
        check(L.resolve_opposite_style("bag", "crossbody", "opposite") == "right_hand", "bag crossbody -> right_hand")
        check(L.resolve_opposite_style("bag", "right_shoulder", "opposite_hand") == "left_hand", "bag right_shoulder opposite_hand -> left_hand")
        check(L.resolve_opposite_style("bag", "crossbody", "opposite_shoulder") == "right_shoulder", "bag crossbody opposite_shoulder -> right_shoulder")
        check(L.resolve_opposite_style("bag", "unknown", "opposite_hand") == "", "bag unknown stays relative")
        check(L.resolve_opposite_style("outer", "open", "opposite") == "closed", "outer open -> closed")
        check(L.resolve_opposite_style("outer", "draped", "opposite") == "open", "outer draped -> open")
        check(L.resolve_opposite_style("top", "tucked", "opposite") == "untucked", "top tucked -> untucked")

        bag = {"id": "b1", "slot": "bag", "name": "토트백", "category": "accessory", "style": "right_hand"}
        scarf = {"id": "s1", "slot": "neckwear", "name": "목도리", "category": "accessory", "style": "auto"}
        coat = {"id": "c1", "slot": "outer", "name": "코트", "category": "outer", "style": "open"}
        shirt = {"id": "t1", "slot": "top", "name": "셔츠", "category": "top", "style": "tucked"}
        hello = {
            "type": "hello",
            "ctx_seq": 10,
            "bag_side": "right_hand",
            "current_angle": "180",
            "closet": [
                {"id": "c1", "name": "코트", "category": "outer"},
                {"id": "t1", "name": "셔츠", "category": "top"},
            ],
            "worn": [bag, scarf, coat, shirt],
        }
        client = FakeClient()
        seen_pending_on_send: dict[str, bool] = {}

        def spy_send(payload: dict[str, Any]) -> None:
            fid = payload.get("fit_id")
            if fid:
                br = next(iter(L._live.values()), None)
                seen_pending_on_send[payload["type"] + ":" + fid] = bool(br and fid in br.pending_fits)

        ws, task, b = await _start_bridge(client, hello, on_send=spy_send)
        say = client.sessions[-1].sent

        # 1. adjust_wearing + concurrent scarf removal + tool_tasks active + pending_ctx flush before _tell
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "bag", "style": "opposite_hand"}, "a1"))
        await asyncio.sleep(0.08)
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)
        adj = [m for m in ws.out if m["type"] == "adjust_wearing"][-1]
        check(adj["style"] == "left_hand" and adj["garment_id"] == "b1" and adj["fit_id"].startswith("fit-"), f"opposite resolved to left_hand: {adj}")
        check(seen_pending_on_send.get("adjust_wearing:" + adj["fit_id"]) is True, "PendingFit registered BEFORE _ws_send")

        # Out-of-order ctx_seq ignored
        ws.push({"type": "context", "ctx_seq": 9, "worn": []})
        await asyncio.sleep(0.04)
        check(len(b.worn) == 4 and b.last_ctx_seq == 10, "ctx_seq < last_ctx_seq ignored")

        # Concurrent scarf removal while adjust_wearing in flight + active tool_task
        dummy_task = asyncio.create_task(asyncio.sleep(10))
        b.tool_tasks["bg"] = dummy_task
        ws.push({"type": "context", "ctx_seq": 11, "worn": [bag, coat, shirt], "bag_side": "right_hand"})
        await asyncio.sleep(0.05)
        pf = b.pending_fits[adj["fit_id"]]
        check("목도리" in pf.concurrent_removed and not pf.cancelled, f"scarf recorded in concurrent_removed: {pf}")
        n_before = len(say)
        ws.push({"type": "fitted", "ok": True, "fit_id": adj["fit_id"], "status": "applied", "applied_style": "left_hand", "slot": "bag", "bag_side": "left_hand", "worn_ids": ["b1", "c1", "t1"]})
        await asyncio.sleep(0.1)
        sent_after = [s for s in say[n_before:] if s[0] == "text"]
        check(any("[상태 동기화:" in s[1] and not s[2] for s in sent_after), f"_tell flushes pending_ctx even with tool_tasks: {sent_after}")
        check(any("[피팅 완료]" in s[1] and "왼손" in s[1] and "목도리" in s[1] and s[2] for s in sent_after), f"_on_fitted mentions left_hand & scarf: {sent_after}")
        dummy_task.cancel()
        b.tool_tasks.clear()
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)

        # Duplicate fitted ignored
        n_dup = len(say)
        ws.push({"type": "fitted", "ok": True, "fit_id": adj["fit_id"], "status": "applied", "applied_style": "left_hand", "slot": "bag"})
        await asyncio.sleep(0.06)
        check(len(say) == n_dup, "duplicate fit_id ignored")

        # Stale/unknown fit_id ignored
        ws.push({"type": "fitted", "ok": True, "fit_id": "fit-doesnotexist", "status": "applied"})
        await asyncio.sleep(0.06)
        check(len(say) == n_dup, "unknown fit_id ignored")

        # 2. adjust_wearing + concurrent bag removal (target cancelled) -> stale applied MUST NOT claim success
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "bag", "style": "right_hand"}, "a2"))
        await asyncio.sleep(0.08)
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)
        adj2 = [m for m in ws.out if m["type"] == "adjust_wearing"][-1]
        ws.push({"type": "context", "ctx_seq": 12, "worn": [coat, shirt]})
        await asyncio.sleep(0.05)
        check(b.pending_fits[adj2["fit_id"]].cancelled is True, "removing bag marks target fit cancelled")
        n_rm = len(say)
        ws.push({"type": "fitted", "ok": True, "fit_id": adj2["fit_id"], "status": "applied", "applied_style": "right_hand", "slot": "bag"})
        await asyncio.sleep(0.1)
        rm_txt = [s[1] for s in say[n_rm:] if s[0] == "text" and s[2]]
        check(rm_txt and "직접 뺐습니다" in rm_txt[-1] and "변경은 하지 않았습니다" in rm_txt[-1] and "피팅 완료" not in rm_txt[-1] and "변경 완료" not in rm_txt[-1], f"cancelled bag fit never claims success: {rm_txt}")
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)

        # 3. adjust_wearing when bag not worn -> returns error, no WS event
        cnt_adj = sum(1 for m in ws.out if m["type"] == "adjust_wearing")
        n_nb = len(say)
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "bag", "style": "left_hand"}, "a3"))
        await asyncio.sleep(0.08)
        check(sum(1 for m in ws.out if m["type"] == "adjust_wearing") == cnt_adj and any(s[0] == "tool" and "error" in str(s[1]) for s in say[n_nb:]), "adjust_wearing rejects unworn bag")
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)

        # Non-bag adjust_wearing (outer -> draped, top -> untucked) + unknown bag opposite passed through
        bag_auto = {"id": "b1", "slot": "bag", "name": "토트백", "category": "accessory", "style": "auto"}
        ws.push({"type": "context", "ctx_seq": 13, "worn": [bag_auto, coat, shirt], "bag_side": ""})
        await asyncio.sleep(0.05)
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "bag", "style": "opposite_hand"}, "a4"))
        await asyncio.sleep(0.08)
        adj4 = [m for m in ws.out if m["type"] == "adjust_wearing"][-1]
        check(adj4["style"] == "opposite_hand", f"unknown bag side keeps relative opposite_hand: {adj4}")
        b.pending_fits.clear()
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "outer", "style": "draped"}, "a5"))
        client.script.put_nowait(CALL("adjust_wearing", {"slot": "top", "style": "untucked"}, "a6"))
        await asyncio.sleep(0.08)
        recent_adj = [m for m in ws.out if m["type"] == "adjust_wearing"][-2:]
        check([(m["slot"], m["style"]) for m in recent_adj] == [("outer", "draped"), ("top", "untucked")], f"non-bag adjust_wearing: {recent_adj}")
        # cancelled status stays silent
        b.pending_fits.clear()
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)
        for st, expect_substr in (
            ("unchanged", "이미"),
            ("not_worn", "착용하고 있지 않아"),
            ("error", "바꾸지 못했습니다"),
            ("removed_by_user", "직접 뺐습니다"),
            ("cancelled", ""),
        ):
            fid = b._start_fitting("adjust_wearing", "b1", "bag", "left_hand")
            n0 = len(say)
            await b._on_fitted({"fit_id": fid, "ok": st == "unchanged", "status": st, "slot": "bag", "applied_style": "left_hand", "detail": "fail"})
            spoke = [s[1] for s in say[n0:] if s[0] == "text" and s[2]]
            if expect_substr:
                check(len(spoke) == 1 and expect_substr in spoke[0], f"status={st} prompt ok: {spoke}")
                client.script.put_nowait(SC(turn_complete=True))
                await asyncio.sleep(0.03)
            else:
                check(len(spoke) == 0, f"status=cancelled stays silent: {spoke}")

        # 4. _on_fitted is non-blocking in _browser_loop
        gate = threading.Event()
        FK.search = lambda *a, **kw: (gate.wait(2.0), [])[1]
        fid_nb = b._start_fitting("try_on", "c1", "outer")
        ws.push({"type": "fitted", "fit_id": fid_nb, "ok": True, "status": "applied"})
        ws.push({"type": "context", "ctx_seq": 14, "worn": [bag_auto, coat, shirt], "current_angle": "90"})
        await asyncio.sleep(0.08)
        check(b.last_ctx_seq == 14 and b.current_angle == "90", "_browser_loop not blocked by slow _on_fitted")
        gate.set()
        await asyncio.sleep(0.12)
        FK.search = orig_fk
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.05)

        # 5. _adjust_wearing_if_model_forgot on "반대 손으로 조금 옮겨 줘."
        ws.push({"type": "context", "ctx_seq": 15, "worn": [bag, coat, shirt], "bag_side": "right_hand"})
        await asyncio.sleep(0.04)
        cnt_before = sum(1 for m in ws.out if m["type"] == "adjust_wearing")
        for m in (HEARD("반대 손으로 조금 옮겨 줘."), SAID("오른손에 들린 가방을 반대쪽으로 자연스럽게 옮겨 드릴게요."), SC(turn_complete=True)):
            client.script.put_nowait(m)
        await asyncio.sleep(0.1)
        adjs = [m for m in ws.out if m["type"] == "adjust_wearing"]
        check(len(adjs) == cnt_before + 1 and adjs[-1]["slot"] == "bag" and adjs[-1]["style"] == "left_hand", f"_adjust_wearing_if_model_forgot rescued bag move: {adjs[-1:]}")
        b.pending_fits.clear()

        # 6. _correct_unsupported_promise (1-shot, 0 searches!)
        searched = [0]
        F.search_and_create_garment = lambda *a, **kw: (searched.__setitem__(0, searched[0] + 1), {})[1]
        n_up = len(say)
        for m in (HEARD("코트 주머니에 손 넣어 줘."), SAID("네, 주머니에 손 넣어 드릴게요."), SC(turn_complete=True)):
            client.script.put_nowait(m)
        await asyncio.sleep(0.12)
        corr = [s[1] for s in say[n_up:] if s[0] == "text" and "[시스템 정정]" in s[1]]
        check(len(corr) == 1 and searched[0] == 0, f"_correct_unsupported_promise fires once with 0 search: corr={len(corr)} searched={searched[0]}")
        # Subsequent turn_complete without new user message must NOT re-trigger
        client.script.put_nowait(SAID("죄송하지만 넣어 드릴게요는 지원하지 않아요."))
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.1)
        corr2 = [s[1] for s in say[n_up:] if s[0] == "text" and "[시스템 정정]" in s[1]]
        check(len(corr2) == 1 and searched[0] == 0, "_correct_unsupported_promise is strictly 1-shot")

        # 7. _listen raises RMS threshold while playing audio
        b.noise = 100.0
        b.loud = 0
        b.voice_at = -99.0
        b.unanswered = False
        b.play_until = time.monotonic() + 5.0
        pcm_echo = (np.ones(1280, dtype=np.int16) * 500).tobytes()
        b._listen(pcm_echo)
        b._listen(pcm_echo)
        check(b.unanswered is False, "_listen ignores 500 RMS echo during playback")
        b.play_until = 0.0
        b._listen(pcm_echo)
        b._listen(pcm_echo)
        check(b.unanswered is True, "_listen detects 500 RMS speech when not playing")
        b.voice_at = -99.0
        b.unanswered = False

        # 8. sc.interrupted clears self.last_said
        client.script.put_nowait(HEARD("안녕"))
        client.script.put_nowait(SAID("이전 잔여 문장"))
        client.script.put_nowait(SC(interrupted=True))
        await asyncio.sleep(0.06)
        check(b.last_said == "", f"sc.interrupted clears last_said: {b.last_said!r}")

        # 9. rotate_avatar sets self.acted = True (prevents bogus browse rescue)
        client.script.put_nowait(HEARD("코트 뒷모습 보여줘"))
        client.script.put_nowait(CALL("rotate_avatar", {"angle": "180"}, "r1"))
        await asyncio.sleep(0.06)
        client.script.put_nowait(SAID("뒷모습 보여드릴게요."))
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.08)
        check(searched[0] == 0 and b.current_angle == "180", "rotate_avatar sets self.acted & updates current_angle")

        # 10. native take_off does NOT register PendingFit; rescued take_off DOES; import_and_wear shares batch fit_id
        b.pending_fits.clear()
        client.script.put_nowait(CALL("take_off", {"slots": ["bag"]}, "to1"))
        await asyncio.sleep(0.06)
        to_native = [m for m in ws.out if m["type"] == "take_off"][-1]
        check(to_native.get("fit_id") == "" and not b.pending_fits, f"native take_off has no PendingFit: {to_native}")
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.04)

        garments = [
            {"name": "모자A", "brand": "B", "category": "accessory", "price": "1원", "retailer": "r", "slot": "headwear", "image": "", "cutout": ""},
            {"name": "신발A", "brand": "B", "category": "shoes", "price": "1원", "retailer": "r", "slot": "shoes", "image": "", "cutout": ""},
        ]
        F.search_and_create_garment = lambda q, cat, *a: garments[0] if "모자" in q else garments[1]
        client.script.put_nowait(CALL("search_and_try_on", {"items": [{"query": "모자", "category": "accessory"}, {"query": "신발", "category": "shoes"}]}, "s_batch"))
        await asyncio.sleep(0.2)
        iw = [m for m in ws.out if m["type"] == "import_and_wear"][-2:]
        check(len(iw) == 2 and iw[0]["fit_id"] == iw[1]["fit_id"] and iw[0]["fit_id"].startswith("fit-"), f"batch import_and_wear shares fit_id: {[m.get('fit_id') for m in iw]}")
        check(seen_pending_on_send.get("import_and_wear:" + iw[0]["fit_id"]) is True, "import_and_wear PendingFit registered BEFORE _ws_send")
        b.pending_fits.clear()
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.04)

        # 11. reattach absorbs hello BEFORE backlog replay
        # Also verify _tell serialization via asyncio.Lock
        b.busy_since = None
        b.voice_at = -99.0
        b.unanswered = False
        n_ser = len(say)
        t_a = asyncio.create_task(b._tell("[진행 상황] A"))
        t_b = asyncio.create_task(b._tell("[진행 상황] B"))
        await asyncio.sleep(0.08)
        sp_mid = [s[1] for s in say[n_ser:] if s[0] == "text" and s[2]]
        check(len(sp_mid) == 1, f"_tell serializes concurrent calls (1 sent before turn_complete): {sp_mid}")
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.18)
        sp_end = [s[1] for s in say[n_ser:] if s[0] == "text" and s[2]]
        check(len(sp_end) == 2 and t_a.done() and t_b.done(), f"_tell emits second after turn_complete: {sp_end}")
        client.script.put_nowait(SC(turn_complete=True))
        await asyncio.sleep(0.04)

        sid = b.sid
        b.backlog.append({"type": "notice", "text": "buffered"})
        seq_during_backlog: list[int] = []
        ws2 = FakeWS(on_send=lambda p: seq_during_backlog.append(b.last_ctx_seq) if p.get("type") == "notice" else None)
        ws.dead = True
        ws.q.put_nowait(None)
        await asyncio.sleep(0.06)
        ws2.push({**hello, "sid": sid, "ctx_seq": 99})
        task2 = asyncio.create_task(L.handle_live_websocket(ws2))
        await asyncio.sleep(0.1)
        check(seq_during_backlog == [99], f"reattach absorbs hello before backlog replay: {seq_during_backlog}")
        ws2.push({"type": "stop"})
        await asyncio.sleep(0.08)
        check(task2.done() and not L._live, "clean shutdown after reattach")
    finally:
        F.search_and_create_garment = orig_search
        FK.search = orig_fk
        L.make_gemini_live_client = orig_client_fn
        L._live.clear()


async def test_randomized_state_machine_fuzz() -> None:
    print("[randomized state-machine fuzz]")
    orig_fk = FK.search
    FK.search = lambda *a, **kw: []
    try:
        rng = random.Random(20261229)
        all_items = [
            {"id": "bag1", "slot": "bag", "name": "토트백", "category": "accessory", "style": "right_hand"},
            {"id": "scarf1", "slot": "neckwear", "name": "목도리", "category": "accessory", "style": "auto"},
            {"id": "coat1", "slot": "outer", "name": "코트", "category": "outer", "style": "open"},
            {"id": "top1", "slot": "top", "name": "셔츠", "category": "top", "style": "tucked"},
        ]
        for trial in range(30):
            ws = FakeWS()
            b = L._Bridge(ws, {"type": "hello", "ctx_seq": 1, "worn": [dict(x) for x in all_items], "bag_side": "right_hand"})
            tells: list[str] = []

            async def fake_tell(txt: str) -> None:
                tells.append(txt)

            b._tell = fake_tell  # type: ignore[assignment]
            max_seq_seen = 1
            known_fits: set[str] = set()
            consumed_fits: set[str] = set()

            for step in range(25):
                op = rng.choice(["adj", "try", "ctx", "stale_ctx", "fitted", "dup_fitted", "expire", "toggle_tool"])
                if op == "adj":
                    slot = rng.choice(["bag", "outer", "top"])
                    style = rng.choice(list(L._ALLOWED_ADJUST_BY_SLOT[slot]))
                    before_len = len(ws.out)
                    res = await b._adjust_wearing(slot, style)
                    has_slot = any(w["slot"] == slot for w in b.worn)
                    if not has_slot:
                        assert "error" in res and len(ws.out) == before_len, (trial, step, res)
                    else:
                        fid = ws.out[-1]["fit_id"]
                        assert fid in b.pending_fits and fid not in known_fits
                        known_fits.add(fid)
                elif op == "try":
                    fid = b._start_fitting("try_on", "coat1", "outer")
                    known_fits.add(fid)
                elif op == "ctx":
                    max_seq_seen += 1
                    subset = [dict(x) for x in all_items if rng.random() > 0.3]
                    b._absorb_context({"type": "context", "ctx_seq": max_seq_seen, "worn": subset})
                    assert b.last_ctx_seq == max_seq_seen
                    assert len(b.worn) == len(subset)
                elif op == "stale_ctx":
                    prev_worn = list(b.worn)
                    prev_seq = b.last_ctx_seq
                    b._absorb_context({"type": "context", "ctx_seq": max(0, prev_seq - rng.randint(1, 3)), "worn": []})
                    assert b.last_ctx_seq == prev_seq and b.worn == prev_worn
                elif op == "fitted" and known_fits:
                    fid = rng.choice(list(known_fits))
                    was_active = fid in b.pending_fits
                    was_cancelled = b.pending_fits[fid].cancelled if was_active else False
                    was_adj_bag = b.pending_fits[fid].kind == "adjust_wearing" and b.pending_fits[fid].slot == "bag" if was_active else False
                    status = rng.choice(["applied", "unchanged", "not_worn", "removed_by_user", "cancelled", "error"])
                    t0 = len(tells)
                    await b._on_fitted({"fit_id": fid, "ok": status in ("applied", "unchanged"), "status": status, "slot": "bag" if was_adj_bag else "outer", "applied_style": "left_hand"})
                    if not was_active:
                        assert len(tells) == t0, "inactive fit_id emitted _tell"
                    else:
                        consumed_fits.add(fid)
                        assert fid not in b.pending_fits
                        if status == "cancelled":
                            assert len(tells) == t0, "cancelled emitted _tell"
                        elif was_cancelled and status == "applied":
                            assert "변경 완료" not in tells[-1], "cancelled fit falsely claimed success"
                elif op == "dup_fitted" and consumed_fits:
                    fid = rng.choice(list(consumed_fits))
                    t0 = len(tells)
                    await b._on_fitted({"fit_id": fid, "ok": True, "status": "applied"})
                    assert len(tells) == t0, "duplicate fit_id emitted _tell"
                elif op == "expire" and b.pending_fits:
                    fid = rng.choice(list(b.pending_fits))
                    b.pending_fits[fid].expires_at = time.monotonic() - 1.0
                    b._prune_pending_fits()
                    assert fid not in b.pending_fits
                elif op == "toggle_tool":
                    if b.tool_tasks:
                        b.tool_tasks.clear()
                    else:
                        b.tool_tasks["t"] = asyncio.create_task(asyncio.sleep(0))
                        await asyncio.sleep(0)
        check(True, "30x25 randomized state-machine fuzz transitions passed all invariants")
    finally:
        FK.search = orig_fk


async def test_loop_watch() -> None:
    print("[loop_watch]")
    src = Path(LW.__file__).read_text(encoding="utf-8")
    check("traceback" not in src and "linecache" not in src, "loop_watch avoids traceback/linecache")
    check("f_back" in src and "threading.Event" in src, "loop_watch uses f_back & stop Event")
    prev = os.environ.get("K_SERVICE")
    try:
        os.environ["K_SERVICE"] = "atelier-prod"
        importlib.reload(LW)
        check(LW.STALL_S == 2.0, f"loop_watch STALL_S=2.0 under K_SERVICE: {LW.STALL_S}")
    finally:
        if prev is None:
            os.environ.pop("K_SERVICE", None)
        else:
            os.environ["K_SERVICE"] = prev
        importlib.reload(LW)
    t = asyncio.create_task(LW.watch_loop())
    await asyncio.sleep(0.08)
    t.cancel()
    await asyncio.gather(t, return_exceptions=True)
    check(t.done(), "loop_watch cancels cleanly")


async def test_qa_regressions() -> None:
    print("[qa-reviewer P1/P2 regressions]")
    full_worn = [
        {"id": "b1", "slot": "bag", "name": "토트백", "category": "accessory", "style": "right_hand"},
        {"id": "c1", "slot": "outer", "name": "코트", "category": "outer", "style": "auto"},
        {"id": "t1", "slot": "top", "name": "셔츠", "category": "top", "style": "tucked"},
        {"id": "p1", "slot": "bottom", "name": "팬츠", "category": "bottom", "style": "auto"},
        {"id": "s1", "slot": "neckwear", "name": "스카프", "category": "accessory", "style": "auto"},
        {"id": "w1", "slot": "wrist", "name": "시계", "category": "accessory", "style": "auto"},
    ]
    # P1 #1: false positives must return None
    for fp in (
        "왼손잡이예요",
        "저는 오른손잡이에요",
        "손목시계 왼손에 차 줘",
        "반대쪽 모습 보여 줘",
        "반대쪽으로 돌려 줘",
        "가게 열어 줘",
        "공유 창 열어 줘",
        "옷장 열어 줘",
        "오픈해 놓은 가게",
        "문제 풀어 줘",
        "스카프 풀어 줘",
        "벨트 풀어 줘",
        "신발 끈 풀어 줘",
        "다른 코트 추천해줘",
        "왼손이 차가워요",
        "오픈해 놓은 코트 어때요",
        "가방 안에 넣어 줘",
        "옷장 꺼내 줘",
        "다른 옷 꺼내 줘",
        "다른 거 꺼내 줘",
        "리스트 꺼내 줘",
        "서랍 안에 넣어 줘",
        "장바구니 안에 넣어 줘",
        "방 안에 넣어 줘",
        "안에 넣어 줘",
        "셔츠 옷장에 넣어 줘",
    ):
        got = L.wants_adjust_wearing(fp, full_worn)
        check(got is None, f"P1#1 no false adjust: {fp!r} -> {got}")

    # P1 #1: cross-bag try_on & pocket jacket must NOT be blocked
    check(L.wants_try_on("크로스백 입혀 줘"), "P1#1 wants_try_on allows 크로스백 입혀 줘")
    check(not L.wants_try_on("가방 크로스로 걸쳐 줘"), "P1#1 wants_try_on rejects 크로스로 걸쳐 줘")
    check(not L._UNSUPPORTED_ACTION_RE.search("포켓 달린 재킷 찾아 줘"), "P1#1 pocket jacket not blocked")
    check(bool(L._UNSUPPORTED_ACTION_RE.search("코트 주머니에 손 넣어 줘")), "P1#1 hand-in-pocket still flagged")
    check(bool(L._UNSUPPORTED_ACTION_RE.search("손 포켓에 넣어 줘")), "P1#1 hand-in-pocket reversed still flagged")

    # P2 #3: true positives / previously missed phrases
    for phrase, want in (
        ("반대 손으로 조금 옮겨 줘.", ("bag", "opposite_hand")),
        ("다른 손으로 옮겨 줘", ("bag", "opposite_hand")),
        ("다른 쪽 손으로 바꿔 줘", ("bag", "opposite_hand")),
        ("반대쪽으로 옮겨 줘", ("bag", "opposite")),
        ("왼손으로 들어 봐", ("bag", "left_hand")),
        ("오른쪽 어깨에 메 줘", ("bag", "right_shoulder")),
        ("크로스로 매 줘", ("bag", "crossbody")),
        ("크로스 메 줘", ("bag", "crossbody")),
        ("코트 잠가 줘", ("outer", "closed")),
        ("단추 채워 줘", ("outer", "closed")),
        ("지퍼 올려 줘", ("outer", "closed")),
        ("지퍼 내려 줘", ("outer", "open")),
        ("단추 풀어 줘", ("outer", "open")),
        ("어깨에 걸쳐 줘", ("outer", "draped")),
        ("셔츠 넣어 입어 줘", ("top", "tucked")),
        ("셔츠 안에 넣어 줘", ("top", "tucked")),
        ("셔츠 바지 안에 넣어 줘", ("top", "tucked")),
        ("셔츠 밖으로 빼 줘", ("top", "untucked")),
    ):
        got = L.wants_adjust_wearing(phrase, full_worn)
        check(got == want, f"P2#3 adjust {phrase!r} -> {got} (want {want})")

    # P2 #3: outer style='auto' opposite resolves to 'closed'
    ws = FakeWS()
    b = L._Bridge(ws, {"type": "hello", "ctx_seq": 1, "worn": [dict(x) for x in full_worn]})
    await b._adjust_wearing("outer", "opposite")
    check(ws.out[-1]["style"] == "closed", f"P2#3 outer auto opposite -> closed: {ws.out[-1]}")
    b.pending_fits.clear()

    # P1 #2: conversational idioms never trigger _correct_unsupported_promise
    told: list[str] = []
    async def fake_tell(txt: str) -> None:
        told.append(txt)
    b._tell = fake_tell  # type: ignore[assignment]
    for ut, said in (
        ("코트 어때요?", "말씀 들어 볼게요."),
        ("코트 어때요?", "궁금한 점 풀어 드릴게요."),
        ("코트 고민이에요", "고민 풀어 드릴게요."),
        ("코트 코디 알려줘", "팁을 하나 넣어 드릴게요."),
        ("코트 분위기 어때?", "분위기 바꿔 볼게요."),
        ("코트 공유 창 열어 줘", "공유 창을 열어 드릴게요."),
        ("코트 오해가 있어요", "오해 풀어 드릴게요."),
        ("코트 추천해 줘", "추천을 넣어 드릴게요."),
        ("안녕하세요", "오늘도 잘 부탁드릴게요."),
        ("왼손잡이예요", "네, 조금 더 들어 볼게요."),
        ("코트 어때요?", "조금 더 들어 볼게요."),
        ("왼손잡이예요", "네, 말씀 들어 볼게요."),
    ):
        b.acted = False
        b.quiet = False
        b.user_text_closed = True
        b._corrected_unsupported = False
        b.user_text = ut
        before = len(told)
        await b._correct_unsupported_promise(said)
        await asyncio.sleep(0.02)
        check(len(told) == before, f"P1#2 no false correction: {ut!r} / {said!r} -> {told[before:]}")

    # Real unsupported promise still fires once
    b.acted = False
    b.user_text_closed = True
    b._corrected_unsupported = False
    b.user_text = "코트 주머니에 손 넣어 줘"
    before = len(told)
    await b._correct_unsupported_promise("네, 주머니에 손 넣어 드릴게요.")
    await asyncio.sleep(0.02)
    check(len(told) == before + 1 and "[시스템 정정]" in told[-1], "P1#2 real unsupported promise still corrected")

    # P1 #3: rear-angle QA does not leak outer open/closed into check_items or style_rule
    orig_ask = F._ask_json
    try:
        prompts: list[str] = []
        F._ask_json = lambda contents, **kw: (prompts.append(contents[1]), {"passed": True, "missing_items": [], "hallucinated_slots": [], "placement_issues": []})[1]
        F._verify_rendered_outfit(
            Image.new("RGB", (64, 96), (200, 200, 200)),
            [{"name": "코트", "category": "outer", "slot": "outer", "style": "open"}],
            has_outer=True,
            angle="180",
            forbidden_slots=[],
        )
        check('"style": "auto"' in prompts[-1] and "open vs closed" not in prompts[-1], f"P1#3 rear QA drops outer open: {prompts[-1][:300]}")
        F._verify_rendered_outfit(
            Image.new("RGB", (64, 96), (200, 200, 200)),
            [{"name": "코트", "category": "outer", "slot": "outer", "style": "closed"}, {"name": "셔츠", "category": "top", "slot": "top", "style": "tucked"}],
            has_outer=False,
            angle="180",
            forbidden_slots=[],
        )
        check("open vs closed" not in prompts[-1] and "draped cape-style vs sleeves" in prompts[-1], "P1#3 rear QA style_rule excludes open vs closed")
    finally:
        F._ask_json = orig_ask

    # P1 #4: unchanged on try_on/import_and_wear does not leak 'auto' or ''
    for kind, asty in (("try_on", "auto"), ("import_and_wear", "")):
        fid = b._start_fitting(kind, "h1", "headwear")
        before = len(told)
        await b._on_fitted({"fit_id": fid, "ok": True, "status": "unchanged", "applied_style": asty, "slot": "headwear"})
        check(
            len(told) == before + 1 and "'auto'" not in told[-1] and "''" not in told[-1] and "이미 착용 중이라" in told[-1],
            f"P1#4 unchanged {kind}({asty!r}) clean: {told[-1]}",
        )

    # P1 #5: accessory slot resolution, dress<->top/bottom replacement, and multi-item batch partial removal
    b2 = L._Bridge(FakeWS(), {
        "type": "hello", "ctx_seq": 1,
        "closet": [
            {"id": "26_lp_cap", "name": "캐시미어 베이스볼 캡", "category": "accessory"},
            {"id": "d1", "name": "실크 원피스", "category": "dress"},
        ],
        "worn": [
            {"id": "old_cap", "slot": "headwear", "name": "구 모자", "category": "accessory"},
            {"id": "t1", "slot": "top", "name": "셔츠", "category": "top"},
            {"id": "p1", "slot": "bottom", "name": "팬츠", "category": "bottom"},
        ],
    })
    b2.user_text = "옷장에 있는 모자 입혀 줘"
    await b2._wear_from_closet("26_lp_cap")
    cap_pf = next(iter(b2.pending_fits.values()))
    check(cap_pf.slot == "headwear" and "headwear" in cap_pf.target_slots, f"P1#5 _wear_from_closet resolves accessory slot: {cap_pf}")
    b2._absorb_context({
        "type": "context", "ctx_seq": 2,
        "worn": [
            {"id": "26_lp_cap", "slot": "headwear", "name": "캐시미어 베이스볼 캡", "category": "accessory"},
            {"id": "t1", "slot": "top", "name": "셔츠", "category": "top"},
            {"id": "p1", "slot": "bottom", "name": "팬츠", "category": "bottom"},
        ],
    })
    check(not cap_pf.concurrent_removed, f"P1#5 same-slot accessory replace not concurrent_removed: {cap_pf.concurrent_removed}")
    b2.pending_fits.clear()

    b2.user_text = "옷장에 있는 원피스 입혀 줘"
    await b2._wear_from_closet("d1")
    dr_pf = next(iter(b2.pending_fits.values()))
    b2._absorb_context({
        "type": "context", "ctx_seq": 3,
        "worn": [
            {"id": "26_lp_cap", "slot": "headwear", "name": "캐시미어 베이스볼 캡", "category": "accessory"},
            {"id": "d1", "slot": "dress", "name": "실크 원피스", "category": "dress"},
        ],
    })
    check(not dr_pf.concurrent_removed, f"P1#5 dress replacing top+bottom not concurrent_removed: {dr_pf.concurrent_removed}")
    b2.pending_fits.clear()

    # Multi-item batch: removing 1 of 2 does NOT cancel surviving item; removing both DOES cancel
    b2._tell = fake_tell  # type: ignore[assignment]
    orig_fk = FK.search
    FK.search = lambda *a, **kw: []
    try:
        bfid = b2._start_fitting("import_and_wear", "hat1", "headwear")
        bpf = b2.pending_fits[bfid]
        bpf.target_ids.add("shoe1")
        bpf.target_slots.add("shoes")
        b2._absorb_context({"type": "context", "ctx_seq": 4, "worn": [
            {"id": "hat1", "slot": "headwear", "name": "모자A", "category": "accessory"},
            {"id": "shoe1", "slot": "shoes", "name": "신발A", "category": "shoes"},
        ]})
        b2._absorb_context({"type": "context", "ctx_seq": 5, "worn": [
            {"id": "shoe1", "slot": "shoes", "name": "신발A", "category": "shoes"},
        ]})
        check(not bpf.cancelled and "모자A" in bpf.concurrent_removed, f"P1#5 partial batch removal keeps active: {bpf}")
        before = len(told)
        await b2._on_fitted({"fit_id": bfid, "ok": True, "status": "applied", "worn_ids": ["shoe1"]})
        check(len(told) == before + 1 and "직접 뺐습니다" not in told[-1] and "모자A" in told[-1], f"P1#5 surviving batch item applied with removed note: {told[-1]}")

        bfid2 = b2._start_fitting("import_and_wear", "hat2", "headwear")
        bpf2 = b2.pending_fits[bfid2]
        bpf2.target_ids.add("shoe2")
        bpf2.target_slots.add("shoes")
        b2._absorb_context({"type": "context", "ctx_seq": 6, "worn": [
            {"id": "hat2", "slot": "headwear", "name": "모자B", "category": "accessory"},
            {"id": "shoe2", "slot": "shoes", "name": "신발B", "category": "shoes"},
        ]})
        b2._absorb_context({"type": "context", "ctx_seq": 7, "worn": []})
        check(bpf2.cancelled, "P1#5 removing all batch items cancels PendingFit")
    finally:
        FK.search = orig_fk

    # P2 #1: ResultCache.get / _hydrate do not overwrite newer put on slow stale GCS pull
    with tempfile.TemporaryDirectory() as td:
        rc = MO.ResultCache(Path(td))
        pull_started = threading.Event()
        pull_release = threading.Event()

        class StaleGcs:
            def list_keys(self) -> list[str]:
                return ["k_race"]
            def get(self, name: str) -> bytes | None:
                if name == "k_race.json":
                    pull_started.set()
                    pull_release.wait(2.0)
                    return b'{"ok": false}'
                if name == "k_race.bin":
                    return b"stale"
                return None
            def put(self, name: str, data: bytes, content_type: str = "") -> bool:
                return True

        rc._gcs = StaleGcs()  # type: ignore[assignment]
        th = threading.Thread(target=rc._hydrate)
        th.start()
        pull_started.wait(1.0)
        rc.put("k_race", b"fresh", {"ok": True}, public=True)
        pull_release.set()
        th.join(timeout=2.0)
        check((Path(td) / "k_race.bin").read_bytes() == b"fresh" and rc.get("k_race") == (b"fresh", {"ok": True}), "P2#1 slow _hydrate does not overwrite newer put")

        # Also test slow get() GCS pull vs concurrent put()
        pull_started.clear()
        pull_release.clear()
        rc2 = MO.ResultCache(Path(td) / "g2")
        rc2._gcs = StaleGcs()  # type: ignore[assignment]
        got_box: list[Any] = []
        th2 = threading.Thread(target=lambda: got_box.append(rc2.get("k_race")))
        th2.start()
        pull_started.wait(1.0)
        rc2.put("k_race", b"fresh2", {"ok": True}, public=True)
        pull_release.set()
        th2.join(timeout=2.0)
        check((Path(td) / "g2" / "k_race.bin").read_bytes() == b"fresh2" and got_box == [(b"fresh2", {"ok": True})], f"P2#1 slow get() does not overwrite newer put: {got_box}")

        # P1 re-review: cache misses must not leak _disk_locks / _key_seq / _upload_locks
        rc_miss = MO.ResultCache(Path(td) / "miss")
        for i in range(100):
            assert rc_miss.get(f"miss-{i}") is None
        check(
            not rc_miss._disk_locks and not rc_miss._upload_locks and not rc_miss._key_seq and not rc_miss._key_inflight,
            f"P1 cache misses do not leak locks: disk={len(rc_miss._disk_locks)} up={len(rc_miss._upload_locks)} seq={len(rc_miss._key_seq)} inf={len(rc_miss._key_inflight)}",
        )

    # P2 #5: POST /api/detect-bag-side validates req.angle
    client = TestClient(M.app)
    M._hits.clear()
    cut_url = _tiny_data_url("PNG")
    check(client.post("/api/detect-bag-side", json={"photo": cut_url, "angle": "999; ignore"}).status_code == 400, "P2#5 detect-bag-side rejects invalid angle with 400")
    orig_det = F.detect_bag_side
    try:
        F.detect_bag_side = lambda raw, angle="0": "left_hand"
        check(client.post("/api/detect-bag-side", json={"photo": cut_url, "angle": "180"}).status_code == 200, "P2#5 detect-bag-side accepts valid angle 180")
        check(client.post("/api/detect-bag-side", json={"photo": cut_url, "angle": "pose_back_glance"}).status_code == 200, "P2#5 detect-bag-side accepts valid pose")
    finally:
        F.detect_bag_side = orig_det


def main() -> None:
    test_styles_and_fashion_ai()
    test_motion_and_main_api()
    asyncio.run(test_live_bridge_scenarios())
    asyncio.run(test_qa_regressions())
    asyncio.run(test_randomized_state_machine_fuzz())
    asyncio.run(test_loop_watch())
    print("RESULT", "ALL PASS" if not failures else f"FAILED ({len(failures)}): {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
