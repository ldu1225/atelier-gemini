"""The stylist's expertise: a searchable library of fashion knowledge (built by scripts/build_fashion_knowledge.py)."""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from google.genai import types

from backend.config import EMBED_DIM, EMBED_MODEL
from backend.services.auth import make_genai_client

logger = logging.getLogger("atelier.knowledge")
DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def _library() -> tuple[list[dict[str, Any]], np.ndarray]:
    path = DATA / "fashion_knowledge.json"
    if not path.exists():
        return [], np.zeros((0, EMBED_DIM), np.float32)
    notes = json.loads(path.read_text(encoding="utf-8"))
    vectors = np.load(DATA / "fashion_knowledge.npy").astype(np.float32)
    if len(notes) != len(vectors):
        raise RuntimeError("fashion library and vectors are out of step")
    return notes, vectors


def topics() -> str:
    """Table of contents, so the stylist knows what the library can answer."""
    return " / ".join(dict.fromkeys(re.sub(r"[:(].*", "", n["topic"]).strip() for n in _library()[0]))


def embed(texts: list[str], query: bool) -> np.ndarray:
    client = make_genai_client("global")
    rows = []
    for text in texts:  # one text per call: the model returns a single vector per request
        r = client.models.embed_content(
            model=EMBED_MODEL,
            contents=("task: search result | query: " if query else "title: none | text: ") + text,
            config=types.EmbedContentConfig(output_dimensionality=EMBED_DIM),
        )
        rows.append(r.embeddings[0].values)
    v = np.asarray(rows, np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def _words(text: str) -> set[str]:
    clean = re.sub(r"[^가-힣a-z0-9]+", "", text.lower())
    return {clean[i : i + 2] for i in range(len(clean) - 1)}


def search(question: str, k: int = 4, gender: str = "") -> list[dict[str, str]]:
    """Meaning first, shared words as a tie-breaker; words alone if the embedding service is unreachable."""
    notes, vectors = _library()
    if not notes or not question.strip():
        return []
    q = _words(question)
    lexical = np.array([len(q & _words(n["title"] + n["text"])) / (len(q) or 1) for n in notes], np.float32)
    try:
        score = vectors @ embed([question], True)[0] + 0.12 * lexical
    except Exception as exc:
        logger.warning("knowledge search by words only: %s", str(exc)[:140])
        score = lexical
    other = {"남성": "여성", "여성": "남성"}.get(gender)
    if other:
        score = score - np.array([0.25 if n.get("for") == other else 0.0 for n in notes], np.float32)
    return [{"topic": notes[i]["title"], "text": notes[i]["text"]} for i in np.argsort(-score)[:k]]
