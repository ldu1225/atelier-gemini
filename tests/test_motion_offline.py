"""Offline checks for the living avatar: turn reading, key colours, cut-out and shared jobs. No API calls."""
import sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image, ImageDraw
from backend.services import motion as m

ONE_WAY = ["F", "F", "FL", "L", "BL", "B", "BR", "R", "FR", "F"]
def test_turn_reading():
    assert m.read_turn(ONE_WAY, 0.5)[0]
    assert m.read_turn(ONE_WAY[::-1], 0.5)[0]
    # Ending on FR (315 deg) 1 frame shy of the locked final F frame must still pass
    ok315, path315 = m.read_turn(["F","F","F","FL","FL","FL","L","L","L","BL","BL","BL","B","B","B","B","B","BR","BR","R","R","FR","FR","FR"], 0.25)
    assert ok315 and path315[-1][1] == 360.0
    assert set(m.KINDS) == {"idle", "turn", "walk", "glance", "side"}
    assert not m.read_turn(["F", "FL", "L", "BL", "B", "BL", "L", "FL", "F"], 0.5)[0]  # came back the same way
    assert not m.read_turn(["F"] * 10, 0.5)[0]
    assert not m.read_turn(["?", None, 3], 0.5)[0]
def figure(shirt, key):
    im = Image.new("RGB", (900, 1600), m.KEYS[key]); d = ImageDraw.Draw(im)
    d.rectangle((300, 300, 600, 900), fill=shirt); d.rectangle((320, 900, 580, 1450), fill=(20, 20, 22))
    return im
def test_keys():
    assert m.pick_key([Image.new("RGB", (50, 50), "white")]) == "green"
    assert m.pick_key([Image.new("RGB", (50, 50), (0, 110, 70))]) == "magenta"
    assert m.pick_key([Image.new("RGB", (50, 50), (135, 152, 130))]) == "magenta"  # muted sage green
    for shirt, key in (((255, 255, 255), "green"), ((0, 110, 70), "magenta"), ((8, 8, 8), "green")):
        cut, box = m.key_out(figure(shirt, key), key)
        px = cut.getpixel((cut.width // 2, cut.height // 3))
        assert px[3] == 255 and max(abs(a - b) for a, b in zip(px, shirt)) < 12, (shirt, px)
        assert cut.getpixel((1, 1))[3] == 0 and 0 < box[0] < box[2] < 1
    assert m.key_out(Image.new("RGB", (900, 1600), (226, 227, 229)), "green") is None
def test_start_frame():
    cut, box = m.key_out(figure((255, 255, 255), "green"), "green")
    frame, placed = m.start_frame(cut, box, "green", False)
    assert frame.size == (720, 1280) and 0 < placed[1] < placed[3] < 0.97 and abs(placed[0] + placed[2] - 1) < 0.01
def test_shared_job(tmp=Path("/tmp/atelier-motion-test")):
    c, runs, out = m.ResultCache(tmp), [], []
    def work(): runs.append(1); time.sleep(0.2); return 7
    ts = [threading.Thread(target=lambda: out.append(c.once("k", work))) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert out == [7] * 6 and len(runs) == 1
    c.put("private", b"x", {}, public=False); assert not (tmp / "private.bin").exists()
def test_visits():
    v = m.Visits(); v.note("a", 5); assert v.current("a", 5) and not v.current("a", 4)
def test_check_turn_tuple_and_bag():
    imgs = [Image.new("RGB", (64, 96), (200, 200, 200)) for _ in ONE_WAY]
    ref = Image.new("RGB", (64, 96), (180, 180, 180))
    orig_part = m.imaging_part
    try:
        m.imaging_part = lambda im: b"img"
        # ONE_WAY = ["F", "F", "FL", "L", "BL", "B", "BR", "R", "FR", "F"]
        sides_ok = ["R", "R", "R", "N", "C", "L", "L", "N", "R", "R"]  # wearer left_hand
        sides_bad = ["L", "L", "R", "N", "C", "R", "L", "N", "R", "R"]  # flipped on front & back
        ok_t, path_t, facing_t = m._check_turn(imgs, 0.5, lambda *a, **kw: ({"facing": ONE_WAY, "bag_img_side": sides_ok}, None, "gemini-helium"), has_bag=True, bag_side="left_hand")
        assert ok_t and path_t and facing_t == ONE_WAY
        ok_b, path_b, _ = m._check_turn(imgs, 0.5, lambda *a, **kw: ({"facing": ONE_WAY, "bag_img_side": sides_bad}, None, "gemini-helium"), has_bag=True, bag_side="left_hand")
        assert not ok_b and path_b == []
        # With empty bag_side and ref_frame prepended, an entirely flipped turn (self-consistent as right_hand) is caught vs ref (R, F)
        ok_ref, _, _ = m._check_turn(
            imgs, 0.5,
            lambda *a, **kw: ({"facing": ["F", *ONE_WAY], "bag_img_side": ["R", "L", "L", "N", "N", "N", "R", "N", "N", "N", "L"]}, None, "gemini-helium"),
            has_bag=True, bag_side="", ref_frame=ref,
        )
        assert not ok_ref
        seen_n = []
        def cap(contents, **kw):
            seen_n.append(contents[1])
            return {"frames": [{"bag_img_side": "R", "facing": "F"}, {"bag_img_side": "L", "facing": "F"}]}, None, "gemini-helium"
        assert m._check_bag_consistency(imgs, "", cap, ref_frame=ref) is False
        assert "7 frames" in seen_n[0] and "VIEWER'S LEFT" in seen_n[0] and "reference starting front still" in seen_n[0]
        assert m._check_bag_consistency(imgs, "crossbody", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("skip crossbody"))) is True
    finally:
        m.imaging_part = orig_part
def test_check_bag_side_sequence():
    # All 5 muse_champagne_gala patterns (input still is left_hand -> viewer R on front F)
    assert not m.check_bag_side_sequence([("R", "F"), ("L", "F"), ("L", "F"), ("L", "F")])  # idle flipped
    assert not m.check_bag_side_sequence([("L", "F"), ("L", "F"), ("C", "FL"), ("N", "L"), ("R", "B"), ("R", "F")], bag_side="left_hand")  # turn flipped
    assert not m.check_bag_side_sequence([("R", "F"), ("L", "F"), ("L", "F")])  # walk flipped
    assert not m.check_bag_side_sequence([("R", "F"), ("C", "S"), ("R", "B"), ("R", "B"), ("R", "F")])  # glance flipped on back
    assert m.check_bag_side_sequence([("R", "F"), ("R", "S"), ("C", "S"), ("L", "S"), ("R", "F")])  # side pass
    # Duplicate "2" always fails, even on S or crossbody
    assert not m.check_bag_side_sequence([("R", "F"), ("2", "S")], bag_side="left_hand")
    assert not m.check_bag_side_sequence([("C", "F"), ("2", "F")], bag_side="crossbody")
    # Crossbody without duplicates passes regardless of L/R
    assert m.check_bag_side_sequence([("L", "F"), ("R", "F"), ("L", "B")], bag_side="crossbody")
    # Valid full turn for right_hand (front L, back R)
    assert m.check_bag_side_sequence(["L", "N", "R", "L"], facing_override=["F", "L", "B", "F"], bag_side="right_hand")
if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
