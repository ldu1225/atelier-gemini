/* Social sharing for a fitted look.
 *
 * What each network allows from a web page decides the flow:
 *  - Phone: the system share sheet carries the image into the app. Instagram ignores text, so the caption is copied.
 *  - Desktop X / Threads: their composer opens with the caption, but cannot take an image by URL, so it is copied to paste.
 *  - Desktop Instagram: has no composer link at all, so the image is saved, the caption copied and Instagram opened.
 * Everything is drawn in this browser. The photo is never uploaded by Atelier Gemini.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const SIZES = { feed: [1080, 1350], story: [1080, 1920] };
  const NETWORKS = {
    instagram: { name: "Instagram", url: () => "https://www.instagram.com/" },
    threads: { name: "Threads", limit: 500, url: (text) => `https://www.threads.com/intent/post?text=${encodeURIComponent(text)}` },
    x: { name: "X", limit: 280, url: (text) => `https://x.com/intent/post?text=${encodeURIComponent(text)}` },
  };
  const SHARE_FAILED = "공유 창을 열지 못했습니다. 이미지를 저장한 뒤 앱에서 올려 주세요.";
  const ROOM_URL = /^(?:\/assets\/[a-z]+_tall\.jpg$|data:image\/(?:jpeg|png|webp);base64,)/;
  const FONT = '"Pretendard", -apple-system, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif';

  let look = null;
  let format = "feed";
  let ready = null; // { file, png }
  let previewUrl = "";
  let run = 0;
  let pendingEmailTo = "";
  let emailConfigured = false;
  const EMAIL_STORAGE_KEY = "atelier:last_email";
  const EMAIL_RE = /^[^@\s<>"';,]+@[^@\s<>"';,]+\.[^@\s<>"';,]{2,}$/;

  /* ---------- caption ---------- */

  function itemLabel({ brand, name }) {
    const b = brand === "내 디자인" ? "" : String(brand || "").trim();
    const n = String(name || "").trim();
    return b && !n.toLowerCase().includes(b.toLowerCase()) ? `${b} ${n}` : n;
  }

  function defaultCaption(items, { kind, title, sketch } = {}) {
    if (kind === "sketch") return [`내가 디자인한 ${title || "룩"}`, items.map((i) => i.name).join("\n"), "#나의디자인 #패션스케치 #AI디자인"].filter(Boolean).join("\n\n");
    if (sketch) return ["직접 디자인해서 입어본 룩", items.map(itemLabel).join("\n"), "#나의디자인 #OOTD #AI피팅"].filter(Boolean).join("\n\n");
    return ["오늘의 룩", items.map(itemLabel).join("\n"), "#OOTD #데일리룩 #AI피팅"].filter(Boolean).join("\n\n");
  }

  // X counts Hangul and emoji as two; Threads counts characters.
  function charCost(ch, network) {
    if (network !== "x") return 1;
    const c = ch.codePointAt(0);
    return c <= 4351 || (c >= 8192 && c <= 8205) || (c >= 8208 && c <= 8223) || (c >= 8242 && c <= 8247) ? 1 : 2;
  }
  const cost = (text, network) => [...text].reduce((sum, ch) => sum + charCost(ch, network), 0);

  // Shortens the body and keeps a closing hashtag line.
  function fitCaption(text, network) {
    const { limit } = NETWORKS[network];
    if (!limit || cost(text, network) <= limit) return text;
    const tagAt = text.lastIndexOf("\n#");
    let tail = tagAt >= 0 ? `\n\n${text.slice(tagAt + 1)}` : "";
    if (cost(tail, network) > limit / 2) tail = "";
    const body = tail ? text.slice(0, tagAt).trimEnd() : text;
    const room = limit - cost(tail, network) - charCost("…", network);
    let used = 0;
    let out = "";
    for (const ch of body) {
      used += charCost(ch, network);
      if (used > room) break;
      out += ch;
    }
    return `${out.trimEnd()}…${tail}`;
  }

  /* ---------- image ---------- */

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("이미지를 불러오지 못했습니다."));
      img.src = src;
    });
  }

  const toBlob = (canvas, type, quality) =>
    new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("이미지를 만들지 못했습니다."))), type, quality)
    );

  // Places the whole photo and continues its own backdrop to the edges, so nobody loses their head or shoes.
  function drawPhoto(ctx, img, x, y, w, h) {
    const { width: W, height: H } = ctx.canvas;
    const tiny = document.createElement("canvas");
    tiny.width = 24;
    tiny.height = 32;
    const t = tiny.getContext("2d", { willReadFrequently: true });
    t.imageSmoothingQuality = "high";
    t.drawImage(img, 0, 0, 24, 32);
    // Only the two side columns are used, so shoes and shadows never smear into the backdrop.
    const sides = document.createElement("canvas");
    sides.width = 2;
    sides.height = 32;
    const s = sides.getContext("2d");
    s.drawImage(tiny, 0, 0, 1, 32, 0, 0, 1, 32);
    s.drawImage(tiny, 23, 0, 1, 32, 1, 0, 1, 32);
    for (const [sy, sh, dy, dh] of [[0, 1, 0, y], [0, 32, y, h], [31, 1, y + h, H - y - h]]) {
      if (dh > 0) ctx.drawImage(sides, 0, sy, 2, sh, 0, dy, W, dh);
    }
    // Soft edges hide the join between the photo and the continued backdrop.
    const layer = document.createElement("canvas");
    layer.width = w;
    layer.height = h;
    const l = layer.getContext("2d");
    l.drawImage(img, 0, 0, w, h);
    l.globalCompositeOperation = "destination-in";
    const fade = (x1, y1, size) => {
      const g = l.createLinearGradient(0, 0, x1, y1);
      const edge = 36 / size;
      g.addColorStop(0, "transparent");
      g.addColorStop(edge, "#000");
      g.addColorStop(1 - edge, "#000");
      g.addColorStop(1, "transparent");
      l.fillStyle = g;
      l.fillRect(0, 0, w, h);
    };
    if (x > 0) fade(w, 0, w);
    if (y > 0) fade(0, h, h);
    ctx.drawImage(layer, x, y);
  }

  // Samples the actual corner behind the feed credit so it stays legible on bright and dark backdrops alike.
  function cornerInk(ctx, x, y, w, h) {
    const px = ctx.getImageData(x, y, w, h).data;
    let light = 0;
    for (let i = 0; i < px.length; i += 4) light += px[i] * 0.299 + px[i + 1] * 0.587 + px[i + 2] * 0.114;
    return light / (px.length / 4) > 170 ? { fill: "#14171b", shadow: "rgba(255, 255, 255, 0.78)" } : { fill: "#ffffff", shadow: "rgba(20, 24, 30, 0.68)" };
  }

  function clip(ctx, text, max) {
    if (ctx.measureText(text).width <= max) return text;
    let s = text;
    while (s && ctx.measureText(`${s}…`).width > max) s = s.slice(0, -1);
    return `${s}…`;
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
    ctx.fill();
  }

  // The same scene as the stage: the cut-out figure standing in the current room.
  function drawScene(ctx, room, figure, box, kind) {
    const { width: W, height: H } = ctx.canvas;
    const cover = Math.max(W / room.naturalWidth, H / room.naturalHeight);
    const rw = room.naturalWidth * cover;
    const rh = room.naturalHeight * cover;
    ctx.drawImage(room, (W - rw) / 2, (H - rh) * 0.8, rw, rh);
    const [x0, y0, x1, y1] = box;
    const top = kind === "story" ? 250 : 110;
    const feet = kind === "story" ? 1385 : 1290;
    const { naturalWidth: fw, naturalHeight: fh } = figure;
    const scale = Math.min((feet - top) / ((y1 - y0) * fh), (W * 0.9) / ((x1 - x0) * fw));
    ctx.save();
    ctx.shadowColor = "rgba(40, 38, 34, 0.35)";
    ctx.shadowBlur = 16;
    ctx.shadowOffsetY = 9;
    ctx.drawImage(figure, W / 2 - ((x0 + x1) / 2) * fw * scale, feet - y1 * fh * scale, fw * scale, fh * scale);
    ctx.restore();
  }

  // The customer's own drawing next to the outfit it became.
  function drawSketch(ctx, img, kind) {
    const w = kind === "story" ? 290 : 262;
    const h = Math.round((w * img.naturalHeight) / img.naturalWidth);
    const x = 40;
    const y = (kind === "story" ? 1370 : ctx.canvas.height - 40) - h - 20;
    ctx.save();
    ctx.shadowColor = "rgba(30, 32, 36, 0.28)";
    ctx.shadowBlur = 30;
    ctx.shadowOffsetY = 10;
    ctx.fillStyle = "#ffffff";
    roundRect(ctx, x, y, w + 20, h + 20, 26);
    ctx.restore();
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(x + 10, y + 10, w, h, 18);
    ctx.clip();
    ctx.drawImage(img, x + 10, y + 10, w, h);
    ctx.restore();
  }

  const withSketch = (target) => Boolean(target.sketch && target.kind !== "sketch" && $("share-sketch").checked);

  const validBox = (b) => Array.isArray(b) && b.length === 4 && b.every(Number.isFinite) && b[2] > b[0] && b[3] > b[1];

  async function render(target, kind) {
    const [W, H] = SIZES[kind];
    // Looks saved by earlier versions only have the studio photo.
    let staged = Boolean(target.cutout && target.room && validBox(target.box));
    let img;
    let room = null;
    const font = document.fonts.load(`650 36px "Pretendard"`, "가A").catch(() => {});
    if (staged) {
      try {
        [img, room] = await Promise.all([loadImage(target.cutout), loadImage(target.room)]);
      } catch {
        if (!target.photo) throw new Error("이미지를 불러오지 못했습니다.");
        staged = false;
      }
    }
    if (!staged) img = await loadImage(target.photo);
    await font;

    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    if (staged) {
      drawScene(ctx, room, img, target.box, kind);
    } else {
      const area = kind === "story" ? { top: 170, height: 1210 } : { top: 0, height: H };
      const scale = Math.min(W / img.naturalWidth, area.height / img.naturalHeight);
      const w = Math.round(img.naturalWidth * scale);
      const h = Math.round(img.naturalHeight * scale);
      drawPhoto(ctx, img, Math.round((W - w) / 2), area.top + Math.round((area.height - h) / 2), w, h);
    }

    // The picture is generated, and says so wherever it travels.
    const drawn = target.kind === "sketch";
    const credit = drawn ? "Atelier Gemini · AI 디자인 스케치" : "Atelier Gemini · AI 가상 피팅";
    if (withSketch(target)) drawSketch(ctx, await loadImage(target.sketch), kind);
    if (kind === "story") {
      // Stories have no caption, so the item names go on the image, clear of Instagram's own buttons.
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = `650 34px ${FONT}`;
      const maxW = W - 260;
      let lines;
      if (drawn) lines = [clip(ctx, target.title || "내가 디자인한 룩", maxW)];
      else if (target.items.length > 2) {
        const suffix = ` 외 ${target.items.length - 1}개`;
        lines = [`${clip(ctx, itemLabel(target.items[0]), maxW - ctx.measureText(suffix).width)}${suffix}`];
      } else {
        lines = target.items.slice(0, 2).map((item) => clip(ctx, itemLabel(item), maxW));
      }
      const width = Math.max(460, ...lines.map((line) => ctx.measureText(line).width)) + 88;
      const height = 80 + lines.length * 48;
      ctx.fillStyle = "rgba(255, 255, 255, 0.92)";
      roundRect(ctx, (W - width) / 2, 1424, width, height, 36);
      ctx.fillStyle = "#14171b";
      lines.forEach((line, i) => ctx.fillText(line, W / 2, 1462 + i * 48));
      ctx.fillStyle = "#57606a";
      ctx.font = `600 24px ${FONT}`;
      ctx.fillText(credit, W / 2, 1424 + height - 36);
    } else {
      ctx.textAlign = "right";
      ctx.font = `600 25px ${FONT}`;
      const tw = Math.ceil(ctx.measureText(credit).width);
      const { fill, shadow } = cornerInk(ctx, Math.max(0, W - 48 - tw), 24, Math.min(W, tw + 24), 48);
      ctx.fillStyle = fill;
      ctx.shadowColor = shadow;
      ctx.shadowBlur = 12;
      ctx.fillText(credit, W - 36, 60);
    }

    const [jpg, png] = await Promise.all([toBlob(canvas, "image/jpeg", 0.93), toBlob(canvas, "image/png")]);
    return { file: new File([jpg], `atelier-look-${kind}.jpg`, { type: "image/jpeg" }), png };
  }

  /* ---------- device helpers ---------- */

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(() => true, () => false);
    }
    const box = $("share-caption");
    const before = box.value;
    box.value = text;
    box.select();
    const done = document.execCommand("copy");
    box.value = before;
    box.blur();
    return Promise.resolve(done);
  }

  async function copyImage(png) {
    if (!navigator.clipboard || !navigator.clipboard.write || !window.ClipboardItem) return false;
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
      return true;
    } catch {
      return false;
    }
  }

  function download(file) {
    const url = URL.createObjectURL(file);
    const a = document.createElement("a");
    a.href = url;
    a.download = file.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  function hasShareSheet(file) {
    return matchMedia("(pointer: coarse)").matches && Boolean(navigator.canShare) && navigator.canShare({ files: [file] });
  }

  function say(text, link) {
    const box = $("share-status");
    box.replaceChildren(text);
    if (link) {
      const a = document.createElement("a");
      a.href = link.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = `${link.name} 열기`;
      box.append(" ", a);
    }
    box.hidden = !text;
  }

  function openTab(net, url, message) {
    const w = window.open(url, "_blank");
    if (w) w.opener = null;
    say(message, w ? null : { name: net.name, url });
  }

  function fileToDataUrl(file) {
    return new Promise((resolve) => {
      if (!file) return resolve("");
      const fr = new FileReader();
      fr.onload = () => resolve(typeof fr.result === "string" ? fr.result : "");
      fr.onerror = () => resolve("");
      fr.readAsDataURL(file);
    });
  }

  function buildEmailPayload(to, caption, items) {
    const safeItems = (items || []).map((it) => ({
      brand: String(it.brand || "").trim().slice(0, 60),
      name: String(it.name || "").trim().slice(0, 120),
      price: String(it.price || "").trim().slice(0, 40),
      retailer: String(it.retailer || "").trim().slice(0, 60),
      size: String(it.size || "").trim().slice(0, 40),
      page: /^https?:\/\//i.test(String(it.page || "")) ? String(it.page).slice(0, 500) : "",
    }));
    const subject = "[Atelier Gemini] 오늘의 룩";
    const lines = [caption || "Atelier Gemini에서 정리한 추천 룩입니다."];
    if (safeItems.length) {
      lines.push("", "[아이템 목록]");
      for (const it of safeItems) {
        const title = itemLabel(it);
        const meta = [it.price, it.retailer, it.size ? `추천 ${it.size}` : ""].filter(Boolean).join(" · ");
        lines.push(`- ${title}${meta ? ` (${meta})` : ""}`);
        if (it.page) lines.push(`  ${it.page}`);
      }
    }
    return { to, subject, caption, items: safeItems, fullBody: lines.join("\n") };
  }

  function composeEmailUrl(to, subject, body) {
    const trimmed = body.length > 1600 ? `${body.slice(0, 1590)}…` : body;
    if (matchMedia("(pointer: coarse)").matches) {
      return {
        name: "메일 앱",
        url: `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(trimmed)}`,
        truncated: body.length > 1600,
      };
    }
    return {
      name: "Gmail",
      url: `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(to)}&su=${encodeURIComponent(subject)}&body=${encodeURIComponent(trimmed)}`,
      truncated: body.length > 1600,
    };
  }

  async function sendEmail(toOverride) {
    const input = $("share-email-to");
    const btn = $("share-email-btn");
    const to = String(toOverride !== undefined ? toOverride : input ? input.value : "").trim();
    if (!EMAIL_RE.test(to)) {
      say("올바른 이메일 주소를 입력해 주세요. (예: user@example.com)");
      if (input) input.focus();
      return;
    }
    try { localStorage.setItem(EMAIL_STORAGE_KEY, to); } catch {}
    if (input && input.value !== to) input.value = to;
    const caption = ($("share-caption") ? $("share-caption").value : "").trim();
    const items = (look && Array.isArray(look.items) ? look.items : []);
    const payload = buildEmailPayload(to, caption, items);
    if (btn) btn.disabled = true;
    say(`${to}로 이메일을 준비하고 있습니다...`);
    try {
      const image_data_url = emailConfigured && ready && ready.file ? await fileToDataUrl(ready.file) : "";
      const res = await fetch("/api/share/email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          to: payload.to,
          subject: payload.subject,
          caption: payload.caption,
          items: payload.items,
          image_data_url,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.sent) {
        say(`${to}로 룩 이메일을 발송했습니다.`);
        return;
      }
      if (res.ok && data.mode === "compose") {
        let imgNote = "";
        if (ready && ready.png && (await copyImage(ready.png))) {
          imgNote = " 이미지를 클립보드에 복사했으니 본문에 붙여넣으세요(Ctrl+V 또는 ⌘V).";
        } else if (ready && ready.file) {
          download(ready.file);
          imgNote = " 이미지를 저장했으니 메일에 첨부하세요.";
        }
        const target = composeEmailUrl(to, payload.subject, payload.fullBody);
        if (target.truncated) await copyText(payload.fullBody);
        openTab(
          target,
          target.url,
          `서버 자동 발송(SMTP)이 아직 설정되지 않아 ${to} 수신 작성 창을 열었습니다. 보내기 버튼만 눌러 주세요.${imgNote}`
        );
        return;
      }
      say(data.detail || "이메일 전송에 실패했습니다. 잠시 후 다시 시도해 주세요.");
    } catch {
      say("네트워크 오류로 이메일 요청에 실패했습니다.");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* ---------- actions ---------- */

  async function systemShare(data) {
    try {
      await navigator.share(data);
      return true;
    } catch (err) {
      return err.name === "AbortError"; // closing the share sheet is not a failure
    }
  }

  async function shareTo(id) {
    if (!ready) return;
    const { file, png } = ready;
    const net = NETWORKS[id];
    const full = $("share-caption").value.trim();
    const text = fitCaption(full, id);
    const cut = text === full ? "" : ` 문구는 ${net.name} 글자 수에 맞게 줄였습니다.`;

    if (hasShareSheet(file)) {
      // Both calls must start inside the tap, so the copy is not awaited first.
      const copied = text ? copyText(text) : Promise.resolve(false);
      const shared = systemShare(id === "instagram" || !text ? { files: [file] } : { files: [file], text });
      if (await copied) say(`문구를 복사했습니다. 공유 목록에서 ${net.name} 앱을 고르고, 문구가 비어 있으면 붙여넣으세요.${cut}`);
      else say(`공유 목록에서 ${net.name} 앱을 골라 주세요.${cut}`);
      if (!(await shared)) say(SHARE_FAILED);
      return;
    }

    if (id === "instagram") {
      download(file);
      const copied = text ? await copyText(text) : false;
      const storyNote = format === "story" ? " (스토리는 모바일 앱에서 올릴 수 있습니다.)" : "";
      const how = !text ? " 올리세요." : copied ? " 올리고 문구를 붙여넣으세요." : " 올리고 문구를 입력하세요.";
      openTab(net, net.url(), `이미지를 저장했습니다. Instagram에서 만들기를 눌러${how}${storyNote}`);
      return;
    }
    if (await copyImage(png)) {
      openTab(net, net.url(text), `이미지를 복사했습니다. ${net.name} 작성 창에 붙여넣으세요(Ctrl+V 또는 ⌘V).${cut}`);
    } else {
      download(file);
      openTab(net, net.url(text), `이미지를 저장했습니다. ${net.name} 작성 창에 첨부하세요.${cut}`);
    }
  }

  function setReady(value) {
    ready = value;
    document.querySelectorAll("#share-sheet [data-needs-image]").forEach((b) => { b.disabled = !value; });
    $("share-more").hidden = !value || !hasShareSheet(value.file);
  }

  async function draw(hint = "") {
    const id = ++run;
    setReady(null);
    say(hint);
    document.querySelectorAll("#share-formats button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.format === format)));
    $("share-preview").classList.toggle("story", format === "story");
    try {
      const made = await render(look, format);
      if (id !== run) return;
      URL.revokeObjectURL(previewUrl);
      previewUrl = URL.createObjectURL(made.file);
      $("share-image").src = previewUrl;
      $("share-image").hidden = false;
      setReady(made);
      if (pendingEmailTo) {
        const to = pendingEmailTo;
        pendingEmailTo = "";
        sendEmail(to);
      }
    } catch (err) {
      if (id === run) {
        say(err.message);
        if (pendingEmailTo) {
          const to = pendingEmailTo;
          pendingEmailTo = "";
          sendEmail(to);
        }
      }
    }
  }

  function open(target, options = {}) {
    look = { photo: target.photo || "", cutout: target.cutout || "", box: target.box, room: ROOM_URL.test(target.room || "") ? target.room : "", items: target.items || [], sketch: target.sketch || "", kind: target.kind || "look", title: target.title || "" };
    $("share-sketch-row").hidden = !look.sketch || look.kind === "sketch";
    $("share-sketch").checked = true;
    format = options.format === "story" ? "story" : "feed";
    const custom = typeof options.caption === "string" ? options.caption.replace(/\r\n/g, "\n").trim().slice(0, 800) : "";
    $("share-image").hidden = true;
    $("share-caption").value = custom || defaultCaption(look.items, look);
    const emailInput = $("share-email-to");
    if (emailInput) {
      let saved = "";
      try { saved = localStorage.getItem(EMAIL_STORAGE_KEY) || ""; } catch {}
      emailInput.value = options.emailTo || saved;
    }
    pendingEmailTo = options.autoEmail && options.emailTo ? options.emailTo : "";
    if (!$("share-sheet").open) $("share-sheet").showModal();
    if (!look.photo && !look.cutout) {
      setReady(null);
      say("텍스트와 구매 링크로 이메일을 보낼 수 있습니다.");
      if (pendingEmailTo) {
        const to = pendingEmailTo;
        pendingEmailTo = "";
        sendEmail(to);
      }
      return;
    }
    const hint = options.network && NETWORKS[options.network]
      ? `${NETWORKS[options.network].name} 버튼을 눌러 바로 공유하세요.`
      : "";
    draw(hint);
  }

  function emailLook(target, to, note) {
    open(target || { items: [] }, { caption: note || "", emailTo: to || "", autoEmail: Boolean(to) });
  }

  function setEmailConfigured(on) {
    emailConfigured = on === true;
  }

  function wire() {
    $("share-sketch").addEventListener("change", () => draw());
    document.querySelectorAll("#share-formats button").forEach((b) =>
      b.addEventListener("click", () => {
        if (b.dataset.format === format) return;
        format = b.dataset.format;
        draw();
      })
    );
    document.querySelectorAll("#share-sheet [data-network]").forEach((b) => b.addEventListener("click", () => shareTo(b.dataset.network)));
    $("share-save").addEventListener("click", () => {
      if (!ready) return;
      download(ready.file);
      say("이미지를 저장했습니다.");
    });
    $("share-copy").addEventListener("click", async () => {
      const text = $("share-caption").value.trim();
      if (!text) {
        say("복사할 문구가 없습니다.");
        return;
      }
      say((await copyText(text)) ? "문구를 복사했습니다." : "복사하지 못했습니다. 문구를 길게 눌러 복사해 주세요.");
    });
    $("share-more").addEventListener("click", async () => {
      if (!ready) return;
      const text = $("share-caption").value.trim();
      if (!(await systemShare(text ? { files: [ready.file], text } : { files: [ready.file] }))) say(SHARE_FAILED);
    });
    const emailForm = $("share-email-form");
    if (emailForm) {
      emailForm.addEventListener("submit", (e) => {
        e.preventDefault();
        sendEmail();
      });
    }
    $("share-sheet").addEventListener("close", () => {
      run++;
      pendingEmailTo = "";
      setReady(null);
      URL.revokeObjectURL(previewUrl);
      previewUrl = "";
      $("share-image").removeAttribute("src");
    });
  }

  document.addEventListener("DOMContentLoaded", wire);
  window.AtelierShare = { open, emailLook, setEmailConfigured, fitCaption, cost };
})();
