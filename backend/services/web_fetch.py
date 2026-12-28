"""Fetch a product page or product image from a public URL without exposing internal networks."""

from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 8
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class FetchError(Exception):
    """Carries a message that is safe to show to the user."""

    def __init__(self, message: str, *, allow_search_fallback: bool = False, canonical_url: str = "") -> None:
        super().__init__(message)
        self.allow_search_fallback = allow_search_fallback
        self.canonical_url = canonical_url


@dataclass
class Fetched:
    image: bytes
    title: str = ""
    price: str = ""
    url: str = ""


def _extract_url(raw: str) -> str:
    text = (raw or "").strip()
    m = re.search(r"https?://\S+", text)
    if m:
        return m.group(0).rstrip(").,]>\"'")
    if re.match(r"^[a-z0-9.-]+\.[a-z]{2,}(?:/\S*)?$", text, re.I):
        return f"https://{text}"
    return text


def _safe_referer(raw: str) -> str:
    """Keep only scheme://hostname/ for Referer so no query tokens ever leak."""
    if not raw:
        return ""
    try:
        parts = urlsplit(raw.strip())
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme != "https" or not parts.hostname or port not in (None, 443):
        return ""
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return f"https://{host}/"


def _looks_like_image(data: bytes) -> bool:
    if len(data) < 12:
        return False
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        or data.startswith((b"GIF87a", b"GIF89a"))
        or (data[4:8] == b"ftyp" and any(b in data[8:16] for b in (b"avif", b"avis", b"mif1")))
    )


_NAT64_NETS = (ipaddress.IPv6Network("64:ff9b::/96"), ipaddress.IPv6Network("64:ff9b:1::/48"))


def _is_safe_public_ip(raw_ip: str) -> bool:
    ip = ipaddress.ip_address(raw_ip.split("%")[0])
    if getattr(ip, "ipv4_mapped", None) is not None:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv6Address) and any(ip in net for net in _NAT64_NETS):
        return False
    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def _public_ip(host: str) -> str:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise FetchError("주소를 찾을 수 없습니다. 링크를 다시 확인해 주세요.") from exc
    addrs = [i[4][0] for i in infos]
    if not addrs or any(not _is_safe_public_ip(a) for a in addrs):
        raise FetchError("이 주소는 열 수 없습니다.")
    v4 = [a for a in addrs if ":" not in a]
    return (v4 or addrs)[0]


