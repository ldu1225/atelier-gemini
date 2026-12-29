"""Logs what every thread is doing whenever the event loop stalls, so slow connections can be explained."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading
import time
from types import FrameType

logger = logging.getLogger("atelier.loop")
STALL_S = 2.0 if os.environ.get("K_SERVICE") else 0.7


def _top_frames(frame: FrameType | None, limit: int = 4) -> list[tuple[str, str, int]]:
    out: list[tuple[str, str, int]] = []
    cur = frame
    while cur is not None and len(out) < limit:
        code = cur.f_code
        out.append((code.co_name, os.path.basename(code.co_filename), cur.f_lineno))
        cur = cur.f_back
    return out


async def watch_loop() -> None:
    loop_thread = threading.get_ident()
    beat = [time.monotonic()]
    stop = threading.Event()

    def observe() -> None:
        while not stop.wait(0.1):
            lag = time.monotonic() - beat[0]
            if lag < STALL_S:
                continue
            woke_late = time.monotonic()
            frames = sys._current_frames()
            me = threading.get_ident()
            where = []
            for ident, frame in frames.items():
                if ident == me:
                    continue
                stack = _top_frames(frame, 4)
                if not stack:
                    continue
                text = "<".join(f"{name}@{fname}:{lineno}" for name, fname, lineno in stack)
                if ident == loop_thread:
                    where.insert(0, f"LOOP {text}")
                elif stack[0][0] not in ("wait", "_worker", "get"):
                    where.append(text)
            del frames
            logger.warning("loop stalled %.1fs (dump took %.1fs): %s", lag, time.monotonic() - woke_late, " | ".join(where)[:1800])
            if stop.wait(1.0):
                break

    threading.Thread(target=observe, daemon=True, name="loop-watch").start()
    try:
        while True:
            beat[0] = time.monotonic()
            await asyncio.sleep(0.05)
    finally:
        stop.set()
