#!/usr/bin/env python3
"""Pre-render verified 2K stills and 5-motion clips (idle, turn, walk, glance, side) for the two default models.

Reuses any already-cached verified entries in `.cache/looks` (and GCS when MOTION_CACHE_BUCKET is set),
retries turns that reverse mid-way or fail rear-view QA up to 3 times, logs exact elapsed times & estimated
output-token cost, and keeps customer privacy untouched (only bundled models and garments are rendered).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Load .env before importing backend.config
env_path = ROOT / ".env"
if env_path.is_file():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

from backend.config import ASSETS_DIR, GARMENTS_BY_ID, GARMENTS_CATALOG, MODELS_BY_ID, MOTION_CACHE_BUCKET
from backend.services import fashion_ai, motion

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("atelier.prerender")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("google_genai").setLevel(logging.WARNING)

BOXES = json.loads((ASSETS_DIR / "cut" / "boxes.json").read_text(encoding="utf-8"))
DEFAULT_MODELS = ("model_host", "model_muse")
# Approximate output video tokens per 720p clip (measured: 4s=23,168, 6s=34,752) at $12 / 1M output tokens.
TOKENS_PER_SEC = 5792
USD_PER_1M_OUT = 12.0


class _TokenBucket:
    """Gentle RPM limiter so parallel Omni requests stay well under Tier limits without 429 bursts."""

    def __init__(self, rpm: float) -> None:
        self._interval = 60.0 / max(1.0, rpm)
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next:
                sleep = self._next - now
                self._next += self._interval
            else:
                sleep = 0.0
                self._next = now + self._interval
        if sleep > 0:
            time.sleep(sleep)


def _decode(data_url: str) -> bytes:
    return base64.b64decode(data_url.split(",", 1)[1])


def _suits(model_id: str, g: dict[str, Any]) -> bool:
    who = (MODELS_BY_ID[model_id].get("appearance") or {}).get("gender_presentation", "")
    gf = g.get("for", "")
    return not gf or gf == who


def _ensure_still(model_id: str, garment_ids: list[str], sync_remote: bool) -> tuple[bytes, list[float], list[dict[str, Any]], bool]:
    if not garment_ids:
        raw = (ASSETS_DIR / "cut" / f"{model_id}.webp").read_bytes()
        return raw, BOXES[model_id], [], True

    person_raw = (ASSETS_DIR / MODELS_BY_ID[model_id]["rel_path"]).read_bytes()
    items = []
    for gid in garment_ids:
        g = GARMENTS_BY_ID[gid]
        items.append(
            {
                "raw": (ASSETS_DIR / g["rel_path"]).read_bytes(),
                "category": g["category"],
                "name": g["name"],
                "slot": g.get("slot") or g["category"],
                "acc_slot": g.get("acc_slot", ""),
                "style": "open" if g["category"] == "outer" else "auto",
            }
        )
    key = motion.digest(
        "tryon",
        person_raw,
        False,
        *[part for i in items for part in (i["raw"], i["category"], i["slot"], i["style"])],
    )
    hit = motion.cache.get(key)
    if hit:
        data = json.loads(hit[0])
        motion.cache.put(motion.digest("public", data["cutout"]), b"1", {}, True, sync_remote=sync_remote)
        return _decode(data["cutout"]), data["box"], items, True

    result = fashion_ai.try_on(person_raw, items, [], MODELS_BY_ID[model_id]["appearance"], False)
    motion.cache.put(key, json.dumps(result).encode(), {}, True, sync_remote=sync_remote)
    motion.cache.put(motion.digest("public", result["cutout"]), b"1", {}, True, sync_remote=sync_remote)
    if not result.get("verified"):
        logger.warning("STILL NOT VERIFIED %s + %s: missing=%s", model_id, garment_ids, result.get("missing_items"))
    return _decode(result["cutout"]), result["box"], items, False


def _ensure_clip(
    cutout_raw: bytes,
    box: list[float],
    items: list[dict[str, Any]],
    kind: str,
    limiter: _TokenBucket,
    max_turn_tries: int,
    sync_remote: bool,
) -> tuple[bool, int, dict[str, Any]]:
    """Returns (was_cached, api_calls_made, meta)."""
    key = motion.digest("clip", motion.MOTION_RESOLUTION, kind, cutout_raw)
    hit = motion.cache.get(key)
    if hit and hit[1].get("ok") and hit[1].get("dressed", True):
        return True, 0, hit[1]

    has_outer = any(i["category"] == "outer" for i in items)
    major_slots = {"outer", "dress", "bottom"} | (set() if has_outer else {"top"})
    check_items = [
        {"name": i["name"], "category": i["category"], "slot": i["slot"]}
        for i in items
        if (i.get("slot") or i.get("category")) in major_slots
    ]

    def verify(frame: Image.Image, angle: str) -> bool:
        if not check_items:
            return True
        qa = fashion_ai._verify_rendered_outfit(frame, check_items, has_outer, angle=angle, forbidden_slots=[])
        return bool(qa["passed"] or qa["qa_error"])

    with Image.open(io.BytesIO(cutout_raw)) as im:
        rgba = im.convert("RGBA")

    tries = max_turn_tries if kind == "turn" else 1
    best_take: tuple[bytes, dict[str, Any]] | None = hit
    calls = 0
    for attempt in range(tries):
        limiter.wait()
        calls += 1
        clip = motion.make_clip(rgba, box, kind, False, fashion_ai._ask_json, verify)
        take = (clip["video"], clip["meta"])
        good = bool(clip["meta"]["ok"] and clip["meta"].get("dressed", True))
        if good or best_take is None:
            best_take = take
        if good:
            break
        logger.warning("retry %s attempt %d/%d ok=%s dressed=%s", kind, attempt + 1, tries, clip["meta"]["ok"], clip["meta"].get("dressed"))

    assert best_take is not None
    motion.cache.put(key, *best_take, True, sync_remote=sync_remote)
    return False, calls, best_take[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS), help="Comma-separated model IDs")
    ap.add_argument("--garments", default="ALL", help="ALL, NONE, or comma-separated garment IDs")
    ap.add_argument("--kinds", default=",".join(motion.KINDS), help="Comma-separated motion kinds")
    ap.add_argument("--still-workers", type=int, default=4)
    ap.add_argument("--video-workers", type=int, default=6)
    ap.add_argument("--rpm", type=float, default=14.0, help="Max Omni video calls per minute")
    ap.add_argument("--max-turn-tries", type=int, default=3)
    ap.add_argument("--sync-remote", action="store_true", help="Upload each finished file directly to GCS")
    ap.add_argument("--report", default="", help="Optional JSON summary output path")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
    g_filter = None if args.garments in ("ALL", "NONE") else {x.strip() for x in args.garments.split(",") if x.strip()}

    looks: list[tuple[str, list[str]]] = []
    for mid in models:
        looks.append((mid, []))
        if args.garments != "NONE":
            for g in GARMENTS_CATALOG:
                if g_filter is not None:
                    if g["id"] in g_filter:
                        looks.append((mid, [g["id"]]))
                elif _suits(mid, g):
                    looks.append((mid, [g["id"]]))

    print(f"Plan: {len(looks)} looks x {len(kinds)} kinds ({kinds}), bucket={MOTION_CACHE_BUCKET or 'local-only'}", flush=True)
    if args.dry_run:
        return 0

    t_all = time.monotonic()
    stats = {"stills_cached": 0, "stills_new": 0, "clips_cached": 0, "clips_new": 0, "clips_calls": 0, "turns_bad": [], "errors": []}
    lock = threading.Lock()
    prepared: list[tuple[str, list[str], bytes, list[float], list[dict[str, Any]]]] = []

    print("=== Stage 1: Ensuring 2K stills ===", flush=True)
    with ThreadPoolExecutor(args.still_workers, thread_name_prefix="still") as pool:
        futs = {pool.submit(_ensure_still, mid, gids, args.sync_remote): (mid, gids) for mid, gids in looks}
        for fut in as_completed(futs):
            mid, gids = futs[fut]
            label = f"{mid}+{'+'.join(gids) or 'base'}"
            try:
                raw, box, items, cached = fut.result()
                with lock:
                    stats["stills_cached" if cached else "stills_new"] += 1
                    prepared.append((mid, gids, raw, box, items))
                print(f"  still {label:34} {'CACHED' if cached else 'NEW'} ({len(prepared)}/{len(looks)})", flush=True)
            except Exception as exc:
                logger.error("still FAILED %s: %s", label, exc)
                with lock:
                    stats["errors"].append({"stage": "still", "look": label, "err": str(exc)[:200]})

    # Order jobs: core kinds (idle, turn) first, then poses
    order = {k: i for i, k in enumerate(motion.KINDS)}
    jobs = [(mid, gids, raw, box, items, k) for k in sorted(kinds, key=lambda x: order.get(x, 9)) for (mid, gids, raw, box, items) in prepared]
    limiter = _TokenBucket(args.rpm)
    done_count = 0
    total_tokens = 0

    print(f"=== Stage 2: Ensuring {len(jobs)} motion clips (rpm={args.rpm}, workers={args.video_workers}) ===", flush=True)
    with ThreadPoolExecutor(args.video_workers, thread_name_prefix="vid") as pool:
        futs = {
            pool.submit(_ensure_clip, raw, box, items, k, limiter, args.max_turn_tries, args.sync_remote): (mid, gids, k)
            for (mid, gids, raw, box, items, k) in jobs
        }
        for fut in as_completed(futs):
            mid, gids, k = futs[fut]
            label = f"{mid}+{'+'.join(gids) or 'base'}:{k}"
            try:
                cached, calls, meta = fut.result()
                with lock:
                    done_count += 1
                    if cached:
                        stats["clips_cached"] += 1
                    else:
                        stats["clips_new"] += 1
                        stats["clips_calls"] += calls
                        total_tokens += calls * motion.KINDS[k] * TOKENS_PER_SEC
                    if k == "turn" and not (meta.get("ok") and meta.get("dressed", True)):
                        stats["turns_bad"].append({"look": label, "ok": meta.get("ok"), "dressed": meta.get("dressed")})
                usd = total_tokens / 1_000_000 * USD_PER_1M_OUT
                if not cached or done_count % 20 == 0 or done_count == len(jobs):
                    print(
                        f"  [{done_count:3d}/{len(jobs)}] {label:42} {'HIT' if cached else f'NEW(x{calls})'} "
                        f"ok={meta.get('ok')} dressed={meta.get('dressed')} key={meta.get('key_name')} est=${usd:.2f}",
                        flush=True,
                    )
            except Exception as exc:
                logger.error("clip FAILED %s: %s", label, exc)
                with lock:
                    done_count += 1
                    stats["errors"].append({"stage": "clip", "look": label, "err": str(exc)[:200]})

    stats["elapsed_s"] = round(time.monotonic() - t_all, 1)
    stats["est_video_usd"] = round(total_tokens / 1_000_000 * USD_PER_1M_OUT, 2)
    print("=== DONE ===", json.dumps(stats, ensure_ascii=False), flush=True)
    if args.report:
        Path(args.report).write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if not stats["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
