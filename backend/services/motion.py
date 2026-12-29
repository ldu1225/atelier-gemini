"""Living avatar: turns one fitted still into a looping idle clip, a full 360 turn, and editorial pose clips.

Every clip starts and ends on the exact same frame (`start_frame`) over a flat key colour, so:
- the browser removes the background per frame in a WebGL shader (compatible with every studio backdrop),
- all five motions (`idle`, `turn`, `walk`, `glance`, `side`) transition into one another with zero seam,
- public catalog renders persist locally and optionally to GCS (read/write-through), while any look built
  from a customer's own photo stays strictly in memory and never touches disk or GCS.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import google.auth
import google.auth.transport.requests
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from backend.config import BASE_DIR, MOTION_CACHE_BUCKET, MOTION_MODEL, MOTION_RESOLUTION, STYLES_BY_SLOT
from backend.services import imaging
from backend.services.auth import get_credentials, make_gemini_media_client

logger = logging.getLogger("atelier.motion")

KEYS: dict[str, tuple[int, int, int]] = {"green": (0, 177, 64), "magenta": (255, 0, 200)}
KEY_TEXT = {"green": "chroma green (#00B140)", "magenta": "chroma magenta (#FF00C8)"}
STUDIO_GREY = (226, 227, 229)

# Five motions per outfit: idle + 360 turn + 3 distinct editorial poses.
KINDS: dict[str, int] = {"idle": 4, "turn": 6, "walk": 4, "glance": 4, "side": 4}
CORE_KINDS: tuple[str, ...] = ("idle", "turn")
POSE_KINDS: tuple[str, ...] = ("walk", "glance", "side")
VERSION = "m2"  # keep unchanged so existing verified try-on/idle/turn cache entries stay reusable
_CONCRETE_BAG_STYLES = frozenset(s for s in STYLES_BY_SLOT["bag"] if s != "auto")


def _bag_front_phrase(bag_side: str) -> str:
    return {
        "left_hand": "in the wearer's anatomical LEFT hand (viewer's RIGHT side in the starting front frame #0)",
        "right_hand": "in the wearer's anatomical RIGHT hand (viewer's LEFT side in the starting front frame #0)",
        "left_shoulder": "over the wearer's anatomical LEFT shoulder (viewer's RIGHT side in the starting front frame #0)",
        "right_shoulder": "over the wearer's anatomical RIGHT shoulder (viewer's LEFT side in the starting front frame #0)",
        "crossbody": "worn diagonally crossbody across the torso exactly as in the starting front frame #0",
    }.get(bag_side, "on the exact same anatomical hand/shoulder as in the starting front frame #0")

# ---------------------------------------------------------------- key colour


def _cbcr(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return -0.1687 * r - 0.3313 * g + 0.5 * b, 0.5 * r - 0.4187 * g - 0.0813 * b


def _key_share(img: Image.Image, key: tuple[int, int, int]) -> float:
    """Share of visible pixels whose colour would be damaged by keying out `key`."""
    small = img.convert("RGBA")
    small.thumbnail((256, 256))
    px = np.asarray(small, dtype=np.float32)
    seen = px[..., 3] > 128
    if not seen.any():
        return 0.0
    cb, cr = _cbcr(px[..., :3])
    kb, kr = _cbcr(np.asarray(key, dtype=np.float32))
    mag = float(np.hypot(kb, kr))
    along = (cb * kb + cr * kr) / mag
    return float(((along > 0.2 * mag) & seen).sum() / seen.sum())


def _muted_green_share(img: Image.Image) -> float:
    """Share of visible pixels with a genuine (even muted, e.g. sage/olive) green cast that despilling would turn grey."""
    small = img.convert("RGBA")
    small.thumbnail((256, 256))
    px = np.asarray(small, dtype=np.float32)
    seen = px[..., 3] > 128
    if not seen.any():
        return 0.0
    excess = px[..., 1] - np.maximum(px[..., 0], px[..., 2])
    return float(((excess > 8.0) & seen).sum() / seen.sum())


def pick_key(images: list[Image.Image]) -> str:
    """Green unless something worn is green (including muted sage/olive); then whichever key collides least."""
    green = max((_key_share(i, KEYS["green"]) for i in images), default=0.0)
    muted = max((_muted_green_share(i) for i in images), default=0.0)
    if green < 0.01 and muted < 0.05:
        return "green"
    magenta = max((_key_share(i, KEYS["magenta"]) for i in images), default=0.0)
    return "magenta" if magenta <= max(green, muted * 0.5) else "green"


def key_out(img: Image.Image, key_name: str) -> tuple[Image.Image, list[float]] | None:
    """Exact cut-out of a render on the key colour, cropped to the person. None when the backdrop is not the key."""
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = rgb.shape[:2]
    m = max(4, w // 60)
    rim = np.concatenate(
        [rgb[:m, :].reshape(-1, 3), rgb[: h // 2, :m].reshape(-1, 3), rgb[: h // 2, -m:].reshape(-1, 3)]
    )
    bg = np.median(rim, axis=0)
    want = np.asarray(KEYS[key_name], dtype=np.float32)
    bb, br = _cbcr(bg)
    kb, kr = _cbcr(want)
    mag = float(np.hypot(bb, br))
    if mag < 45 or float(np.hypot(bb - kb, br - kr)) > 0.55 * float(np.hypot(kb, kr)):
        return None
    cb, cr = _cbcr(rgb)
    dist = np.hypot(cb - bb, cr - br) / mag
    floor = np.clip((np.arange(h, dtype=np.float32)[:, None] / h - 0.86) / 0.04, 0, 1)
    lo, hi = 0.28 + 0.24 * floor, 0.62 + 0.22 * floor
    t = np.clip((dist - lo) / (hi - lo), 0, 1)
    alpha = t * t * (3 - 2 * t)
    a = np.maximum(alpha, 0.08)[..., None]
    rgb = np.clip((rgb - (1 - a) * bg) / a, 0, 255)
    near = np.clip(1 - (dist - 0.62) / 0.5, 0, 1)
    if key_name == "green":
        spill = np.maximum(rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2]), 0)
        rgb[..., 1] -= spill
    else:
        spill = np.maximum(np.minimum(rgb[..., 0], rgb[..., 2]) - rgb[..., 1], 0) * near
        rgb[..., 0] -= spill
        rgb[..., 2] -= spill
    out = Image.fromarray(np.dstack([rgb, alpha * 255]).astype(np.uint8), "RGBA")
    out.putalpha(out.getchannel("A").filter(ImageFilter.MinFilter(3)))
    solid = Image.fromarray(((alpha > 0.5) * 255).astype(np.uint8)).resize((w // 4, h // 4), Image.Resampling.BOX)
    box = solid.point(lambda v: 255 if v > 90 else 0).getbbox()
    if not box:
        return None
    x0, y0, x1, y1 = (v * 4 for v in box)
    if (x1 - x0) * (y1 - y0) < 0.02 * w * h:
        return None
    bleeds = y1 >= h - 8
    mx, my = int(0.05 * (x1 - x0)) + 8, int(0.03 * (y1 - y0)) + 8
    crop = (max(0, x0 - mx), max(0, y0 - my), min(w, x1 + mx), h if bleeds else min(h, y1 + my))
    cw, ch = crop[2] - crop[0], crop[3] - crop[1]
    rel = [(x0 - crop[0]) / cw, (y0 - crop[1]) / ch, min(1.0, (x1 - crop[0]) / cw), min(1.0, (y1 - crop[1]) / ch)]
    return imaging.clean_edge(out.crop(crop)), rel


def on_grey(rgba: Image.Image) -> Image.Image:
    """Plain 3:4 studio photo of a cut-out, used wherever a normal picture is needed (sharing, next fitting)."""
    h = round(rgba.height * 1.06)
    w = max(round(h * 0.75), rgba.width)
    out = Image.new("RGB", (w, h), STUDIO_GREY)
    bottom = h - round(rgba.height * 0.03)
    out.paste(rgba, ((w - rgba.width) // 2, bottom - rgba.height), rgba)
    return out


def start_frame(rgba: Image.Image, box: list[float], key_name: str, cut_off: bool) -> tuple[Image.Image, list[float]]:
    """Place the person on a clean 9:16 key-colour canvas with room to turn and pose."""
    big = MOTION_RESOLUTION != "720p"
    cw, ch = (1080, 1920) if big else (720, 1280)
    bx = (box[0] * rgba.width, box[1] * rgba.height, box[2] * rgba.width, box[3] * rgba.height)
    k = min(0.86 * ch / (bx[3] - bx[1]), 0.8 * cw / (bx[2] - bx[0]))
    fig = rgba.resize((max(1, round(rgba.width * k)), max(1, round(rgba.height * k))), Image.Resampling.LANCZOS)
    foot = ch if cut_off else round(0.95 * ch)
    left, top = round(cw / 2 - (bx[0] + bx[2]) / 2 * k), round(foot - bx[3] * k)
    canvas = Image.new("RGB", (cw, ch), KEYS[key_name])
    canvas.paste(fig, (left, top), fig)
    placed = [
        (left + bx[0] * k) / cw,
        (top + bx[1] * k) / ch,
        (left + bx[2] * k) / cw,
        min(1.0, (top + bx[3] * k) / ch),
    ]
    return canvas, placed


# ---------------------------------------------------------------- clips

_LOCK = (
    " Locked-off static camera with no zoom. The whole figure stays inside the frame at the same size and position. "
    "Perfectly flat, uniform {key} background in every frame: no floor, no shadow, no gradient, no reflection. "
    "One continuous shot, no cuts, no speech, no music, no text. "
    "Face, hair, body proportions and every piece of clothing and accessory stay exactly as in the image. "
    "If the person carries or wears any bag, keep it on the EXACT SAME anatomical hand or shoulder as frame #0 throughout every single frame: "
    "NEVER switch hands or shoulders, NEVER drop, vanish, or duplicate the bag, NEVER mirror the person, and rest only the FREE (empty) hand on the hip or pocket. "
    "The last frame is identical to the first frame."
)
_PROMPTS: dict[str, str] = {
    "idle": (
        "The person in the image stands relaxed and alive, like a model waiting between shots: gentle breathing, a slow "
        "weight shift from one hip to the other, a slight natural sway of the shoulders and arms and one soft blink. "
        "Keep any carried or worn bag in the exact same anatomical hand or shoulder as frame #0 without switching hands or dropping it. "
        "Feet stay planted, eyes to camera, mouth closed, calm expression. They then settle back into the starting pose."
    ),
    "turn": (
        "The person in the image makes exactly ONE full 360 degree turn on the spot with small steps, always rotating in the "
        "SAME direction at an even pace and NEVER turning back. In order the camera sees: 0s the front; 1.5s their profile "
        "with the nose pointing to the LEFT edge of the frame; 3s their back, face hidden; 4.5s their OTHER profile with the "
        "nose pointing to the RIGHT edge of the frame; 6s the front again in the starting pose. Arms relaxed at the sides. "
        "Keep any bag strictly attached to the exact same anatomical hand or shoulder as frame #0 through the entire 360-degree turn "
        "(never swap hands while rotating past the back, never drop or duplicate the bag)."
    ),
    "walk": (
        "The person in the image performs a poised, subtle runway lookbook step on the spot: takes one small graceful step "
        "slightly forward with one foot, shifts weight smoothly so the fabric and coat or dress hem drape and sway naturally, "
        "holds a confident warm slight smile with shoulders relaxed (keeping any handbag strictly in the exact same anatomical "
        "hand or shoulder as frame #0, never switching hands or dropping it, using only the free empty hand for balance), "
        "then steps smoothly back into the exact starting pose. Stay at the same horizontal center and camera distance without leaving the frame."
    ),
    "glance": (
        "The person in the image strikes a chic over-the-shoulder back-glance fashion lookbook pose: smoothly turns the body "
        "about 155 degrees away from the camera to clearly show the back of the outfit from head to toe, pauses gracefully "
        "for a beat while turning only the head back over the right shoulder to look warmly toward the camera with a calm "
        "confident expression (resting only the FREE, empty hand lightly near the hip or relaxed at the side, while keeping any "
        "handbag strictly in the exact same anatomical hand or shoulder as frame #0 — never switching hands), "
        "then smoothly turns back around to face the camera in the exact starting pose."
    ),
    "side": (
        "The person in the image strikes a crisp fashion editorial side-silhouette pose: smoothly angles the body into an "
        "80-degree side profile showing the clean line and drape of the outfit from head to toe, subtly rests only the FREE "
        "(empty) hand relaxed at the hip or pocket edge while keeping any carried bag strictly in the exact same anatomical "
        "hand or shoulder as frame #0 (never switching hands or putting the bag hand on the hip/pocket), glances softly toward "
        "the camera with a poised expression for a brief beat, then smoothly rotates back to the exact front starting pose."
    ),
}


def _generate(frame: Image.Image, kind: str, key_name: str, bag_side: str = "") -> bytes:
    client = make_gemini_media_client()
    if client is None:
        raise RuntimeError("Gemini API key is not available")
    raw = imaging.to_jpeg(frame, 96)
    image = {"type": "image", "data": base64.b64encode(raw).decode("ascii"), "mime_type": "image/jpeg"}
    prompt = _PROMPTS[kind] + _LOCK.format(key=KEY_TEXT[key_name])
    if bag_side in _CONCRETE_BAG_STYLES:
        prompt += (
            f" BAG ANATOMICAL LOCK: The bag starts {_bag_front_phrase(bag_side)}. "
            "It MUST stay on that exact same anatomical hand/shoulder in every frame and never switch to the opposite side "
            "(when viewed from behind at 180 degrees, wearer's anatomical left is viewer's LEFT and wearer's anatomical right is viewer's RIGHT)."
        )
    fmt: dict[str, Any] = {"type": "video", "aspect_ratio": "9:16", "duration": f"{KINDS[kind]}s"}
    if MOTION_RESOLUTION != "720p":
        fmt["resolution"] = MOTION_RESOLUTION
    last: Exception | None = None
    for attempt in range(3):
        try:
            res = client.interactions.create(
                model=MOTION_MODEL,
                input=[image, image, {"type": "text", "text": prompt}],
                response_format=fmt,
            )
            if res.output_video and res.output_video.data:
                return base64.b64decode(res.output_video.data)
            last = RuntimeError("no video data")
        except Exception as exc:
            last = exc
        msg = str(last)[:240]
        logger.warning("%s %s attempt %d failed: %s", MOTION_MODEL, kind, attempt + 1, msg)
        if attempt < 2:
            # Back off slightly longer on 429/rate-limit spikes during batch pre-rendering.
            delay = (6.0 if "429" in msg or "RESOURCE_EXHAUSTED" in msg else 2.0) * (attempt + 1)
            time.sleep(delay)
    raise RuntimeError("video generation failed") from last


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args], check=True, timeout=90, capture_output=True)


def _finish(raw: bytes, kind: str, fps: int = 4) -> tuple[bytes, list[Image.Image]]:
    """Silent, browser-friendly copy (every frame a keyframe for the turn, so dragging seeks instantly) + stills to check."""
    with tempfile.TemporaryDirectory(prefix="atelier-") as tmp:
        src, out = Path(tmp) / "in.mp4", Path(tmp) / "out.mp4"
        src.write_bytes(raw)
        gop = "1" if kind == "turn" else "24"
        _ffmpeg(
            [
                "-i",
                str(src),
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-g",
                gop,
                "-bf",
                "0",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out),
                "-vf",
                f"fps={fps},scale=-2:480",
                "-q:v",
                "3",
                str(Path(tmp) / "f%03d.jpg"),
            ]
        )
        frames = []
        for p in sorted(Path(tmp).glob("f*.jpg")):
            with Image.open(p) as im:
                frames.append(im.convert("RGB"))
        return out.read_bytes(), frames


def _key_rgb(frames: list[Image.Image]) -> list[int]:
    """Actual backdrop colour in the encoded clip, for the shader."""
    px = []
    for im in frames[:: max(1, len(frames) // 6)]:
        a = np.asarray(im)
        px += [a[:12, :].reshape(-1, 3), a[: a.shape[0] // 2, :8].reshape(-1, 3), a[: a.shape[0] // 2, -8:].reshape(-1, 3)]
    return [int(v) for v in np.median(np.concatenate(px), axis=0)]


_FACING = {"F": 0, "FL": 45, "L": 90, "BL": 135, "B": 180, "BR": 225, "R": 270, "FR": 315}


def _sheet(frames: list[Image.Image], cols: int = 8) -> Image.Image:
    w, h = 170, 300
    rows = -(-len(frames) // cols)
    out = Image.new("RGB", (cols * w, rows * h), "white")
    draw = ImageDraw.Draw(out)
    for i, im in enumerate(frames):
        fig = im.copy()
        fig.thumbnail((w - 6, h - 24))
        x, y = (i % cols) * w, (i // cols) * h
        out.paste(fig, (x + (w - fig.width) // 2, y + 22))
        draw.text((x + 6, y + 4), f"#{i}", fill="black", font_size=16)
    return out


def read_turn(facing: list[str], step: float) -> tuple[bool, list[list[float]]]:
    """Unwrap per-frame facing labels into [seconds, degrees] pairs; ok only for one full turn that never reverses.

    Because the clip is interpolated [start, start], the very last frame at `len(facing) * step` is locked to front (F).
    Accepting an ending sample of 315..405 deg (e.g. ending on FR/FL just before the final F frame) avoids discarding
    a clean full rotation due to 4fps sampling quantization, while still rejecting half-turn ping-pongs (which end near 0).
    """
    pts: list[tuple[float, float]] = []
    prev = None
    total = 0.0
    for i, label in enumerate(facing):
        deg = _FACING.get(str(label).strip().upper())
        if deg is None:
            continue
        if prev is not None:
            total += (deg - prev + 540) % 360 - 180
        prev = deg
        pts.append((round(i * step, 3), total))
    if len(pts) < 8:
        return False, []
    vals = [p[1] for p in pts]
    sign = 1 if vals[-1] >= 0 else -1
    peak = back = 0.0
    for v in vals:
        peak = max(peak, v * sign)
        back = max(back, peak - v * sign)
    sides = {str(f).strip().upper() for f in facing}
    end_abs = abs(vals[-1])
    ok = (
        314 <= end_abs <= 406
        and back <= 45
        and "B" in sides
        and bool({"L", "BL"} & sides)
        and bool({"R", "BR"} & sides)
        and len(sides) >= 5
    )
    if not ok:
        return False, []
    out: list[list[float]] = []
    best = -1.0
    for sec, v in pts:
        if v * sign > best:
            best = v * sign
            out.append([sec, v])
    if out and out[-1][1] * sign < 360.0:
        out.append([round(len(facing) * step, 3), 360.0 * sign])
    return True, out


def check_bag_side_sequence(
    rows: list[Any],
    facing_override: list[str] | None = None,
    bag_side: str = "",
) -> bool:
    """Deterministically verify a bag stays on the same anatomical side using viewer-side codes + facing.

    Each row is `(bag_img_side, facing)`, `{"bag_img_side": ..., "facing": ...}`, or a bare `bag_img_side`
    string when `facing_override` supplies per-frame facing codes.
    `bag_img_side` is strictly VIEWER image side: L (viewer left), R (viewer right), C (center),
    N (none/occluded), 2 (two/duplicated bags). Only unambiguous F (front) and B (back) frames are
    enforced; side/three-quarter frames and C/N are ignored to avoid false rejections.
    """
    parsed: list[tuple[str, str]] = []
    for idx, row in enumerate(rows):
        if isinstance(row, dict):
            raw_s = row.get("bag_img_side")
            raw_f = row.get("facing")
        elif isinstance(row, (tuple, list)):
            raw_s = row[0] if len(row) >= 1 else ""
            raw_f = row[1] if len(row) >= 2 else ""
        else:
            raw_s = row
            raw_f = ""
        if facing_override is not None and idx < len(facing_override):
            raw_f = facing_override[idx]
        side = str(raw_s or "").strip().upper()
        fac = str(raw_f or "").strip().upper()
        if side == "2":
            return False
        parsed.append((side, fac))

    bs = (bag_side or "").strip().lower()
    if bs == "crossbody":
        return True
    want_anat = ""
    if bs.startswith("left_"):
        want_anat = "left"
    elif bs.startswith("right_"):
        want_anat = "right"

    for side, fac in parsed:
        if side not in ("L", "R") or fac not in ("F", "B"):
            continue
        if not want_anat:
            want_anat = ("left" if side == "R" else "right") if fac == "F" else ("left" if side == "L" else "right")
            continue
        expected_viewer = ("R" if want_anat == "left" else "L") if fac == "F" else ("L" if want_anat == "left" else "R")
        if side != expected_viewer:
            return False
    return True


def _check_turn(
    frames: list[Image.Image],
    step: float,
    ask: Callable[..., Any],
    has_bag: bool = False,
    bag_side: str = "",
    ref_frame: Image.Image | None = None,
) -> tuple[bool, list[list[float]], list[str]]:
    bs = (bag_side or "").strip().lower()
    use_ref = bool(has_bag and ref_frame is not None and bs not in _CONCRETE_BAG_STYLES)
    sheet_frames = [ref_frame, *frames] if use_ref and ref_frame is not None else list(frames)
    n_sheet = len(sheet_frames)
    bag_note = ""
    json_spec = f'{{"facing": [exactly {n_sheet} codes]}}'
    if has_bag:
        bag_note = (
            " Also report `bag_img_side` for EVERY frame strictly in VIEWER IMAGE coordinates (do NOT mentally mirror to the person's left/right!): "
            "L = bag is on the LEFT half of the image (left of the person's torso center); "
            "R = bag is on the RIGHT half of the image (right of the person's torso center); "
            "C = bag is directly centered in front of or behind the torso; "
            "N = no bag visible / occluded; "
            "2 = two/duplicated bags visible in the same frame."
        )
        json_spec = f'{{"facing": [exactly {n_sheet} codes], "bag_img_side": [exactly {n_sheet} codes of L|R|C|N|2]}}'
    ref_note = " Note: #0 is the reference starting front image, followed by the consecutive video frames." if use_ref else ""
    prompt = (
        f"The picture is a contact sheet of {n_sheet} frames of one person, numbered #0 to #{n_sheet - 1} "
        f"(left to right, then top to bottom).{ref_note} For EVERY frame say where the person's NOSE points as seen in the image. Codes: "
        "F = to the camera; FL = three-quarter front, nose towards the LEFT edge of the image; L = exact profile, nose to the LEFT edge; "
        "BL = mostly back, a little of the left-pointing face visible; B = back of the head, no face; BR = mostly back, a little of the "
        "right-pointing face visible; R = exact profile, nose to the RIGHT edge; FR = three-quarter front, nose towards the RIGHT edge. "
        f"Judge each frame on its own; do not assume a pattern.{bag_note} Return JSON only: {json_spec}"
    )
    try:
        data, _, _ = ask([imaging_part(_sheet(sheet_frames)), prompt], fast=True, json_mode=True)
        raw_facing = data.get("facing") if isinstance(data, dict) else None
        all_facing = [str(x).strip().upper() for x in raw_facing] if isinstance(raw_facing, list) else []
        facing_list = all_facing[1:] if (use_ref and len(all_facing) == len(frames) + 1) else all_facing
        ok, path = read_turn(facing_list, step)
        bag_ok = True
        if has_bag and isinstance(data, dict):
            raw_sides = data.get("bag_img_side")
            if isinstance(raw_sides, list) and raw_sides:
                override = ["F", *facing_list] if (use_ref and len(raw_sides) == len(facing_list) + 1) else facing_list
                if any(str(x or "").strip() == "2" for x in raw_sides):
                    bag_ok = False
                elif len(raw_sides) == len(override):
                    bag_ok = check_bag_side_sequence(raw_sides, facing_override=override, bag_side=bs)
                else:
                    logger.warning(
                        "turn check bag_img_side length mismatch (%d vs %d); skipping positional pairing",
                        len(raw_sides),
                        len(override),
                    )
            if not bag_ok:
                ok = False
                path = []
        logger.info("turn check ok=%s bag_ok=%s facing=%s", ok, bag_ok, facing_list)
        return ok, path, facing_list
    except Exception as exc:
        logger.warning("turn check failed: %s", str(exc)[:160])
        return False, [], []


def _check_bag_consistency(
    frames: list[Image.Image],
    bag_side: str,
    ask: Callable[..., Any],
    ref_frame: Image.Image | None = None,
) -> bool:
    """Check up to 6 evenly sampled frames (plus optional ref_frame #0) using deterministic viewer-side codes."""
    bs = (bag_side or "").strip().lower()
    if not frames or bs == "crossbody":
        return True
    if len(frames) <= 6:
        video_sampled = list(frames)
    else:
        idxs = sorted({round(i * (len(frames) - 1) / 5) for i in range(6)})
        video_sampled = [frames[i] for i in idxs]
    sampled = [ref_frame, *video_sampled] if ref_frame is not None else video_sampled
    n_s = len(sampled)
    ref_note = " #0 is the reference starting front still; #1 onward are evenly sampled frames from the video." if ref_frame is not None else ""
    prompt = (
        f"This contact sheet shows {n_s} frames of one person (#0 to #{n_s - 1}, left to right, top to bottom).{ref_note} "
        "For EVERY frame, report strictly what you see WITHOUT mentally mirroring left/right:\n"
        "- bag_img_side: L = bag is on the VIEWER'S LEFT half of the image (left of the person's torso center); "
        "R = bag is on the VIEWER'S RIGHT half of the image (right of the person's torso center); "
        "C = bag is directly centered over the torso; N = no bag visible or occluded; 2 = two/duplicated bags visible.\n"
        "- facing: F = clearly facing toward camera (front); B = clearly facing away from camera (back of head); "
        "S = side profile or angled turn where front/back is ambiguous.\n"
        f'Return JSON only: {{"frames": [exactly {n_s} objects of {{"bag_img_side": "L|R|C|N|2", "facing": "F|B|S"}}]}}'
    )
    try:
        data, _, _ = ask([imaging_part(_sheet(sampled, cols=min(4, n_s))), prompt], fast=True, json_mode=True)
        rows = data.get("frames") if isinstance(data, dict) else None
        if not isinstance(rows, list) or not rows:
            return True
        ok = check_bag_side_sequence(rows, facing_override=["F"] if ref_frame is not None else None, bag_side=bs)
        if not ok:
            logger.info("bag consistency check FAILED expected=%s rows=%s", bs, rows)
        return ok
    except Exception as exc:
        logger.warning("bag consistency check skipped on error: %s", str(exc)[:160])
        return True


def imaging_part(img: Image.Image) -> Any:
    from google.genai import types

    return types.Part.from_bytes(data=imaging.to_jpeg(img, 90), mime_type="image/jpeg")


def make_clip(
    rgba: Image.Image,
    box: list[float],
    kind: str,
    cut_off: bool,
    ask: Callable[..., Any],
    verify: Callable[[Image.Image, str], bool] | None = None,
    has_bag: bool = False,
    bag_side: str = "",
) -> dict[str, Any]:
    """One finished clip plus what the player needs to know about it."""
    t0 = time.monotonic()
    concrete_bag = bag_side if bag_side in _CONCRETE_BAG_STYLES else ""
    key_name = pick_key([rgba])
    frame, placed = start_frame(rgba, box, key_name, cut_off)
    raw = _generate(frame, kind, key_name, bag_side=concrete_bag)
    t1 = time.monotonic()
    step = 0.25 if kind == "turn" else 0.5
    video, frames = _finish(raw, kind, round(1 / step))
    t2 = time.monotonic()
    path: list[list[float]] = []
    facing: list[str] = []
    ok = True
    if kind == "turn":
        ok, path, facing = _check_turn(frames, step, ask, has_bag=bool(has_bag), bag_side=concrete_bag, ref_frame=frame)
    elif has_bag and concrete_bag != "crossbody":
        if not _check_bag_consistency(frames, concrete_bag, ask, ref_frame=frame):
            ok = False
    rear_idx = len(frames) // 2
    if facing:
        back_idxs = [i for i, code in enumerate(facing) if code == "B" and i < len(frames)]
        if back_idxs:
            rear_idx = back_idxs[len(back_idxs) // 2]
    dressed = True if kind != "turn" or not verify or not ok or not frames else verify(frames[rear_idx], "180")
    logger.info(
        "clip %s key=%s gen=%.1fs encode=%.1fs check=%.1fs ok=%s dressed=%s has_bag=%s bag_side=%s",
        kind,
        key_name,
        t1 - t0,
        t2 - t1,
        time.monotonic() - t2,
        ok,
        dressed,
        bool(has_bag),
        concrete_bag,
    )
    return {
        "video": video,
        "meta": {
            "kind": kind,
            "key": _key_rgb(frames),
            "key_name": key_name,
            "box": [round(v, 5) for v in placed],
            "ratio": round(frame.width / frame.height, 5),
            "ok": bool(ok),
            "dressed": bool(dressed),
            "path": path,
            "gen_s": round(t1 - t0, 1),
            "total_s": round(time.monotonic() - t0, 1),
        },
    }


# ---------------------------------------------------------------- results kept between requests (+ optional GCS)


class _GcsStore:
    """Tiny dependency-free GCS JSON API client (uses httpx + existing Google Auth credentials)."""

    def __init__(self, bucket: str, prefix: str = "looks/") -> None:
        self.bucket = bucket.removeprefix("gs://").strip("/")
        self.prefix = prefix
        self._lock = threading.Lock()
        self._creds: Any = None
        self._http = httpx.Client(timeout=httpx.Timeout(30.0, connect=8.0), limits=httpx.Limits(max_connections=16))

    def _headers(self) -> dict[str, str]:
        with self._lock:
            creds = self._creds
            if creds is None:
                creds = get_credentials()
                if creds is None:
                    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/devstorage.read_write"])
                self._creds = creds
            if not creds.valid:
                creds.refresh(google.auth.transport.requests.Request())
            return {"Authorization": f"Bearer {creds.token}"}

    def get(self, name: str) -> bytes | None:
        obj = quote(f"{self.prefix}{name}", safe="")
        url = f"https://storage.googleapis.com/storage/v1/b/{self.bucket}/o/{obj}?alt=media"
        try:
            r = self._http.get(url, headers=self._headers())
            if r.status_code == 200:
                return r.content
            if r.status_code != 404:
                logger.warning("GCS get %s -> %d", name, r.status_code)
        except Exception as exc:
            logger.warning("GCS get %s error: %s", name, str(exc)[:160])
        return None

    def put(self, name: str, data: bytes, content_type: str = "application/octet-stream") -> bool:
        obj = quote(f"{self.prefix}{name}", safe="")
        url = f"https://storage.googleapis.com/upload/storage/v1/b/{self.bucket}/o?uploadType=media&name={obj}"
        try:
            r = self._http.post(url, content=data, headers={**self._headers(), "Content-Type": content_type})
            if r.status_code in (200, 201):
                return True
            logger.warning("GCS put %s -> %d %s", name, r.status_code, r.text[:160])
        except Exception as exc:
            logger.warning("GCS put %s error: %s", name, str(exc)[:160])
        return False

    def list_keys(self) -> list[str]:
        keys: list[str] = []
        token = ""
        while True:
            params = {"prefix": self.prefix, "fields": "nextPageToken,items(name)", "maxResults": "1000"}
            if token:
                params["pageToken"] = token
            url = f"https://storage.googleapis.com/storage/v1/b/{self.bucket}/o"
            r = self._http.get(url, params=params, headers=self._headers())
            if r.status_code != 200:
                logger.warning("GCS list -> %d %s", r.status_code, r.text[:160])
                break
            data = r.json()
            for item in data.get("items", []):
                name = str(item.get("name", ""))
                if name.startswith(self.prefix) and name.endswith(".json"):
                    keys.append(name[len(self.prefix) : -5])
            token = data.get("nextPageToken", "")
            if not token:
                break
        return keys


class ResultCache:
    """Finished work by content hash. Identical requests in flight share one job.

    Only looks built purely from the bundled models and garments are written to disk (and GCS if configured);
    anything containing a customer's own photo stays in memory and disappears with the process.
    """

    def __init__(self, folder: Path, bucket: str = "", max_bytes: int = 2_000_000_000) -> None:
        self._folder = folder
        self._gcs = _GcsStore(bucket) if bucket else None
        self._max = max_bytes
        self._size = 0
        self._mem: OrderedDict[str, tuple[bytes, dict[str, Any]]] = OrderedDict()
        self._busy: dict[str, Future] = {}
        self._lock = threading.Lock()
        self._disk_locks: dict[str, threading.Lock] = {}
        self._upload_locks: dict[str, threading.Lock] = {}
        self._key_seq: dict[str, int] = {}
        self._key_inflight: dict[str, int] = {}
        self._upload_pool = ThreadPoolExecutor(4, thread_name_prefix="gcs-up") if self._gcs else None
        self._remote_keys: set[str] | None = None  # populated after initial hydrate listing

    def hydrate_async(self) -> None:
        """Warm local disk from GCS in the background on Cloud Run startup so pre-rendered clips serve in <1s."""
        if not self._gcs:
            return
        threading.Thread(target=self._hydrate, daemon=True, name="gcs-hydrate").start()

    def _hydrate(self) -> None:
        assert self._gcs is not None
        t0 = time.monotonic()
        try:
            keys = self._gcs.list_keys()
        except Exception as exc:
            logger.warning("GCS hydrate list failed: %s", str(exc)[:180])
            return
        with self._lock:
            self._remote_keys = set(keys)
        self._folder.mkdir(parents=True, exist_ok=True)
        missing = [k for k in keys if not ((self._folder / f"{k}.bin").is_file() and (self._folder / f"{k}.json").is_file())]
        if not missing:
            logger.info("GCS cache already warm (%d entries)", len(keys))
            return

        def pull(k: str) -> bool:
            assert self._gcs is not None
            with self._lock:
                if k in self._mem:
                    return False
                dlock = self._disk_locks.setdefault(k, threading.Lock())
                seq_before = self._key_seq.get(k, 0)
                self._key_inflight[k] = self._key_inflight.get(k, 0) + 1
            try:
                meta_b = self._gcs.get(f"{k}.json")
                if meta_b is None:
                    return False
                body_b = self._gcs.get(f"{k}.bin")
                if body_b is None:
                    return False
                with dlock:
                    with self._lock:
                        if k in self._mem or self._key_seq.get(k, 0) != seq_before:
                            return False
                    self._write_disk(k, body_b, meta_b)
                return True
            finally:
                self._release_key_ref(k)

        ok = 0
        with ThreadPoolExecutor(10, thread_name_prefix="gcs-dl") as pool:
            for done in pool.map(pull, missing):
                if done:
                    ok += 1
        logger.info("GCS cache hydrated %d/%d entries in %.1fs (total=%d)", ok, len(missing), time.monotonic() - t0, len(keys))

    def _write_disk(self, key: str, body: bytes, meta_bytes: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        tmp = self._folder / f"{key}.{threading.get_ident()}.tmp"
        tmp.write_bytes(body)
        tmp.replace(self._folder / f"{key}.bin")
        mtmp = self._folder / f"{key}.{threading.get_ident()}.json.tmp"
        mtmp.write_bytes(meta_bytes)
        mtmp.replace(self._folder / f"{key}.json")

    def _remember_locked(self, key: str, hit: tuple[bytes, dict[str, Any]]) -> None:
        old = self._mem.pop(key, None)
        self._size += len(hit[0]) - (len(old[0]) if old else 0)
        self._mem[key] = hit
        while self._size > self._max and len(self._mem) > 1:
            _, dropped = self._mem.popitem(last=False)
            self._size -= len(dropped[0])

    def get(self, key: str) -> tuple[bytes, dict[str, Any]] | None:
        with self._lock:
            hit = self._mem.get(key)
            if hit:
                self._mem.move_to_end(key)
                return hit
            remote_keys = self._remote_keys
            dlock = self._disk_locks.setdefault(key, threading.Lock())
            seq_before = self._key_seq.get(key, 0)
            self._key_inflight[key] = self._key_inflight.get(key, 0) + 1
        try:
            meta_file, body_file = self._folder / f"{key}.json", self._folder / f"{key}.bin"
            disk_hit: tuple[bytes, dict[str, Any]] | None = None
            with dlock:
                try:
                    disk_hit = (body_file.read_bytes(), json.loads(meta_file.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    disk_hit = None
            if disk_hit is not None:
                with self._lock:
                    cur = self._mem.get(key)
                    if cur is not None:
                        self._mem.move_to_end(key)
                        return cur
                    if self._key_seq.get(key, 0) == seq_before:
                        self._remember_locked(key, disk_hit)
                return disk_hit
            if self._gcs and (remote_keys is None or key in remote_keys):
                meta_b = self._gcs.get(f"{key}.json")
                if meta_b is not None:
                    body_b = self._gcs.get(f"{key}.bin")
                    if body_b is not None:
                        try:
                            meta = json.loads(meta_b.decode("utf-8"))
                        except ValueError:
                            return None
                        hit = (body_b, meta)
                        with dlock:
                            with self._lock:
                                cur = self._mem.get(key)
                                if cur is not None:
                                    self._mem.move_to_end(key)
                                    return cur
                                if self._key_seq.get(key, 0) != seq_before:
                                    return None
                            self._write_disk(key, body_b, meta_b)
                            with self._lock:
                                cur = self._mem.get(key)
                                if cur is not None:
                                    self._mem.move_to_end(key)
                                    return cur
                                if self._key_seq.get(key, 0) != seq_before:
                                    return None
                                self._remember_locked(key, hit)
                        return hit
            return None
        finally:
            self._release_key_ref(key)

    def _release_key_ref(self, key: str) -> None:
        with self._lock:
            left = self._key_inflight.get(key, 1) - 1
            if left <= 0:
                self._key_inflight.pop(key, None)
                self._key_seq.pop(key, None)
                self._disk_locks.pop(key, None)
                self._upload_locks.pop(key, None)
            else:
                self._key_inflight[key] = left

    def put(self, key: str, body: bytes, meta: dict[str, Any], public: bool, sync_remote: bool = False) -> None:
        meta_bytes = json.dumps(meta, ensure_ascii=False).encode("utf-8") if public else b""
        with self._lock:
            old = self._mem.pop(key, None)
            self._size += len(body) - (len(old[0]) if old else 0)
            self._mem[key] = (body, meta)
            while self._size > self._max and len(self._mem) > 1:
                _, dropped = self._mem.popitem(last=False)
                self._size -= len(dropped[0])
            if not public:
                return
            dlock = self._disk_locks.setdefault(key, threading.Lock())
            ulock = self._upload_locks.setdefault(key, threading.Lock())
            seq = self._key_seq.get(key, 0) + 1
            self._key_seq[key] = seq
            refs = 2 if self._gcs else 1
            self._key_inflight[key] = self._key_inflight.get(key, 0) + refs

        try:
            with dlock:
                with self._lock:
                    stale = seq < self._key_seq.get(key, 0)
                if not stale:
                    self._write_disk(key, body, meta_bytes)
        finally:
            self._release_key_ref(key)

        if self._gcs:
            def upload(expected_seq: int = seq) -> None:
                assert self._gcs is not None
                try:
                    with ulock:
                        with self._lock:
                            if expected_seq < self._key_seq.get(key, 0):
                                return
                        if not self._gcs.put(f"{key}.bin", body):
                            return
                        with self._lock:
                            if expected_seq < self._key_seq.get(key, 0):
                                return
                        if self._gcs.put(f"{key}.json", meta_bytes, "application/json"):
                            with self._lock:
                                if self._remote_keys is not None:
                                    self._remote_keys.add(key)
                finally:
                    self._release_key_ref(key)

            if sync_remote or not self._upload_pool:
                upload()
            else:
                self._upload_pool.submit(upload)

    def _remember(self, key: str, hit: tuple[bytes, dict[str, Any]]) -> None:
        with self._lock:
            old = self._mem.pop(key, None)
            self._size += len(hit[0]) - (len(old[0]) if old else 0)
            self._mem[key] = hit
            while self._size > self._max and len(self._mem) > 1:
                _, dropped = self._mem.popitem(last=False)
                self._size -= len(dropped[0])

    def once(self, key: str, work: Callable[[], Any]) -> Any:
        """Run `work` once per key at a time; everybody asking meanwhile gets the same result."""
        with self._lock:
            job = self._busy.get(key)
            mine = job is None
            if mine:
                job = self._busy[key] = Future()
        if not mine:
            return job.result(timeout=300)
        try:
            result = work()
        except BaseException as exc:
            job.set_exception(exc)
            raise
        else:
            job.set_result(result)
            return result
        finally:
            with self._lock:
                self._busy.pop(key, None)


class Visits:
    """Remembers which outfit change each open page is on, so abandoned ones are not filmed."""

    def __init__(self) -> None:
        self._latest: OrderedDict[str, int] = OrderedDict()
        self._lock = threading.Lock()

    def note(self, visit: str, turn: int) -> None:
        with self._lock:
            self._latest[visit] = max(turn, self._latest.pop(visit, 0))
            while len(self._latest) > 2000:
                self._latest.popitem(last=False)

    def current(self, visit: str, turn: int) -> bool:
        with self._lock:
            return self._latest.get(visit, 0) <= turn


visits = Visits()
cache = ResultCache(BASE_DIR / ".cache" / "looks", bucket=MOTION_CACHE_BUCKET)


def digest(*parts: Any) -> str:
    h = hashlib.sha256(VERSION.encode())
    for p in parts:
        raw = p if isinstance(p, bytes) else json.dumps(p, sort_keys=True, ensure_ascii=False).encode()
        h.update(len(raw).to_bytes(8, "big"))
        h.update(raw)
    return h.hexdigest()[:40]
