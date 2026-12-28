const IMAGE = "try-image";
const SCREEN = "try-screen";
const MAX_CAPTURE_DIM = 1400;

async function registerMenus() {
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({ id: IMAGE, title: "내 사진에 입혀보기", contexts: ["image"] });
  chrome.contextMenus.create({ id: SCREEN, title: "이 화면에서 옷 찾아 입혀보기", contexts: ["page", "link"] });
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
}

chrome.runtime.onInstalled.addListener(async () => {
  try {
    await registerMenus();
  } catch (err) {
    console.warn("menu init failed:", err.message);
  }
});

chrome.runtime.onStartup.addListener(async () => {
  try {
    await registerMenus();
  } catch (err) {
    console.warn("menu startup failed:", err.message);
  }
});

function findImage(src) {
  const norm = (u, base) => {
    try {
      return new URL(u, base).href;
    } catch {
      return u || "";
    }
  };
  const stripQuery = (u, base) => {
    try {
      const parsed = new URL(u, base);
      return `${parsed.origin}${parsed.pathname}`;
    } catch {
      return u || "";
    }
  };
  const targetHref = norm(src, location.href);
  const targetPath = stripQuery(src, location.href);

  const collected = [];
  const visit = (root, baseHref, dx, dy) => {
    for (const img of root.querySelectorAll("img")) {
      const candidates = [img.currentSrc, img.src, img.getAttribute("src")].filter(Boolean);
      const exact = candidates.some((c) => c === src || norm(c, baseHref) === targetHref);
      const byPath = !exact && targetPath && candidates.some((c) => stripQuery(c, baseHref) === targetPath);
      if (!exact && !byPath) continue;
      const r = img.getBoundingClientRect();
      const left = Math.max(0, r.left + dx);
      const top = Math.max(0, r.top + dy);
      const right = Math.min(innerWidth, r.right + dx);
      const bottom = Math.min(innerHeight, r.bottom + dy);
      const area = Math.max(0, right - left) * Math.max(0, bottom - top);
      if (area > 400) collected.push({ exact, area, left, top, right, bottom });
    }
    for (const host of root.querySelectorAll("*")) {
      if (host.shadowRoot) visit(host.shadowRoot, baseHref, dx, dy);
    }
    if (root === document) {
      for (const iframe of document.querySelectorAll("iframe")) {
        try {
          if (iframe.contentDocument) {
            const fr = iframe.getBoundingClientRect();
            const frameHref = iframe.contentWindow ? iframe.contentWindow.location.href : baseHref;
            visit(iframe.contentDocument, frameHref, dx + fr.left, dy + fr.top);
          }
        } catch {
          // Cross-origin iframe; handled by full-tab screenshot fallback.
        }
      }
    }
  };
  visit(document, location.href, 0, 0);
  if (!collected.length) return null;
  collected.sort((a, b) => Number(b.exact) - Number(a.exact) || b.area - a.area);
  const best = collected[0];
  return {
    left: best.left,
    top: best.top,
    right: best.right,
    bottom: best.bottom,
    width: innerWidth,
    height: innerHeight,
  };
}

function dataUrlToBlob(dataUrl) {
  const comma = dataUrl.indexOf(",");
  if (comma < 0) throw new Error("invalid data url");
  const head = dataUrl.slice(0, comma);
  const mimeMatch = /^data:([^;,]+)/.exec(head);
  const mime = mimeMatch ? mimeMatch[1] : "image/jpeg";
  const bin = atob(dataUrl.slice(comma + 1));
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}

async function toDataUrl(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return `data:${blob.type};base64,${btoa(bin)}`;
}

async function encodeRegion(bmp, sx, sy, sw, sh, quality) {
  const scale = Math.min(1, MAX_CAPTURE_DIM / Math.max(sw, sh));
  const dw = Math.max(1, Math.round(sw * scale));
  const dh = Math.max(1, Math.round(sh * scale));
  const canvas = new OffscreenCanvas(dw, dh);
  canvas.getContext("2d").drawImage(bmp, sx, sy, sw, sh, 0, 0, dw, dh);
  const blob = await canvas.convertToBlob({ type: "image/jpeg", quality });
  return { shot: await toDataUrl(blob), minDim: Math.min(dw, dh) };
}

