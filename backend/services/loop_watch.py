"""Logs what every thread is doing whenever the event loop stalls, so slow connections can be explained."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading
import time
import traceback

logger = logging.getLogger("atelier.loop")
STALL_S = 0.7


async def watch_loop() -> None:
    loop_thread = threading.get_ident()
    beat = [time.monotonic()]

    def observe() -> None:
        while True:
            time.sleep(0.1)
            lag = time.monotonic() - beat[0]
            if lag < STALL_S:
                continue
            woke_late = time.monotonic()
            frames = sys._current_frames()
            where = []
            for ident, frame in frames.items():
                if ident == threading.get_ident():
                    continue
                stack = traceback.extract_stack(frame)[-4:]
                text = "<".join(f"{f.name}@{os.path.basename(f.filename)}:{f.lineno}" for f in reversed(stack))
                if ident == loop_thread:
                    where.insert(0, f"LOOP {text}")
                elif stack[-1].name not in ("wait", "_worker", "get"):
                    where.append(text)
            logger.warning("loop stalled %.1fs (dump took %.1fs): %s", lag, time.monotonic() - woke_late, " | ".join(where)[:1800])
            time.sleep(1.0)

    threading.Thread(target=observe, daemon=True, name="loop-watch").start()
    while True:
        beat[0] = time.monotonic()
        await asyncio.sleep(0.05)
