/* Design studio: season trends -> several sketches -> draw, pin and speak the changes -> wear it -> share it.
   Sketches and drawings stay in this browser; the server only sees them while it works on them. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const W = 960;
  const H = 1280;
  const MAX_SKETCHES = 8;
  const MAX_VERSIONS = 8;
  const MAX_PINS = 12;
  const BASICS = ["#14171b", "#ffffff", "#8a9099", "#c9a27a", "#6b4a35", "#1f2f54", "#b3202c", "#d9a53a"];
  const HEX = /^#[0-9a-f]{6}$/;
  const STAGES = ["trend", "pick", "edit"];

  let host = null;
  const st = {
    open: false,
    stage: "trend",
    board: null,
    boardRun: 0,
    colors: new Set(), // hex
    designs: new Set(), // title
    reference: "",
    sketches: [], // { id, status, concept, error, v, versions: [{ image, title, point, pieces, garments? }] }
    active: "",
    strokes: [],
    redo: [],
    pins: [], // { n, x, y, text }
    tool: "pen",
    color: "#b3202c",
    size: 10,
    busy: null, // { label, ctrl }
    drawing: 0, // sketches still being drawn
  };
  let worn = []; // designs that were turned into garments: { key, title, image, pieces }

  const uid = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const sketch = () => st.sketches.find((s) => s.id === st.active) || null;
  const version = (s = sketch()) => (s && s.versions[s.v]) || null;
  const ready = () => st.sketches.filter((s) => s.versions.length);
  const numberOf = (s) => st.sketches.indexOf(s) + 1;
  const hasMarks = () => st.strokes.some((k) => k.tool !== "eraser") || st.pins.some((p) => p.text);

  /* ---------- open, close, steps ---------- */

  function open(options = {}) {
    if (!st.open) {
      st.open = true;
      $("studio").hidden = false;
      document.body.classList.add("designing");
      host.stage(false);
    }
    if (options.brief) $("st-brief").value = options.brief;
    if (options.stage) go(options.stage);
    else render();
    // The default trends differ for women and men, so they follow the person on stage.
    const other = st.board && !st.board.query && (st.board.who || "") !== who();
    if (options.query !== undefined || !st.board || other) loadBoard(options.query || "");
    else if (boardStale) renderBoard();
    boardStale = false;
    changed();
  }

  function close() {
    if (!st.open) return;
    st.open = false;
    closePin();
    $("studio").hidden = true;
    document.body.classList.remove("designing");
    host.stage(true);
    changed();
  }

  const who = () => host.appearance().gender_presentation || "";

  function can(stage) {
    return stage === "trend" || (stage === "pick" && st.sketches.length > 0) || (stage === "edit" && Boolean(version()));
  }

  function go(stage) {
    if (!can(stage)) return;
    st.stage = stage;
    closePin();
    render();
    $("studio-body").scrollTop = 0;
    changed();
  }

  function render() {
    $("studio").dataset.stage = st.stage;
    document.querySelectorAll("#st-steps button").forEach((b) => {
      b.setAttribute("aria-current", b.dataset.stage === st.stage ? "step" : "false");
      b.disabled = !can(b.dataset.stage);
    });
    renderChosen();
    renderPick();
    renderEdit();
  }

  /* Anything the stylist should know about: the state, and what the page looks like right now. */
  let frameTimer = 0;
  function changed(frame = true, keep = true) {
    if (keep) save();
    host.context();
    clearTimeout(frameTimer);
    if (frame && host.live()) frameTimer = setTimeout(() => host.frame(), 500);
  }

  /* ---------- step 1: trends and brief ---------- */

  async function loadBoard(query) {
    const run = ++st.boardRun;
    const { el } = host;
    $("st-query").value = query;
    $("st-board-body").replaceChildren(el("div", { class: "busy" }, el("i"), el("p", {}, query ? `'${query}' 트렌드를 찾고 있습니다` : "다음 시즌 트렌드를 찾고 있습니다")));
    try {
      const board = await host.post("/api/design/board", { query, appearance: host.appearance() });
      if (run !== st.boardRun) return null;
      st.board = { ...board, query, who: who() };
      st.colors.clear();
      st.designs.clear();
      renderBoard();
      renderChosen();
      renderPalette();
      changed(false);
      return board;
    } catch (err) {
      if (run !== st.boardRun) return null;
      $("st-board-body").replaceChildren(
        el("p", { class: "err" }, err.message),
        el("button", { type: "button", class: "btn sm", on: { click: () => loadBoard(query) } }, "다시 찾기")
      );
      return null;
    }
  }

  function toggle(set, value, button) {
    if (set.has(value)) set.delete(value);
    else set.add(value);
    button.setAttribute("aria-pressed", String(set.has(value)));
    if (set === st.colors && set.has(value)) st.color = value;
    renderChosen();
    renderPalette();
    changed(false);
  }

  function renderBoard() {
    const { el } = host;
    const b = st.board;
    if (!b) return;
    $("st-year").textContent = `${b.year} 트렌드`;
    const pictures = [];
    const cards = b.designs.map((d) => {
      const img = el("img", { alt: "", hidden: "" });
      pictures.push([d, img]);
      const btn = el(
        "button",
        { type: "button", class: "st-element", "aria-pressed": String(st.designs.has(d.title)) },
        el("span", { class: "st-element-art" }, img),
        el("strong", {}, d.title),
        el("small", {}, d.note)
      );
      btn.addEventListener("click", () => toggle(st.designs, d.title, btn));
      return btn;
    });
    $("st-board-body").replaceChildren(
      el("p", { class: "st-headline" }, b.headline),
      el("h3", {}, "컬러"),
      el(
        "div",
        { class: "st-colors" },
        ...b.colors.map((c) => {
          const chip = el("span", { class: "st-chip" });
          chip.style.backgroundColor = c.hex;
          const btn = el("button", { type: "button", class: "st-color", "aria-pressed": String(st.colors.has(c.hex)) }, chip, el("strong", {}, c.name), el("small", {}, c.note));
          btn.addEventListener("click", () => toggle(st.colors, c.hex, btn));
          return btn;
        })
      ),
      el("h3", {}, "디자인"),
      el("div", { class: "st-elements" }, ...cards),
      ...(b.sources.length
        ? [el("p", { class: "sources" }, "출처 ", ...b.sources.map((s) => ({ ...s, url: host.safeUrl(s.url) })).filter((s) => s.url).map((s) => el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.title)))]
        : [])
    );
    for (const [d, img] of pictures) {
      if (!d.visual) continue;
      const show = (src) => {
        img.src = src;
        img.hidden = false;
      };
      if (d.image) show(d.image);
      else {
        host.post("/api/design/element", { title: d.title, visual: d.visual }).then(
          (r) => {
            if (!host.safeImage(r.image)) return;
            d.image = r.image;
            show(r.image);
          },
          () => img.parentElement.classList.add("none")
        );
      }
    }
  }

  function renderChosen() {
    const { el } = host;
    const b = st.board;
    const chips = [];
    for (const c of (b && b.colors) || []) {
      if (!st.colors.has(c.hex)) continue;
      const dot = el("i");
      dot.style.backgroundColor = c.hex;
      chips.push(el("span", {}, dot, c.name));
    }
    for (const d of (b && b.designs) || []) if (st.designs.has(d.title)) chips.push(el("span", {}, d.title));
    $("st-chosen").replaceChildren(...chips);
    $("st-chosen").hidden = !chips.length;
    $("st-ref").hidden = !st.reference;
    if (st.reference) $("st-ref-img").src = st.reference;
    $("st-draw").textContent = st.reference ? "이 시안으로 4장 발전시키기" : "시안 4장 그리기";
    $("st-draw").disabled = st.drawing > 0;
  }

  /* ---------- step 2: sketches ---------- */

  function addSketch(props) {
    const s = { id: uid(), status: "ready", concept: null, error: "", v: 0, versions: [], ...props };
    st.sketches.push(s);
    while (st.sketches.length > MAX_SKETCHES) {
      const drop = st.sketches.findIndex((x) => x.id !== st.active && x.status !== "drawing");
      if (drop < 0) break;
      st.sketches.splice(drop, 1);
    }
    return s;
  }

  const cleanVersion = (r) => {
    if (!r || !host.safeImage(r.image) || !Array.isArray(r.pieces) || !r.pieces.length) throw new Error("시안을 받지 못했습니다. 다시 시도해 주세요.");
    return { image: r.image, title: String(r.title || "시안").slice(0, 24), point: String(r.point || "").slice(0, 90), pieces: r.pieces };
  };

  async function drawOne(s, reference) {
    s.status = "drawing";
    s.error = "";
    st.drawing++;
    renderPick();
    try {
      s.versions = [cleanVersion(await host.post("/api/design/sketch", { concept: s.concept, reference }))];
      s.v = 0;
      s.status = "ready";
    } catch (err) {
      s.status = "failed";
      s.error = err.message;
    }
    st.drawing--;
    if (st.sketches.includes(s)) render();
    return s.status === "ready";
  }

  let drawRun = 0; // a new number stops sketches that were asked for before everything was cleared

  /* Returns how many sketches were finished. */
  async function drawSketches(brief, count = 4) {
    const text = (brief === undefined ? $("st-brief").value : brief).trim();
    const b = st.board;
    const colors = ((b && b.colors) || []).filter((c) => st.colors.has(c.hex)).map(({ name, hex }) => ({ name, hex }));
    const designs = ((b && b.designs) || []).filter((d) => st.designs.has(d.title)).map(({ title, visual }) => ({ title, visual }));
    if (!text && !colors.length && !designs.length && !st.reference) {
      host.toast("만들고 싶은 옷을 적거나 트렌드를 골라 주세요.");
      $("st-brief").focus();
      return 0;
    }
    if (st.drawing) {
      host.toast("지금 그리는 시안이 끝나면 다시 눌러 주세요.");
      return 0;
    }
    if (occupied()) return 0;
    if (brief !== undefined) $("st-brief").value = text;
    // The customer's own design stays first in line next to its variations.
    const own = st.sketches.filter((s) => s.own);
    st.sketches = own;
    st.active = own.some((s) => s.id === st.active) ? st.active : "";
    clearMarks();
    const slots = Array.from({ length: count }, () => addSketch({ status: "drawing" }));
    st.drawing++;
    st.stage = "pick";
    render();
    $("studio-body").scrollTop = 0;
    const reference = st.reference;
    const run = drawRun;
    let made = [];
    try {
      const res = await host.post("/api/design/concepts", { brief: text, colors, designs, count, reference, appearance: host.appearance() });
      made = Array.isArray(res.concepts) ? res.concepts : [];
      if (!made.length) throw new Error("시안 방향을 잡지 못했습니다. 조금 더 구체적으로 적어 주세요.");
    } catch (err) {
      st.drawing--;
      st.sketches = st.sketches.filter((s) => !slots.includes(s));
      if (!st.sketches.length) st.stage = "trend";
      render();
      host.toast(err.message);
      return 0;
    }
    st.drawing--;
    if (run !== drawRun) return 0;
    slots.forEach((s, i) => { s.concept = made[i] || null; });
    st.sketches = st.sketches.filter((s) => s.own || s.concept);
    const done = await Promise.all(slots.filter((s) => s.concept).map((s) => drawOne(s, reference)));
    changed();
    const ok = done.filter(Boolean).length;
    if (!ok) host.toast("시안을 그리지 못했습니다. 잠시 후 다시 시도해 주세요.");
    return ok;
  }

  // One piece of work at a time: its result belongs to the sketch it was started on.
  function occupied(s = null) {
    if (!st.busy || (s && s.id === st.active)) return false;
    host.toast("지금 하는 작업이 끝나거나 취소한 뒤에 다시 눌러 주세요.");
    return true;
  }

  function choose(s) {
    if (!s || !s.versions.length || occupied(s)) return false;
    if (st.active !== s.id) {
      st.active = s.id;
      clearMarks();
    }
    go("edit");
    return true;
  }

  function renderPick() {
    const { el } = host;
    $("st-grid").replaceChildren(
      ...st.sketches.map((s) => {
        const v = version(s);
        const n = numberOf(s);
        if (!v) {
          const failed = s.status === "failed";
          return el(
            "div",
            { class: `st-card ${failed ? "failed" : "drawing"}` },
            el("div", { class: "st-paper" }, failed
              ? el("div", { class: "st-fail" }, el("p", {}, s.error), el("button", { type: "button", class: "btn sm", on: { click: () => drawOne(s, st.reference).then(() => changed()) } }, "다시 그리기"))
              : el("p", { class: "st-wait" }, s.concept ? "그리는 중" : "방향 잡는 중")),
            el("strong", {}, s.concept ? s.concept.title : `시안 ${n}`),
            el("small", {}, s.concept ? s.concept.point : "")
          );
        }
        return el(
          "button",
          { type: "button", class: "st-card", "aria-label": `${n}번 시안 ${v.title} 고르기`, on: { click: () => choose(s) } },
          el("div", { class: "st-paper" }, el("img", { src: v.image, alt: "" }), el("b", {}, String(n))),
          el("strong", {}, v.title),
          el("small", {}, v.point)
        );
      })
    );
    $("st-again").disabled = st.drawing > 0;
  }

  /* ---------- step 3: board ---------- */

  const ink = () => $("st-ink");
  const settled = document.createElement("canvas"); // every finished stroke, so a long drawing stays fast
  settled.width = W;
  settled.height = H;
  let current = null;

  function paint(ctx, k) {
    const { pts } = k;
    if (!pts.length) return;
    ctx.save();
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = ctx.fillStyle = k.color;
    if (k.tool === "eraser") ctx.globalCompositeOperation = "destination-out";
    if (k.tool === "marker") ctx.globalAlpha = 0.55;
    if (pts.length === 1) {
      ctx.beginPath();
      ctx.arc(pts[0].x, pts[0].y, (k.size * (k.tool === "pen" ? pts[0].p : 1)) / 2, 0, Math.PI * 2);
      ctx.fill();
    } else if (k.tool === "pen" && pts.some((q) => q.p !== 1)) {
      for (let i = 1; i < pts.length; i++) {
        ctx.lineWidth = Math.max(1, (k.size * (pts[i - 1].p + pts[i].p)) / 2);
        ctx.beginPath();
        ctx.moveTo(pts[i - 1].x, pts[i - 1].y);
        ctx.lineTo(pts[i].x, pts[i].y);
        ctx.stroke();
      }
    } else {
      // One path per stroke keeps the marker evenly transparent where it crosses itself.
      ctx.lineWidth = k.size;
      ctx.beginPath();
      ctx.moveTo(pts[0].x, pts[0].y);
      for (let i = 1; i < pts.length - 1; i++) ctx.quadraticCurveTo(pts[i].x, pts[i].y, (pts[i].x + pts[i + 1].x) / 2, (pts[i].y + pts[i + 1].y) / 2);
      const end = pts[pts.length - 1];
      ctx.lineTo(end.x, end.y);
      ctx.stroke();
    }
    ctx.restore();
  }

  function settle() {
    const ctx = settled.getContext("2d");
    ctx.clearRect(0, 0, W, H);
    for (const k of st.strokes) paint(ctx, k);
    repaint();
  }

  function repaint() {
    const ctx = ink().getContext("2d");
    ctx.clearRect(0, 0, W, H);
    ctx.drawImage(settled, 0, 0);
    if (current) paint(ctx, current);
  }

  const spot = (e) => {
    const r = ink().getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };

  function wireBoard() {
    const c = ink();
    c.width = W;
    c.height = H;
    let pointer = null;
    c.addEventListener("pointerdown", (e) => {
      if (pointer !== null || st.busy || (e.pointerType === "mouse" && e.button !== 0)) return;
      e.preventDefault();
      const at = spot(e);
      if (st.tool === "pin") return addPin(at);
      if (st.tool === "pick") return pickColor(at);
      closePin();
      pointer = e.pointerId;
      c.setPointerCapture(pointer);
      current = { tool: st.tool, color: st.color, size: st.tool === "pen" ? st.size : st.size * 3, pts: [{ ...at, p: pressure(e) }] };
      repaint();
    });
    c.addEventListener("pointermove", (e) => {
      if (e.pointerId !== pointer || !current) return;
      const batch = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
      for (const m of batch.length ? batch : [e]) {
        const at = spot(m);
        const last = current.pts[current.pts.length - 1];
        if (Math.hypot(at.x - last.x, at.y - last.y) > 1.5) current.pts.push({ ...at, p: pressure(m) });
      }
      repaint();
    });
    const finish = (e) => {
      if (e.pointerId !== pointer) return;
      pointer = null;
      if (!current) return;
      const k = current;
      current = null;
      if (e.type === "pointercancel") return repaint();
      st.strokes.push(k);
      st.redo = [];
      paint(settled.getContext("2d"), k);
      repaint();
      renderTools();
      changed(true, false);
    };
    c.addEventListener("pointerup", finish);
    c.addEventListener("pointercancel", finish);
  }

  // Only a stylus reports real pressure; a mouse always says 0.5.
  const pressure = (e) => (e.pointerType === "pen" && e.pressure > 0 ? 0.4 + e.pressure * 1.2 : 1);

  async function pickColor(at) {
    const v = version();
    if (!v) return;
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(await picture(v), 0, 0, W, H);
    ctx.drawImage(settled, 0, 0);
    const [r, g, b] = ctx.getImageData(Math.min(W - 1, Math.max(0, Math.round(at.x))), Math.min(H - 1, Math.max(0, Math.round(at.y))), 1, 1).data;
    setColor(`#${[r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("")}`);
    setTool("pen");
  }

  function undo() {
    if (st.busy || !st.strokes.length) return;
    st.redo.push(st.strokes.pop());
    settle();
    renderTools();
    changed();
  }

  function redo() {
    if (st.busy || !st.redo.length) return;
    st.strokes.push(st.redo.pop());
    settle();
    renderTools();
    changed();
  }

  function clearMarks() {
    st.strokes = [];
    st.redo = [];
    st.pins = [];
    $("st-comment").value = "";
    closePin();
    settle();
  }

  /* ---------- pins ---------- */

  let openPin = null;

  function addPin(at) {
    if (openPin && !openPin.text && !$("st-pin-text").value.trim()) {
      // Tapping again before typing just moves the pin.
      openPin.x = at.x;
      openPin.y = at.y;
      return editPin(openPin);
    }
    closePin();
    if (st.pins.length >= MAX_PINS) return host.toast(`코멘트는 ${MAX_PINS}개까지 남길 수 있습니다.`);
    const pin = { n: st.pins.reduce((m, p) => Math.max(m, p.n), 0) + 1, x: at.x, y: at.y, text: "" };
    st.pins.push(pin);
    editPin(pin);
  }

  function editPin(pin) {
    if (st.busy) return;
    if (openPin && openPin !== pin) closePin();
    openPin = pin;
    renderPins();
    const pop = $("st-pin-pop");
    pop.hidden = false;
    const wide = (pop.offsetWidth / $("st-sheet").offsetWidth) * 100;
    pop.style.left = `${Math.max(1, Math.min(99 - wide, (pin.x / W) * 100 - 14))}%`;
    pop.style.top = pin.y > H * 0.78 ? "auto" : `${(pin.y / H) * 100 + 4}%`;
    pop.style.bottom = pin.y > H * 0.78 ? `${100 - (pin.y / H) * 100 + 4}%` : "auto";
    $("st-pin-n").textContent = String(pin.n);
    $("st-pin-text").value = pin.text;
    $("st-pin-text").focus({ preventScroll: true });
  }

  /* Closing keeps what was typed; an empty pin disappears. */
  function closePin() {
    const pin = openPin;
    openPin = null;
    $("st-pin-pop").hidden = true;
    if (!pin) return;
    pin.text = $("st-pin-text").value.trim().slice(0, 200);
    if (!pin.text) st.pins = st.pins.filter((p) => p !== pin);
    renderPins();
    renderTools();
    changed();
  }

  function removePin(pin) {
    if (st.busy) return;
    if (openPin === pin) {
      openPin = null;
      $("st-pin-pop").hidden = true;
    }
    st.pins = st.pins.filter((p) => p !== pin);
    renderPins();
    renderTools();
    changed();
  }

  function renderPins() {
    const { el, icon } = host;
    $("st-pins").replaceChildren(
      ...st.pins.map((p) => {
        const b = el("button", { type: "button", class: "st-pin", "aria-label": `${p.n}번 코멘트 ${p.text || "작성 중"}`, on: { click: () => editPin(p) } }, String(p.n));
        b.style.left = `${(p.x / W) * 100}%`;
        b.style.top = `${(p.y / H) * 100}%`;
        return b;
      })
    );
    $("st-notes").replaceChildren(
      ...st.pins.filter((p) => p.text).map((p) =>
        el("li", {}, el("b", {}, String(p.n)), el("button", { type: "button", class: "st-note", on: { click: () => editPin(p) } }, p.text),
          el("button", { type: "button", class: "st-note-x", "aria-label": `${p.n}번 코멘트 지우기`, on: { click: () => removePin(p) } }, icon("close")))
      )
    );
  }

  /* ---------- tools and palette ---------- */

  function setTool(tool) {
    closePin();
    st.tool = tool;
    renderTools();
  }

  function setColor(hex) {
    st.color = hex;
    if (st.tool !== "pen" && st.tool !== "marker") st.tool = "pen";
    renderPalette();
    renderTools();
  }

  function renderPalette() {
    const { el } = host;
    const trend = ((st.board && st.board.colors) || []).map((c) => c.hex);
    const list = [...new Set([...trend.filter((c) => st.colors.has(c)), ...trend, ...BASICS])];
    const own = !list.includes(st.color);
    $("st-palette").replaceChildren(
      ...(own ? [st.color, ...list] : list).map((hex) => {
        const named = ((st.board && st.board.colors) || []).find((c) => c.hex === hex);
        const b = el("button", { type: "button", "aria-label": named ? named.name : `색 ${hex}`, title: named ? named.name : hex, "aria-pressed": String(st.color === hex), on: { click: () => setColor(hex) } });
        b.style.backgroundColor = hex;
        return b;
      })
    );
    $("st-custom").value = st.color;
  }

  function renderTools() {
    document.querySelectorAll("#st-tools [data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === st.tool)));
    $("st-sheet").dataset.tool = st.tool;
    $("st-undo").disabled = !st.strokes.length || Boolean(st.busy);
    $("st-redo").disabled = !st.redo.length || Boolean(st.busy);
    $("st-clear").disabled = (!st.strokes.length && !st.pins.length) || Boolean(st.busy);
    const wish = hasMarks() || $("st-comment").value.trim();
    const blank = Boolean(version() && version().blank);
    $("st-apply").textContent = blank ? "시안으로 다듬기" : "수정 반영";
    $("st-apply").disabled = !wish || Boolean(st.busy);
    $("st-apply").classList.toggle("solid", Boolean(wish));
    // On a phone the apply button takes the bottom bar while there is something to apply.
    $("st-apply-bar").textContent = $("st-apply").textContent;
    $("st-apply-bar").disabled = $("st-apply").disabled;
    $("st-apply-bar").hidden = !wish;
    $("st-wear").classList.toggle("solid", !wish);
    $("st-wear").disabled = $("st-share").disabled = Boolean(st.busy) || blank;
  }

  function renderEdit() {
    const { el } = host;
    const s = sketch();
    const v = version();
    if (!v) return;
    const base = $("st-base");
    if (base.src !== v.image) base.src = v.image;
    $("st-name").textContent = v.title;
    $("st-point").textContent = v.point;
    $("st-point").hidden = !v.point;
    $("st-pieces").replaceChildren(...v.pieces.map((p) => el("span", {}, p.name)));
    $("st-strip").replaceChildren(
      ...ready().map((x) =>
        el("button", { type: "button", "aria-pressed": String(x === s), "aria-label": `${numberOf(x)}번 시안 ${version(x).title}`, on: { click: () => !st.busy && choose(x) } }, el("img", { src: version(x).image, alt: "" }), el("b", {}, String(numberOf(x))))
      )
    );
    $("st-strip").hidden = ready().length < 2;
    $("st-versions").replaceChildren(
      ...s.versions.map((x, i) =>
        el("button", { type: "button", "aria-pressed": String(i === s.v), "aria-label": i ? `수정 ${i}` : "처음 시안", on: { click: () => showVersion(i) } }, el("img", { src: x.image, alt: "" }), el("span", {}, i ? `수정 ${i}` : "처음"))
      )
    );
    $("st-history").hidden = s.versions.length < 2;
    renderPins();
    renderPalette();
    renderTools();
    renderBusy();
  }

  function showVersion(i) {
    const s = sketch();
    if (!s || st.busy || i < 0 || i >= s.versions.length || i === s.v) return false;
    s.v = i;
    clearMarks();
    render();
    changed();
    return true;
  }

  function setBusy(label, ctrl) {
    st.busy = label ? { label, ctrl } : null;
    renderBusy();
    renderTools();
  }

  function renderBusy() {
    $("st-comment").readOnly = Boolean(st.busy); // what is typed now would not be part of this edit
    $("st-busy").hidden = !st.busy;
    if (st.busy) $("st-busy-text").textContent = st.busy.label;
    $("st-sheet").classList.toggle("working", Boolean(st.busy));
  }

  /* ---------- pictures ---------- */

  const pictures = new WeakMap();
  function picture(v) {
    let p = pictures.get(v);
    if (!p) {
      const img = new Image();
      img.src = v.image;
      p = img.decode().then(() => img);
      p.catch(() => pictures.delete(v));
      pictures.set(v, p);
    }
    return p;
  }

  async function marked(v) {
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    const ctx = c.getContext("2d");
    ctx.drawImage(await picture(v), 0, 0, W, H);
    ctx.drawImage(settled, 0, 0);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = "700 30px Pretendard, sans-serif";
    for (const p of st.pins) {
      if (!p.text) continue;
      ctx.fillStyle = "#14171b";
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.arc(p.x, p.y, 26, 0, Math.PI * 2);
      ctx.stroke();
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.fillText(String(p.n), p.x, p.y + 2);
    }
    return c;
  }

  /* What the stylist sees: the marked-up sketch, or all sketches side by side with their numbers. */
  async function frame() {
    if (!st.open) return "";
    if (st.stage === "edit" && version()) {
      const full = await marked(version());
      const c = document.createElement("canvas");
      c.width = 576;
      c.height = 768;
      c.getContext("2d").drawImage(full, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.85);
    }
    const list = ready().slice(0, 8);
    if (st.stage !== "pick" || !list.length) return "";
    const cols = Math.min(4, list.length);
    const rows = Math.ceil(list.length / cols);
    const c = document.createElement("canvas");
    c.width = cols * 256;
    c.height = rows * 342;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.font = "700 28px Pretendard, sans-serif";
    for (const [i, s] of list.entries()) {
      const x = (i % cols) * 256;
      const y = Math.floor(i / cols) * 342;
      ctx.drawImage(await picture(version(s)), x, y, 256, 342);
      ctx.fillStyle = "#14171b";
      ctx.fillText(String(numberOf(s)), x + 12, y + 34);
    }
    return c.toDataURL("image/jpeg", 0.85);
  }

  /* ---------- actions ---------- */

  async function apply(spoken = "") {
    closePin();
    const s = sketch();
    const v = version();
    if (!s || !v) return { ok: false, detail: "고른 시안이 없습니다." };
    if (st.busy) return { ok: false, detail: "다른 작업이 진행 중입니다." };
    const comment = [$("st-comment").value.trim(), spoken.trim()].filter(Boolean).join(". ").slice(0, 600);
    const colors = [...new Set(st.strokes.filter((k) => k.tool !== "eraser").map((k) => k.color))];
    const pins = st.pins.filter((p) => p.text).map(({ n, text }) => ({ n, text }));
    if (!comment && !colors.length && !pins.length) {
      host.toast("그림을 그리거나 바꾸고 싶은 점을 적어 주세요.");
      return { ok: false, detail: "바꿀 내용이 없습니다." };
    }
    const ctrl = new AbortController();
    setBusy(v.blank ? "그린 그림을 시안으로 다듬는 중" : "그림과 코멘트를 시안에 반영하는 중", ctrl);
    host.context();
    try {
      const art = colors.length || pins.length ? (await marked(v)).toDataURL("image/jpeg", 0.92) : "";
      const r = await host.post("/api/design/revise", { image: await asJpeg(v), marked: art, comment, pins, colors, pieces: v.blank ? [] : v.pieces, title: v.blank ? "" : v.title }, ctrl.signal);
      const next = cleanVersion(r);
      const missing = Array.isArray(r.missing) ? r.missing.map((m) => String(m).slice(0, 120)) : [];
      // Going back and editing starts a new line from there.
      s.versions = v.blank ? [next] : [...s.versions.slice(0, s.v + 1), next];
      if (s.versions.length > MAX_VERSIONS) s.versions.splice(1, s.versions.length - MAX_VERSIONS);
      s.v = s.versions.length - 1;
      clearMarks();
      $("st-comment").value = missing.join("\n");
      setBusy("");
      render();
      host.toast(missing.length ? "일부는 반영되지 않아 코멘트에 남겨 두었습니다." : next.point || "수정했습니다.");
      changed();
      return { ok: true, title: next.title, summary: next.point, missing };
    } catch (err) {
      setBusy("");
      if (err.name === "AbortError") return { ok: false, cancelled: true, detail: "고객이 취소했습니다." };
      host.toast(err.message);
      return { ok: false, detail: err.message };
    }
  }

  // The blank croquis is a site asset; everything else already is a data URL.
  async function asJpeg(v) {
    if (v.image.startsWith("data:")) return v.image;
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    c.getContext("2d").drawImage(await picture(v), 0, 0, W, H);
    return c.toDataURL("image/jpeg", 0.92);
  }

  async function wear() {
    closePin();
    const s = sketch();
    const v = version();
    if (!s || !v || v.blank) return { ok: false, detail: "고른 시안이 없습니다." };
    if (st.busy) return { ok: false, detail: "다른 작업이 진행 중입니다." };
    const key = `${s.id}.${s.versions.length}.${s.v}`;
    if (!v.garments) {
      const ctrl = new AbortController();
      const total = v.pieces.length;
      let done = 0;
      const label = () => (total > 1 ? `실제 옷으로 만드는 중 ${done}/${total}` : "실제 옷으로 만드는 중");
      setBusy(label(), ctrl);
      const image = await asJpeg(v);
      const made = await Promise.allSettled(
        v.pieces.map(async (piece) => {
          const g = await host.post("/api/design/garment", { image, piece }, ctrl.signal);
          if (!host.safeImage(g.image) || !host.safeImage(g.cutout)) throw new Error("옷 이미지를 받지 못했습니다.");
          done++;
          if (st.busy) setBusy(label(), ctrl);
          return g;
        })
      );
      setBusy("");
      if (ctrl.signal.aborted) return { ok: false, cancelled: true, detail: "고객이 취소했습니다." };
      const good = made.filter((m) => m.status === "fulfilled").map((m) => m.value);
      if (!good.length) {
        const detail = made[0].reason.message;
        host.toast(detail);
        return { ok: false, detail };
      }
      const lost = v.pieces.filter((_, i) => made[i].status === "rejected").map((p) => p.name);
      if (lost.length) host.toast(`만들지 못한 옷: ${lost.join(", ")}. 입어보기를 다시 누르면 이어서 만듭니다.`);
      const items = good.map((g, i) => ({
        ...g,
        id: `design-${uid()}-${i}`,
        mine: true,
        brand: "내 디자인",
        price: "",
        retailer: "",
        page: "",
        designKey: key,
        ...(g.category === "outer" ? { style: g.closed ? "closed" : "open" } : {}),
      }));
      if (!lost.length) v.garments = items;
      remember({ key, title: v.title, image: v.image, pieces: v.pieces });
      close();
      return host.wear(items, s.id);
    }
    remember({ key, title: v.title, image: v.image, pieces: v.pieces });
    close();
    return host.wear(v.garments, s.id);
  }

  function remember(entry) {
    worn = [entry, ...worn.filter((x) => x.key !== entry.key)].slice(0, 12);
    host.store("studio_worn", worn);
  }

  const designOf = (key) => worn.find((x) => x.key === key) || null;

  /* From the fitting back to the drawing board. */
  function reopen(key) {
    const entry = designOf(key);
    if (!entry) return;
    let s = st.sketches.find((x) => x.versions.some((v) => v.image === entry.image));
    if (!s) s = addSketch({ own: true, versions: [{ image: entry.image, title: entry.title, point: "", pieces: entry.pieces }] });
    if (occupied(s)) return;
    s.v = Math.max(0, s.versions.findIndex((v) => v.image === entry.image));
    if (st.active !== s.id) clearMarks();
    st.active = s.id;
    open({ stage: "edit" });
  }

  function share(options = {}) {
    const v = version();
    if (!v || v.blank) {
      host.toast("먼저 시안을 하나 골라 주세요.");
      return false;
    }
    host.share({ photo: v.image, items: v.pieces.map((p) => ({ name: p.name, brand: "" })), kind: "sketch", title: v.title }, options);
    return true;
  }

  async function upload(file) {
    if (!file || !file.type.startsWith("image/") || occupied()) return;
    if (!st.open) open();
    const run = ++uploadRun;
    let image;
    try {
      image = await host.shrink(file);
    } catch {
      host.toast("읽을 수 없는 이미지입니다. JPG나 PNG로 다시 시도해 주세요.");
      return;
    }
    host.toast("올린 시안을 읽고 있습니다.");
    $("st-upload").classList.add("reading");
    try {
      const v = cleanVersion(await host.post("/api/design/read", { image }));
      if (run !== uploadRun) return;
      st.reference = v.image;
      const s = addSketch({ own: true, versions: [v] });
      st.sketches = [s, ...st.sketches.filter((x) => x !== s)];
      if (!choose(s)) return render();
      host.toast("올린 시안입니다. 바로 그리거나, 트렌드 단계에서 4장으로 발전시킬 수 있습니다.");
    } catch (err) {
      if (run === uploadRun) host.toast(err.message);
    } finally {
      if (run === uploadRun) $("st-upload").classList.remove("reading");
    }
  }
  let uploadRun = 0;

  function startBlank() {
    if (occupied()) return;
    const female = host.appearance().gender_presentation === "여성";
    const image = `/assets/studio/croquis_${female ? "f" : "m"}.jpg`;
    let s = st.sketches.find((x) => x.versions[0] && x.versions[0].blank);
    if (s) s.versions = [{ ...s.versions[0], image }];
    else s = addSketch({ own: true, versions: [{ image, title: "빈 종이", point: "팔레트로 옷을 그리면 시안으로 다듬어 드립니다.", pieces: [], blank: true }] });
    s.v = 0;
    choose(s);
  }

  /* ---------- what the live stylist can read and do ---------- */

  function context() {
    if (!st.open && !ready().length) return null;
    const s = sketch();
    const v = version();
    const b = st.board;
    return {
      open: st.open,
      stage: st.stage,
      busy: Boolean(st.busy || st.drawing),
      trend: b ? { year: b.year, colors: b.colors.map((c) => c.name), designs: b.designs.map((d) => d.title) } : null,
      sketches: st.sketches.filter((x) => x.versions.length).map((x) => ({ n: numberOf(x), title: version(x).title, point: version(x).point })),
      selected: v ? { n: numberOf(s), title: v.title, pieces: v.pieces.map((p) => p.name), edits: s.v } : null,
      marks: { strokes: st.strokes.filter((k) => k.tool !== "eraser").length, notes: st.pins.filter((p) => p.text).map((p) => `${p.n}. ${p.text}`) },
    };
  }

  async function command({ action, text = "", number = 0, count = 4, format = "", network = "" }) {
    text = String(text || "").trim().slice(0, 400);
    if (action === "trend") {
      open({ stage: "trend" });
      const b = text ? await loadBoard(text) : st.board || (await loadBoard(""));
      return b
        ? { ok: true, summary: b.headline, colors: b.colors.map((c) => `${c.name}: ${c.note}`), designs: b.designs.map((d) => `${d.title}: ${d.note}`) }
        : { ok: false, detail: "트렌드를 불러오지 못했습니다." };
    }
    if (action === "sketch") {
      if (!st.open) open();
      const n = await drawSketches(text || undefined, Math.min(4, Math.max(1, Number(count) || 4)));
      return n ? { ok: true, sketches: context().sketches } : { ok: false, detail: "시안을 그리지 못했습니다." };
    }
    if (action === "pick") {
      const s = st.sketches[Number(number) - 1];
      if (!s || !s.versions.length) return { ok: false, detail: `${number}번 시안이 없습니다.` };
      if (!st.open) open();
      if (!choose(s)) return { ok: false, detail: "다른 작업이 진행 중입니다." };
      return { ok: true, title: version(s).title, summary: version(s).point };
    }
    if (!version()) {
      const only = ready();
      if (only.length !== 1) return { ok: false, detail: only.length ? "먼저 시안을 하나 골라야 합니다." : "아직 시안이 없습니다." };
      choose(only[0]);
    }
    if (action === "edit") {
      if (!st.open || st.stage !== "edit") open({ stage: "edit" });
      return apply(text);
    }
    if (action === "previous") return showVersion(sketch().v - 1) ? { ok: true, title: version().title } : { ok: false, detail: "이전 버전이 없습니다." };
    if (action === "wear") return wear();
    if (action === "share") return { ok: share({ format, network }) };
    return { ok: false, detail: "알 수 없는 동작입니다." };
  }

  /* ---------- kept in this browser ---------- */

  let saveTimer = 0;
  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      host.store("studio", {
        board: st.board && { ...st.board, at: st.board.at || Date.now(), designs: st.board.designs.map(({ image, ...d }) => d) },
        brief: $("st-brief").value.slice(0, 600),
        colors: [...st.colors],
        designs: [...st.designs],
        reference: st.reference,
        active: st.active,
        sketches: st.sketches
          .filter((s) => s.versions.length)
          .map((s) => ({ id: s.id, own: Boolean(s.own), v: s.v, versions: s.versions.map(({ garments, ...v }) => v) })),
      });
    }, 600);
  }

  async function restore() {
    const kept = await host.load("studio");
    worn = ((await host.load("studio_worn")) || []).filter((w) => w && w.key && host.safeImage(w.image));
    if (!kept || st.sketches.length) return;
    const okImage = (u) => host.safeImage(u) || /^\/assets\/studio\/croquis_[mf]\.jpg$/.test(u);
    st.sketches = (kept.sketches || [])
      .map((s) => ({ status: "ready", concept: null, error: "", ...s, versions: (s.versions || []).filter((v) => v && okImage(v.image) && Array.isArray(v.pieces)) }))
      .filter((s) => s.id && s.versions.length);
    for (const s of st.sketches) s.v = Math.min(Math.max(0, s.v || 0), s.versions.length - 1);
    st.active = st.sketches.some((s) => s.id === kept.active) ? kept.active : "";
    st.reference = host.safeImage(kept.reference) ? kept.reference : "";
    $("st-brief").value = kept.brief || "";
    // Trends are looked up afresh once a week.
    if (kept.board && kept.board.at > Date.now() - 6048e5 && Array.isArray(kept.board.colors) && kept.board.colors.every((c) => HEX.test(c.hex))) {
      st.board = kept.board;
      st.colors = new Set(kept.colors || []);
      st.designs = new Set(kept.designs || []);
      $("st-query").value = kept.board.query || "";
      boardStale = true;
    }
  }
  let boardStale = false;

  function clear() {
    if (st.busy && st.busy.ctrl) st.busy.ctrl.abort();
    uploadRun++;
    $("st-upload").classList.remove("reading");
    st.boardRun++;
    drawRun++;
    close();
    clearTimeout(saveTimer);
    Object.assign(st, { stage: "trend", board: null, reference: "", sketches: [], active: "" });
    st.colors.clear();
    st.designs.clear();
    worn = [];
    $("st-brief").value = "";
    clearMarks();
    host.store("studio", null);
    host.store("studio_worn", null);
  }

  /* ---------- wiring ---------- */

  function attach(api) {
    host = api;
    wireBoard();
    document.querySelectorAll("#st-steps button").forEach((b) => b.addEventListener("click", () => go(b.dataset.stage)));
    $("studio-close").addEventListener("click", close);
    $("studio-voice").addEventListener("click", () => host.voice());
    $("st-query-form").addEventListener("submit", (e) => {
      e.preventDefault();
      loadBoard($("st-query").value.trim());
    });
    $("st-draw").addEventListener("click", () => drawSketches());
    $("st-again").addEventListener("click", () => drawSketches());
    $("st-blank").addEventListener("click", startBlank);
    $("st-file").addEventListener("change", (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      upload(file);
    });
    $("st-ref-x").addEventListener("click", () => {
      st.reference = "";
      renderChosen();
      changed(false);
    });
    $("st-brief").addEventListener("input", save);
    document.querySelectorAll("#st-tools [data-tool]").forEach((b) => b.addEventListener("click", () => setTool(b.dataset.tool)));
    $("st-custom").addEventListener("input", (e) => HEX.test(e.target.value) && setColor(e.target.value));
    $("st-size").addEventListener("input", (e) => { st.size = Number(e.target.value); });
    $("st-undo").addEventListener("click", undo);
    $("st-redo").addEventListener("click", redo);
    $("st-clear").addEventListener("click", () => {
      const comment = $("st-comment").value;
      clearMarks();
      $("st-comment").value = comment;
      renderEdit();
      changed();
    });
    $("st-comment").addEventListener("input", renderTools);
    for (const id of ["st-apply", "st-apply-bar"]) $(id).addEventListener("click", () => apply());
    $("st-wear").addEventListener("click", () => wear());
    $("st-share").addEventListener("click", () => share());
    $("st-cancel").addEventListener("click", () => st.busy && st.busy.ctrl && st.busy.ctrl.abort());
    $("st-pin-form").addEventListener("submit", (e) => {
      e.preventDefault();
      closePin();
    });
    addEventListener("keydown", (e) => {
      if (!st.open || document.querySelector("dialog[open]")) return;
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
      if (e.key === "Escape") {
        if (openPin) closePin();
        else if (!typing) close();
      } else if (!typing && st.stage === "edit" && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      }
    });
    return restore().then(() => {
      renderPalette();
    });
  }

  window.AtelierStudio = { attach, open, close, reopen, designOf, upload, share, context, command, frame, clear, isOpen: () => st.open };
})();