async function captureVisibleWithRetry(windowId) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const raw = await chrome.tabs.captureVisibleTab(windowId, { format: "jpeg", quality: 90 });
      if (raw) return raw;
    } catch (err) {
      if (attempt === 2) throw err;
      await new Promise((r) => setTimeout(r, 160));
    }
  }
  return "";
}

async function fetchImageInBrowser(src) {
  if (!src || !/^https?:\/\//i.test(src)) return null;
  try {
    const resp = await fetch(src, { credentials: "include" });
    if (!resp.ok) return null;
    const blob = await resp.blob();
    if (!blob.type.startsWith("image/") && blob.size < 1000) return null;
    const bmp = await createImageBitmap(blob);
    try {
      const minDim = Math.min(bmp.width, bmp.height);
      if (minDim < 80) return null;
      const out = await encodeRegion(bmp, 0, 0, bmp.width, bmp.height, 0.9);
      return { ...out, cropped: true };
    } finally {
      bmp.close();
    }
  } catch {
    return null;
  }
}

async function capture(tab, src) {
  // 1. Inline data: thumbnails (Google Images / Naver Search) — validate size >= 80px to skip 1x1 spacers.
  if (src && /^data:image\/(jpeg|jpg|png|webp);base64,/i.test(src)) {
    try {
      const bmp = await createImageBitmap(dataUrlToBlob(src));
      try {
        const minDim = Math.min(bmp.width, bmp.height);
        if (minDim >= 80) {
          if (src.length <= 600_000 && Math.max(bmp.width, bmp.height) <= MAX_CAPTURE_DIM) {
            return { shot: src, cropped: true, minDim };
          }
          const out = await encodeRegion(bmp, 0, 0, bmp.width, bmp.height, 0.88);
          return { ...out, cropped: true };
        }
      } finally {
        bmp.close();
      }
    } catch {
      // Fall through to tab capture.
    }
  }

  // 2. Capture visible tab (with retry + <all_urls> host permission) & optional DOM crop rect in parallel.
  let fallbackFullShot = null;
  try {
    const shotTask = captureVisibleWithRetry(tab.windowId);
    const rectTask = src
      ? chrome.scripting.executeScript({ target: { tabId: tab.id }, func: findImage, args: [src] })
      : Promise.resolve(null);
    const [shotRes, rectRes] = await Promise.allSettled([shotTask, rectTask]);
    if (shotRes.status === "fulfilled" && shotRes.value) {
      const bmp = await createImageBitmap(dataUrlToBlob(shotRes.value));
      try {
        const rect = rectRes.status === "fulfilled" && rectRes.value && rectRes.value[0] ? rectRes.value[0].result : null;
        if (rect && rect.width > 0 && rect.height > 0) {
          const bmpRatio = bmp.width / bmp.height;
          const rectRatio = rect.width / rect.height;
          if (Math.abs(bmpRatio - rectRatio) < 0.05) {
            const kx = bmp.width / rect.width;
            const ky = bmp.height / rect.height;
            const sx = Math.max(0, Math.round(rect.left * kx));
            const sy = Math.max(0, Math.round(rect.top * ky));
            const sw = Math.min(bmp.width - sx, Math.round((rect.right - rect.left) * kx));
            const sh = Math.min(bmp.height - sy, Math.round((rect.bottom - rect.top) * ky));
            if (sw >= 60 && sh >= 60) {
              const out = await encodeRegion(bmp, sx, sy, sw, sh, 0.9);
              if (out.minDim >= 320 || !src) return { ...out, cropped: true };
              fallbackFullShot = { ...out, cropped: true };
            }
          }
        }
        // Full visible tab (works 100% on Google Images, Dior, Burberry, Naver Smartstore, Musinsa).
        if (!fallbackFullShot) {
          const out = await encodeRegion(bmp, 0, 0, bmp.width, bmp.height, 0.86);
          fallbackFullShot = { ...out, cropped: false };
        }
      } finally {
        bmp.close();
      }
    }
  } catch (err) {
    console.warn("tab capture failed:", err.message);
  }

  // 3. Direct in-browser fetch using user's Chrome session (handles blocked malls & small crops cleanly).
  if (src) {
    const fetched = await fetchImageInBrowser(src);
    if (fetched) return fetched;
  }
  if (fallbackFullShot) return fallbackFullShot;
  return { shot: "", cropped: false, minDim: 0 };
}

async function setBadge(text) {
  try {
    if (text) await chrome.action.setBadgeBackgroundColor({ color: "#7d7266" });
    await chrome.action.setBadgeText({ text });
  } catch {
    // Ignore badge updates if action is unavailable.
  }
}

function extractPageMeta() {
  const host = (location.hostname || "").toLowerCase();
  if (/(?:^|\.)google\.|^search\.naver\.com$|bing\.com$|pinterest\.|^search\.daum\.net$|yahoo\./.test(host)) {
    return { brand: "", price: "", retailer: "", title: "" };
  }
  const fmtPrice = (rawVal, currency) => {
    const s = String(rawVal || "").trim();
    if (!s) return "";
    const num = Number(s.replace(/[^0-9.]/g, ""));
    if (!Number.isFinite(num) || num <= 0) return s.slice(0, 30);
    const c = String(currency || "").toUpperCase();
    if (c === "KRW" || (!c && /[원₩]/.test(s))) return `${Math.round(num).toLocaleString("en-US")}원`;
    if (c === "USD") return `$${Math.round(num).toLocaleString("en-US")}`;
    if (c === "EUR") return `€${Math.round(num).toLocaleString("en-US")}`;
    if (c === "GBP") return `£${Math.round(num).toLocaleString("en-US")}`;
    if (c === "JPY") return `¥${Math.round(num).toLocaleString("en-US")}`;
    return c ? `${Math.round(num).toLocaleString("en-US")} ${c}` : s.slice(0, 30);
  };
  let brand = "";
  let price = "";
  let retailer = "";
  let title = "";

  const walkLd = (node) => {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) {
      for (const x of node) walkLd(x);
      return;
    }
    const t = node["@type"];
    const isProd = t === "Product" || (Array.isArray(t) && t.includes("Product"));
    if (isProd) {
      if (!title && typeof node.name === "string") title = node.name.trim();
      if (!brand) {
        if (typeof node.brand === "string") brand = node.brand.trim();
        else if (node.brand && typeof node.brand.name === "string") brand = node.brand.name.trim();
      }
      if (!price && node.offers) {
        const offers = Array.isArray(node.offers) ? node.offers : [node.offers];
        for (const off of offers) {
          if (!off || typeof off !== "object") continue;
          const p = off.price ?? off.lowPrice ?? off.highPrice;
          if (p !== undefined && p !== null && String(p).trim()) {
            price = fmtPrice(p, off.priceCurrency);
            break;
          }
        }
      }
    }
    if (node["@graph"]) walkLd(node["@graph"]);
  };

  for (const sc of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      walkLd(JSON.parse(sc.textContent || ""));
    } catch {
      // Ignore malformed JSON-LD
    }
  }

  const meta = (sel) => {
    const el = document.querySelector(sel);
    return el && el.content ? el.content.trim() : "";
  };
  if (!retailer) retailer = meta('meta[property="og:site_name"]') || meta('meta[name="application-name"]');
  if (!brand) brand = meta('meta[property="product:brand"]') || meta('meta[property="og:brand"]');
  if (!title) title = meta('meta[property="og:title"]') || document.title || "";
  if (!price) {
    const amt = meta('meta[property="product:price:amount"]') || meta('meta[property="og:price:amount"]');
    const cur = meta('meta[property="product:price:currency"]') || meta('meta[property="og:price:currency"]');
    if (amt) price = fmtPrice(amt, cur);
  }
  if (!price) {
    const priceRe = /(?:₩\s?[0-9,]{4,12}|[0-9,]{4,12}\s?원|[$€£¥]\s?[0-9,]{2,9}(?:\.[0-9]{2})?)/;
    const pageCur = meta('meta[itemprop="priceCurrency"]') || (/[.]kr$/i.test(host) || document.documentElement.lang.startsWith("ko") ? "KRW" : "");
    const nodes = document.querySelectorAll('[itemprop="price"], [class*="price"], [id*="price"], [data-testid*="price"]');
    for (const n of nodes) {
      const attrVal = (n.getAttribute("content") || "").trim();
      if (attrVal && /^[0-9,.]+$/.test(attrVal)) {
        price = fmtPrice(attrVal, pageCur);
        if (price) break;
      }
      const txt = (n.textContent || "").trim();
      if (!txt || txt.length > 60) continue;
      const m = priceRe.exec(txt);
      if (m) {
        price = m[0].replace(/\s+/g, "");
        if (price.startsWith("₩")) price = `${price.slice(1)}원`;
        break;
      }
    }
  }
  return {
    brand: brand.slice(0, 50),
    price: price.slice(0, 36),
    retailer: (retailer || location.hostname.replace(/^www\./, "")).slice(0, 50),
    title: title.slice(0, 180),
  };
}