def _get(
    url: str,
    referer: str = "",
    *,
    timeout: float = 12.0,
    max_redirects: int = MAX_REDIRECTS,
    deadline_sec: float = 15.0,
) -> tuple[str, str, bytes]:
    """GET over https, re-checking every redirect hop and connecting to the exact IP we vetted."""
    safe_ref = _safe_referer(referer)
    overall_deadline = time.monotonic() + deadline_sec
    for _ in range(max_redirects + 1):
        rem = overall_deadline - time.monotonic()
        if rem <= 0.2:
            raise FetchError("쇼핑몰 응답이 너무 느립니다. 상품 이미지를 직접 붙여넣어 주세요.")
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:
            raise FetchError("https로 시작하는 상품 주소를 넣어 주세요.") from exc
        if parts.scheme == "http":
            parts = parts._replace(scheme="https")
        if parts.scheme != "https" or not parts.hostname or port not in (None, 443) or parts.username or parts.password:
            raise FetchError("https로 시작하는 상품 주소를 넣어 주세요.")
        url = parts.geturl()
        ip = _public_ip(parts.hostname)
        netloc = f"[{ip}]" if ":" in ip else ip
        host_header = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        target = parts._replace(netloc=netloc, fragment="").geturl()
        headers = {
            "Host": host_header,
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if safe_ref:
            headers["Referer"] = safe_ref
        with httpx.Client(timeout=min(timeout, rem), follow_redirects=False, trust_env=False) as client:
            req = client.build_request(
                "GET",
                target,
                headers=headers,
                extensions={"sni_hostname": parts.hostname},
            )
            try:
                resp = client.send(req, stream=True)
            except httpx.HTTPError as exc:
                raise FetchError("쇼핑몰이 응답하지 않습니다. 상품 이미지를 우클릭하거나 복사해서 붙여넣어 주세요.") from exc
            try:
                if resp.is_redirect:
                    loc = (resp.headers.get("location") or "").strip()
                    if not loc:
                        raise FetchError("쇼핑몰 이동 주소를 찾을 수 없습니다.")
                    url = urljoin(url, loc)
                    continue
                if resp.status_code != 200:
                    raise FetchError(
                        "이 쇼핑몰은 외부 링크 조회를 제한하고 있습니다. "
                        "상품 이미지를 우클릭('내 사진에 입혀보기')하거나 복사해서 붙여넣으면 바로 입혀집니다.",
                        allow_search_fallback=resp.status_code in (401, 403, 406, 429, 500, 502, 503),
                        canonical_url=url,
                    )
                body = bytearray()
                for chunk in resp.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise FetchError("파일이 너무 큽니다.")
                    if time.monotonic() > overall_deadline:
                        raise FetchError("쇼핑몰 응답이 너무 느립니다. 상품 이미지를 직접 붙여넣어 주세요.")
            except httpx.HTTPError as exc:
                raise FetchError("쇼핑몰 연결이 끊겼습니다. 상품 이미지를 직접 붙여넣어 주세요.") from exc
            finally:
                resp.close()
            return url, resp.headers.get("content-type", "").lower(), bytes(body)
    raise FetchError("링크가 너무 여러 번 이동합니다.")


def _meta(page: str, *names: str) -> str:
    for name in names:
        for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
            if re.search(rf"""(?:property|name)\s*=\s*["']{re.escape(name)}["']""", tag, re.I):
                m = re.search(r"""content\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag, re.I)
                value = html.unescape((m.group(1) or m.group(2) or "").strip()) if m else ""
                if value:
                    return value
    return ""


def _json_ld_product(page: str) -> dict:
    for block in re.findall(r"<script[^>]+ld\+json[^>]*>(.*?)</script>", page, re.I | re.S):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for node in nodes:
            if isinstance(node, dict) and "Product" in str(node.get("@type", "")):
                return node
    return {}


def _unwrap_image(raw: object) -> str:
    if isinstance(raw, list):
        for item in raw:
            found = _unwrap_image(item)
            if found:
                return found
        return ""
    if isinstance(raw, dict):
        return str(raw.get("url") or raw.get("contentUrl") or "").strip()
    return str(raw or "").strip()


def _format_price(raw: object, currency: str) -> str:
    text = re.sub(r"[^\d.,]", "", str(raw or "")).strip(".,")
    if re.search(r",\d{1,2}$", text):  # 1.250,00
        text = text.replace(".", "").replace(",", ".")
    text = text.replace(",", "")
    if text.count(".") > 1:
        text = text.replace(".", "")
    try:
        value = float(text)
    except ValueError:
        return ""
    if value <= 0 or not currency.strip():  # an unlabeled number is not a price we can quote
        return ""
    if currency.upper() == "KRW":
        return f"{value:,.0f}원"
    return f"{value:,.2f} {currency.upper()[:3]}"


def fetch_product(
    url: str,
    referer: str = "",
    *,
    timeout: float = 12.0,
    max_redirects: int = MAX_REDIRECTS,
    deadline_sec: float = 15.0,
    require_product_ld: bool = False,
) -> Fetched:
    started = time.monotonic()
    final_url, ctype, body = _get(
        _extract_url(url),
        referer=referer,
        timeout=timeout,
        max_redirects=max_redirects,
        deadline_sec=deadline_sec,
    )
    if ctype.startswith("image/") or _looks_like_image(body):
        return Fetched(image=body, url=final_url)
    if "html" not in ctype:
        raise FetchError("상품 페이지나 이미지 주소가 아닙니다.")

    page = body.decode("utf-8", "replace")
    product = _json_ld_product(page)
    if require_product_ld and not product:
        raise FetchError("개별 상품 정보가 없는 페이지입니다.", allow_search_fallback=True, canonical_url=final_url)
    image = _unwrap_image(product.get("image")) or (
        "" if require_product_ld else _meta(page, "og:image", "og:image:secure_url", "twitter:image", "twitter:image:src")
    )
    if not image:
        raise FetchError(
            "이 페이지에서 상품 사진을 찾지 못했습니다. 상품 이미지를 복사해서 붙여넣어 주세요.",
            allow_search_fallback=True,
            canonical_url=final_url,
        )

    offers = product.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    price = _format_price(
        offers.get("price") or offers.get("lowPrice") or _meta(page, "product:price:amount", "og:price:amount"),
        str(offers.get("priceCurrency") or _meta(page, "product:price:currency", "og:price:currency")),
    )
    title = str(product.get("name") or _meta(page, "og:title"))[:120]

    rem = max(0.5, deadline_sec - (time.monotonic() - started))
    _, img_type, img = _get(
        urljoin(final_url, str(image)),
        referer=final_url,
        timeout=min(timeout, rem),
        max_redirects=max_redirects,
        deadline_sec=rem,
    )
    if not (img_type.startswith("image/") or _looks_like_image(img)):
        raise FetchError("상품 사진을 내려받지 못했습니다. 상품 이미지를 직접 붙여넣어 주세요.")
    return Fetched(image=img, title=title, price=price, url=final_url)
