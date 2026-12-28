#!/usr/bin/env python3
"""Create missing sample garments and transparent cutouts for every sample image.

Run from the project root: .venv/bin/python -m scripts.generate_assets
"""

import json
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from backend.config import ASSETS_DIR, GARMENTS_CATALOG, MODELS_CATALOG
from backend.services import fashion_ai, imaging

NEW_GARMENTS = {
    "13_cream_turtleneck": "a fine-gauge cream cashmere turtleneck sweater, relaxed fit",
    "14_white_shirt": "a crisp white cotton poplin women's button-up shirt, slightly oversized",
    "15_black_blouse": "a black silk women's blouse with a soft V neckline and long sleeves",
    "16_breton_tee": "a white and navy striped long-sleeve boat-neck knit top",
    "17_ivory_wide": "a pair of ivory high-waisted wide-leg tailored women's trousers",
    "18_indigo_jeans": "a pair of dark indigo high-waisted straight-leg women's jeans",
    "19_black_skirt": "a black pleated midi skirt",
    "20_camel_skirt": "a camel satin bias-cut midi skirt",
    "21_white_sneakers": "a pair of minimal white leather low-top sneakers, front three-quarter view",
    "22_black_slingback": "a pair of black leather pointed slingback kitten heels, front three-quarter view",
    "23_tan_loafers": "a pair of tan leather penny loafers, front three-quarter view",
}


def make(item: tuple[str, str]) -> str:
    gid, desc = item
    out = ASSETS_DIR / "garments" / f"{gid}.jpg"
    if not out.exists():
        prompt = (
            f"Online-store product photo of {desc}. Straight-on front view, whole item visible, centered, "
            "ghost-mannequin style, plain pure white background, soft even light, realistic fabric. "
            "No person, no hanger, no label text, no logo."
        )
        img = fashion_ai._generate_image([prompt], "3:4" if gid < "21" else "1:1")
        out.write_bytes(imaging.to_jpeg(img))
    return gid


def main() -> None:
    with ThreadPoolExecutor(4) as pool:
        for gid in pool.map(make, NEW_GARMENTS.items()):
            print("garment", gid, flush=True)
    cut_dir = ASSETS_DIR / "cut"
    cut_dir.mkdir(exist_ok=True)
    boxes = {}
    for entry in MODELS_CATALOG + GARMENTS_CATALOG:
        is_person = entry in MODELS_CATALOG
        img = imaging.open_rgb((ASSETS_DIR / entry["rel_path"]).read_bytes(), 1400)
        rgba, box = imaging.cut_out(img, trim=not is_person)
        if is_person:
            boxes[entry["id"]] = box
        else:
            rgba.thumbnail((620, 760), Image.Resampling.LANCZOS)
        (cut_dir / f"{entry['id']}.webp").write_bytes(imaging.to_webp(rgba, 90))
        print("cut", entry["id"], rgba.size, flush=True)
    (cut_dir / "boxes.json").write_text(json.dumps(boxes, indent=1))


if __name__ == "__main__":
    main()
