"""Vertex AI and Gemini Developer API (Secret Manager) authentication helper."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from google import genai
from google.auth.credentials import Credentials as GoogleAuthCredentials
from google.genai import types

from backend.config import (
    GCLOUD_ACCOUNT,
    GEMINI_API_KEY_SECRET,
    GLOBAL_LOCATION,
    PROJECT_ID,
)

logger = logging.getLogger("atelier.auth")

_lock = threading.Lock()
_cached_creds: Optional["_GcloudCredentials"] = None
_cached_api_key: Optional[str] = None


def _is_cloud_run() -> bool:
    return bool(os.environ.get("K_SERVICE"))


class _GcloudCredentials(GoogleAuthCredentials):
    """Auto-refreshing local credentials backed by gcloud auth print-access-token."""

    def __init__(self, account: str) -> None:
        super().__init__()
        self._account = account
        self._refresh_lock = threading.Lock()
        self._refreshed_at = 0.0
        self.refresh(None)

    def refresh(self, request) -> None:  # noqa: ARG002
        with self._refresh_lock:
            now_mono = time.monotonic()
            if self.token and not self.expired and (now_mono - self._refreshed_at) < 10.0:
                return
            token = subprocess.check_output(
                [
                    "gcloud",
                    "auth",
                    "print-access-token",
                    f"--account={self._account}",
                ],
                text=True,
                timeout=15,
            ).strip()
            if not token:
                raise RuntimeError("gcloud returned empty access token")
            self.token = token
            self._refreshed_at = time.monotonic()
            # google.auth compares expiry against naive UTC datetime with a 3m45s refresh margin;
            # 7 min gives ~3m15s reuse, strictly within gcloud's 5-min refresh window even on non-mTLS transports.
            self.expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=7)


def get_credentials() -> Optional[GoogleAuthCredentials]:
    """Return auto-refreshing OAuth credentials when GCLOUD_ACCOUNT is set locally, else use native ADC."""
    if _is_cloud_run() or not GCLOUD_ACCOUNT:
        return None

    global _cached_creds
    with _lock:
        if _cached_creds is not None:
            return _cached_creds
        try:
            _cached_creds = _GcloudCredentials(GCLOUD_ACCOUNT)
            return _cached_creds
        except Exception as exc:
            logger.warning("gcloud credentials unavailable: %s", type(exc).__name__)
            return None


_clients: dict[str, genai.Client] = {}


def make_genai_client(location: str = GLOBAL_LOCATION) -> genai.Client:
    """Shared Vertex AI client per location (thread-safe, keeps connections warm) with a 60s RPC timeout."""
    if not PROJECT_ID:
        raise RuntimeError("GOOGLE_CLOUD_PROJECT environment variable is required for Vertex AI")
    creds = get_credentials()
    with _lock:
        client = _clients.get(location)
        if client is None:
            client = _clients[location] = genai.Client(
                vertexai=True,
                project=PROJECT_ID,
                location=location,
                http_options=types.HttpOptions(timeout=60_000),
                **({"credentials": creds} if creds is not None else {}),
            )
        return client


def _load_gemini_api_key() -> Optional[str]:
    """Load Gemini API key from env (Cloud Run Secret Manager injection) or runtime Secret Manager lookup (never logged)."""
    global _cached_api_key
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key

    with _lock:
        if _cached_api_key:
            return _cached_api_key
        if _is_cloud_run() or not GEMINI_API_KEY_SECRET or not PROJECT_ID:
            return None
        try:
            cmd = [
                "gcloud",
                "secrets",
                "versions",
                "access",
                "latest",
                f"--secret={GEMINI_API_KEY_SECRET}",
                f"--project={PROJECT_ID}",
            ]
            if GCLOUD_ACCOUNT:
                cmd.append(f"--account={GCLOUD_ACCOUNT}")
            key = subprocess.check_output(cmd, text=True, timeout=15).strip()
            if key:
                _cached_api_key = key
                return key
        except Exception as exc:
            logger.debug("Secret Manager runtime lookup unavailable: %s", type(exc).__name__)
    return None


def make_gemini_live_client() -> Optional[genai.Client]:
    """Create a Gemini Developer API v1beta client for gemini-live-1 (Dec 2026 GA) using Secret Manager credentials."""
    key = _load_gemini_api_key()
    if not key:
        return None
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )


_media_client: Optional[genai.Client] = None


def make_gemini_media_client() -> Optional[genai.Client]:
    """Shared Gemini API client for Omni video generation (long timeout; clips take 20-60 s)."""
    global _media_client
    key = _load_gemini_api_key()
    if not key:
        return None
    with _lock:
        if _media_client is None:
            _media_client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=180_000))
        return _media_client
