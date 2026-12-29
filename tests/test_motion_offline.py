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
if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
