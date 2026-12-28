"""Image validation, resizing and fast high-resolution background removal."""

from __future__ import annotations

import base64
import io
import multiprocessing
import os
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import onnxruntime as ort
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import distance_transform_edt
from rembg import new_session, remove

Image.MAX_IMAGE_PIXELS = 40_000_000

# Background removal runs in its own low-priority process. In-process it stalled the event loop for
# seconds under load, which delayed new voice connections.
_pool: ProcessPoolExecutor | None = None
_pool_lock = threading.Lock()
_session = None  # only ever set inside the worker process


def _init_worker() -> None:
    global _session
    try:
        os.nice(10)
    except OSError:
        pass
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) - 1))
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    _session = new_session("isnet-general-use", sess_opts=opts)


def _worker_alpha(size: tuple[int, int], rgb: bytes) -> bytes:
    with remove(Image.frombytes("RGB", size, rgb), session=_session) as out:
        return out.getchannel("A").tobytes()


def _get_pool() -> ProcessPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"), initializer=_init_worker)
        return _pool


def _infer_alpha(img: Image.Image) -> Image.Image:
    global _pool
    rgb = img.convert("RGB")
    for attempt in (1, 2):
        pool = _get_pool()
        try:
            raw = pool.submit(_worker_alpha, rgb.size, rgb.tobytes()).result(timeout=90)
            return Image.frombytes("L", rgb.size, raw)
        except BrokenProcessPool:  # the worker died (e.g. out of memory): start a fresh one once
            with _pool_lock:
                if _pool is pool:
                    _pool = None
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")


def warm_up() -> None:
    _infer_alpha(Image.new("RGB", (64, 64), "white"))


def open_rgb(raw: bytes, max_dim: int = 1800) -> Image.Image:
    """Decode untrusted bytes, apply EXIF rotation, flatten transparency, drop metadata."""
    with Image.open(io.BytesIO(raw)) as probe:
        if probe.format not in {"JPEG", "PNG", "WEBP", "GIF", "AVIF", "MPO"}:
            raise ValueError("unsupported image format")
        img = ImageOps.exif_transpose(probe)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            flat = Image.new("RGB", rgba.size, "white")
            flat.paste(rgba, mask=rgba.getchannel("A"))
            img = flat
        img = img.convert("RGB")
    img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    return img


def to_jpeg(img: Image.Image, quality: int = 94) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def to_webp(img: Image.Image, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=quality, method=4)
    return buf.getvalue()


def data_url(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def clean_edge(rgba: Image.Image) -> Image.Image:
    """Soft edge pixels still carry the grey studio wall; give them the colour of the nearest solid pixel instead."""
    px = np.array(rgba)
    alpha = px[..., 3]
    solid = alpha >= 246
    if not solid.any():
        return rgba
    edge = (alpha > 0) & ~solid
    rows, cols = distance_transform_edt(~solid, return_distances=False, return_indices=True)
    px[edge, :3] = px[rows[edge], cols[edge], :3]
    return Image.fromarray(px, "RGBA")


def cut_out(img: Image.Image, trim: bool) -> tuple[Image.Image, list[float]]:
    """Crisp high-resolution background removal: infers alpha at <=1024px and LANCZOS-upscales the mask."""
    proxy = img
    if max(img.size) > 1024:
        proxy = img.copy()
        proxy.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    alpha = _infer_alpha(proxy)
    if alpha.size != img.size:
        alpha = alpha.resize(img.size, Image.Resampling.LANCZOS)
    rgba = img.convert("RGBA")
    rgba.putalpha(alpha)
    rgba = clean_edge(rgba)
    solid = rgba.getchannel("A").point(lambda a: 255 if a > 40 else 0)
    box = solid.getbbox() or (0, 0, rgba.width, rgba.height)
    rel = [box[0] / rgba.width, box[1] / rgba.height, box[2] / rgba.width, box[3] / rgba.height]
    if trim:
        rgba = rgba.crop(box)
    return rgba, [round(v, 4) for v in rel]