async function readPageMeta(tabId) {
  try {
    const res = await chrome.scripting.executeScript({ target: { tabId }, func: extractPageMeta });
    if (res && res[0] && res[0].result) return res[0].result;
  } catch {
    // Restricted page (chrome://, Web Store, etc.)
  }
  return { brand: "", price: "", retailer: "", title: "" };
}

// Allow side panel to capture the active tab on demand ("현재 화면에서 옷 가져오기").
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || msg.type !== "atelier:capture-active") return false;
  (async () => {
    try {
      const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
      if (!tab || tab.windowId === undefined) {
        sendResponse({ ok: false });
        return;
      }
      const [captured, meta] = await Promise.all([capture(tab, ""), readPageMeta(tab.id)]);
      sendResponse({
        ok: Boolean(captured.shot),
        pending: {
          url: "",
          shot: captured.shot,
          cropped: captured.cropped,
          minDim: captured.minDim,
          title: meta.title || tab.title || "",
          brand: meta.brand || "",
          price: meta.price || "",
          retailer: meta.retailer || "",
          page: tab.url || "",
          at: Date.now(),
        },
      });
    } catch {
      sendResponse({ ok: false });
    }
  })();
  return true;
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab || tab.windowId === undefined) return;
  // Must run synchronously before any await while the click still counts as a user gesture.
  const opened = chrome.sidePanel.open({ windowId: tab.windowId });
  const src = info.menuItemId === IMAGE ? info.srcUrl || "" : "";
  try {
    const [captured, meta] = await Promise.all([capture(tab, src), readPageMeta(tab.id), setBadge("...")]);
    try {
      await opened;
    } catch (err) {
      console.warn("sidePanel open failed:", err.message);
    }
    await chrome.storage.session.set({
      pending: {
        url: /^https?:\/\//i.test(src) ? src : "",
        shot: captured.shot,
        cropped: captured.cropped,
        minDim: captured.minDim,
        title: meta.title || tab.title || "",
        brand: meta.brand || "",
        price: meta.price || "",
        retailer: meta.retailer || "",
        page: info.pageUrl || tab.url || "",
        at: Date.now(),
      },
    });
    try {
      await chrome.runtime.sendMessage({ type: "atelier:pending" });
    } catch {
      // Panel may still be initializing; storage.session holds pending until atelier:ready.
    }
  } finally {
    await setBadge("");
  }
});
