/* Living avatar player — 5 seamless motions (idle, 360 turn, walk, glance, side).
   Every clip is filmed on a flat key colour with identical first and last frames, so the browser keys the
   background per frame in WebGL and transitions cleanly between poses with zero visible join.
   Clips built from a customer's own photo stay strictly inside this browser (IndexedDB LRU cache) and are
   wiped when the customer clicks "forget my mannequin". */
(() => {
  "use strict";

  const ALL_KINDS = ["idle", "turn", "walk", "glance", "side"];
  const CORE_KINDS = ["idle", "turn"];
  const POSE_KINDS = ["walk", "glance", "side"];
  const SHOW_CYCLE = ["walk", "glance", "side", "turn"];
  const IDLE_BETWEEN = 1; // 1 idle loop (4 s) between featured poses/turns
  const REVOKE_DELAY_MS = 15000;
  const PRIVATE_KEY_RE = /(?:^|[:|+])(?:me|live|imp|mine|search|trend|design)-/;
  const isGoodClip = (clip) => Boolean(clip && clip.meta && clip.meta.ok !== false && clip.meta.dressed !== false);
  const deferRevoke = (url) => {
    if (typeof url === "string" && url.startsWith("blob:")) {
      setTimeout(() => {
        try {
          URL.revokeObjectURL(url);
        } catch {
          // Ignore already revoked URL.
        }
      }, REVOKE_DELAY_MS);
    }
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");

  const VERT = `
    attribute vec2 p; varying vec2 uv;
    void main() { uv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5); gl_Position = vec4(p, 0.0, 1.0); }`;
  const FRAG = `
    precision mediump float;
    varying vec2 uv;
    uniform sampler2D tex; uniform vec3 key; uniform vec2 px; uniform float shine; uniform float magenta;
    vec2 cc(vec3 c) { return vec2(dot(c, vec3(-0.1687, -0.3313, 0.5)), dot(c, vec3(0.5, -0.4187, -0.0813))); }
    float gap(vec2 at) { vec2 k = cc(key); return distance(cc(texture2D(tex, at).rgb), k) / length(k); }
    void main() {
      vec3 c = texture2D(tex, uv).rgb;
      float d = gap(uv) * 0.4 + 0.15 * (gap(uv + vec2(px.x, 0.0)) + gap(uv - vec2(px.x, 0.0)) + gap(uv + vec2(0.0, px.y)) + gap(uv - vec2(0.0, px.y)));
      float a = smoothstep(0.34, 0.72, d);
      if (a < 0.01) { gl_FragColor = vec4(0.0); return; }
      vec3 soft = 0.25 * (texture2D(tex, uv + vec2(px.x, 0.0)).rgb + texture2D(tex, uv - vec2(px.x, 0.0)).rgb
                        + texture2D(tex, uv + vec2(0.0, px.y)).rgb + texture2D(tex, uv - vec2(0.0, px.y)).rgb);
      c += (c - soft) * 0.45 * step(0.98, a);
      c = clamp((c - (1.0 - a) * key) / max(a, 0.15), 0.0, 1.0);
      float near = 1.0 - smoothstep(0.72, 1.15, d);
      if (magenta > 0.5) { float s = max(min(c.r, c.b) - c.g, 0.0) * near; c.r -= s; c.b -= s; }
      else { c.g = min(c.g, max(c.r, c.b)); }
      if (shine >= 0.0) c += vec3(0.26) * exp(-pow((uv.y - shine) * 9.0, 2.0));
      gl_FragColor = vec4(clamp(c, 0.0, 1.0) * a, a);
    }`;

  function compile(gl) {
    const make = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      return s;
    };
    const prog = gl.createProgram();
    gl.attachShader(prog, make(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
    return Object.fromEntries(["key", "px", "shine", "magenta"].map((n) => [n, gl.getUniformLocation(prog, n)]));
  }

  class Player {
    constructor(onReady, onState, prefer = "turn") {
      this.canvas = document.createElement("canvas");
      this.canvas.className = "fig motion";
      this.canvas.style.opacity = "0";
      this.gl = this.canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false, preserveDrawingBuffer: true });
      this.at = this.gl && compile(this.gl);
      this.onReady = onReady;
      this.onState = onState || (() => {});
      this.clips = {};
      this.loadGen = {};
      this.pending = new Set();
      this.current = "";
      this.drawnVideo = null;
      this.lastYaw = 0;
      this.loops = 0;
      this.cycleIdx = 0;
      this.prefer = prefer;
      this.turned = prefer === "idle" || prefer === "greet";
      this.greeted = false;
      this.startTimer = 0;
      this.queuedPose = "";
      this.ready = false;
      this.dragging = false;
      this.dead = false;
      this.shineFrom = 0;
      this.raf = 0;
    }

    get usable() { return Boolean(this.at) && !this.dead; }
    has(kind) { return Boolean(this.clips[kind]); }

    emitState() {
      if (!this.dead) this.onState(this.current, new Set(Object.keys(this.clips)), new Set(this.pending));
    }

    setPending(kind, on) {
      if (on) this.pending.add(kind);
      else this.pending.delete(kind);
      this.emitState();
    }

    add(kind, clip) {
      if (!this.usable || !isGoodClip(clip) || (this.clips[kind] && this.clips[kind].url === clip.url)) return;
      const gen = (this.loadGen[kind] = (this.loadGen[kind] || 0) + 1);
      const v = document.createElement("video");
      v.muted = true;
      v.playsInline = true;
      v.preload = "auto";
      v.src = clip.url;
      const mine = { ...clip, v };
      const start = () => {
        if (this.dead || this.loadGen[kind] !== gen) {
          v.pause();
          v.removeAttribute("src");
          v.load();
          return;
        }
        const prev = this.clips[kind];
        const wasCurrent = this.current === kind;
        this.clips[kind] = mine;
        this.pending.delete(kind);
        if (prev && prev.v !== v) {
          prev.v.pause();
          prev.v.removeAttribute("src");
          prev.v.load();
        }
        if (!this.canvas.dataset.box || wasCurrent) {
          if (v.videoWidth > 0 && v.videoHeight > 0) {
            this.canvas.width = v.videoWidth;
            this.canvas.height = v.videoHeight;
          }
          if (clip.meta.box) this.canvas.dataset.box = JSON.stringify(clip.meta.box);
          if (clip.meta.ratio !== undefined) this.canvas.dataset.ratio = String(clip.meta.ratio);
        }
        v.addEventListener("ended", () => this.clips[kind] === mine && this.current === kind && !this.dragging && this.next());
        v.addEventListener("seeked", () => this.clips[kind] === mine && this.current === kind && this.seeked());
        if (wasCurrent) {
          if (this.dragging) {
            if (kind !== "turn" || !this.scrub(this.lastYaw || 0)) {
              this.dragging = false;
              this.want = undefined;
              this.play(kind);
            }
          } else {
            this.play(kind);
          }
        } else if (!this.current) {
          if (kind === this.prefer) {
            clearTimeout(this.startTimer);
            this.play(kind);
          } else if (kind === "idle" || kind === "turn") {
            clearTimeout(this.startTimer);
            this.startTimer = setTimeout(() => { if (!this.current && !this.dead) this.play(this.has(this.prefer) ? this.prefer : kind); }, this.prefer === "greet" ? 2000 : 180);
          } else if (!this.startTimer) {
            this.startTimer = setTimeout(() => { if (!this.current && !this.dead) this.play(this.has(this.prefer) ? this.prefer : this.has("idle") ? "idle" : this.has("turn") ? "turn" : kind); }, this.prefer === "greet" ? 2400 : 420);
          }
        } else if (this.queuedPose === kind && !this.dragging) {
          this.queuedPose = "";
          this.play(kind);
        } else if (kind === "greet" && this.prefer === "greet" && !this.greeted && !this.dragging && !this.queuedPose && this.current === "idle" && this.loops === 0) {
          this.play("greet");
        }
        this.emitState();
      };
      v.addEventListener("error", () => {
        if (!this.dead && this.loadGen[kind] === gen) {
          this.pending.delete(kind);
          this.emitState();
        }
      }, { once: true });
      if (v.readyState >= 2) start();
      else v.addEventListener("loadeddata", start, { once: true });
      v.load();
    }

    /* Turn once right after dressing, then alternate calm idle with every available pose & turn. */
    next() {
      if (this.queuedPose && this.has(this.queuedPose)) {
        const pick = this.queuedPose;
        this.queuedPose = "";
        this.play(pick);
        return;
      }
      if (this.current === "idle") {
        this.loops++;
        if (this.has("turn") && !this.turned) {
          this.play("turn");
          return;
        }
        const avail = SHOW_CYCLE.filter((k) => this.has(k));
        if (avail.length && this.loops >= IDLE_BETWEEN) {
          const pick = avail[this.cycleIdx % avail.length];
          this.cycleIdx++;
          this.loops = 0;
          this.play(pick);
          return;
        }
        this.play("idle");
        return;
      }
      if (this.has("idle")) {
        this.loops = 0;
        this.play("idle");
        return;
      }
      const avail = SHOW_CYCLE.filter((k) => this.has(k));
      this.play(avail.length ? avail[this.cycleIdx++ % avail.length] : this.current);
    }

    play(kind) {
      const c = this.clips[kind];
      if (!c || this.dead) return;
      const before = this.clips[this.current];
      if (before && before !== c) before.v.pause();
      this.current = kind;
      if (kind === "turn") this.turned = true;
      if (kind === "greet") this.greeted = true;
      c.v.currentTime = 0;
      if (reduced.matches) this.seekShown = true;
      else c.v.play().catch(() => {});
      this.tick();
      this.emitState();
    }

    playPose(kind) {
      if (this.dead) return false;
      this.dragging = false;
      if (this.has(kind)) {
        this.queuedPose = "";
        this.play(kind);
        return true;
      }
      this.queuedPose = kind;
      return false;
    }

    turnNow() {
      return this.playPose("turn");
    }

    tick() {
      cancelAnimationFrame(this.raf);
      const step = () => {
        if (this.dead) return;
        this.draw();
        const c = this.clips[this.current];
        if (this.shineFrom || (c && !c.v.paused) || !this.ready) this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    }

    draw() {
      const c = this.clips[this.current];
      if (!c || c.v.readyState < 2) return;
      const gl = this.gl;
      const shine = this.shineFrom ? (((performance.now() - this.shineFrom) / 1500) % 1) * 1.5 - 0.25 : -1;
      if (c.v === this.drawnVideo && c.v.currentTime === this.drawnAt && this.drawnKind === this.current && shine < 0 && !this.shone) return;
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, c.v);
      gl.uniform3f(this.at.key, ...c.meta.key.map((n) => n / 255));
      gl.uniform2f(this.at.px, 1 / this.canvas.width, 1 / this.canvas.height);
      gl.uniform1f(this.at.magenta, c.meta.key_name === "magenta" ? 1 : 0);
      gl.uniform1f(this.at.shine, shine);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      this.drawnVideo = c.v;
      this.drawnAt = c.v.currentTime;
      this.drawnKind = this.current;
      this.shone = shine >= 0;
      if (!this.ready) {
        this.ready = true;
        this.onReady(this);
      }
    }

    shine(on) {
      this.shineFrom = on ? performance.now() : 0;
      this.tick();
    }

    /* yaw: 0 = front, 90 = facing the right edge, 270 = facing the left edge. */
    scrub(yaw) {
      const c = this.clips.turn;
      if (!c) return false;
      const t = this.timeFor(c, yaw);
      if (t === null) return false;
      this.dragging = true;
      this.lastYaw = yaw;
      if (this.current !== "turn") {
        const before = this.clips[this.current];
        if (before) before.v.pause();
        this.current = "turn";
        this.emitState();
      }
      c.v.pause();
      this.want = t;
      if (!c.v.seeking) this.seek(c);
      return true;
    }

    timeFor(c, yaw) {
      const y = ((yaw % 360) + 360) % 360;
      const path = c && c.meta && Array.isArray(c.meta.path) ? c.meta.path : null;
      if (!path || path.length < 3 || c.meta.ok === false) return null;
      const way = path[path.length - 1][1] > 0 ? 1 : -1;
      const deg = way > 0 ? (360 - y) % 360 : y;
      for (let i = 1; i < path.length; i++) {
        const [t0, d0] = path[i - 1];
        const [t1, d1] = path[i];
        if (deg <= d1 * way) return t0 + ((deg - d0 * way) / Math.max(1e-4, d1 * way - d0 * way)) * (t1 - t0);
      }
      return Math.min(path[path.length - 1][0], Math.max(0, (c.v.duration || 6) - 0.05));
    }

    seek(c) {
      if (this.want === undefined || Math.abs(c.v.currentTime - this.want) < 0.012) {
        this.want = undefined;
        this.draw();
        return;
      }
      const t = this.want;
      this.want = undefined;
      c.v.currentTime = t;
    }

    seeked() {
      this.draw();
      const c = this.clips[this.current];
      if (this.dragging && this.want !== undefined) this.seek(c);
    }

    /* Let go of the drag: finish the turn from here, then go back to idling. */
    release() {
      if (!this.dragging) return;
      this.dragging = false;
      this.want = undefined;
      const c = this.clips.turn;
      if (!c || reduced.matches) return;
      c.v.play().catch(() => {});
      this.tick();
    }

    pause(on) {
      const c = this.clips[this.current];
      if (!c || this.dragging || this.dead) return;
      if (on) c.v.pause();
      else if (!reduced.matches) {
        c.v.play().catch(() => {});
        this.tick();
      }
    }

    destroy() {
      this.dead = true;
      clearTimeout(this.startTimer);
      cancelAnimationFrame(this.raf);
      for (const c of Object.values(this.clips)) {
        c.v.pause();
        c.v.removeAttribute("src");
        c.v.load();
      }
      this.clips = {};
      this.drawnVideo = null;
      this.canvas.remove();
      const lose = this.gl && this.gl.getExtension("WEBGL_lose_context");
      if (lose) lose.loseContext();
    }
  }

  /* ---------- browser-local IndexedDB cache for all verified motion clips ---------- */

  const IDB_NAME = "atelier-clips";
  const IDB_STORE = "clips";
  const IDB_MAX_BYTES = 320 * 1024 * 1024;
  const IDB_MAX_ITEMS = 180;

  const clipDb = new Promise((resolve) => {
    try {
      const req = indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(IDB_STORE)) {
          req.result.createObjectStore(IDB_STORE, { keyPath: "id" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });

  async function idbGet(id) {
    const d = await clipDb;
    if (!d) return null;
    return new Promise((resolve) => {
      try {
        const tx = d.transaction(IDB_STORE, "readwrite");
        const st = tx.objectStore(IDB_STORE);
        const r = st.get(id);
        r.onsuccess = () => {
          const row = r.result;
          if (!row || !row.blob || !row.meta) return resolve(null);
          if (row.meta.ok === false || row.meta.dressed === false) {
            st.delete(id);
            tx.oncomplete = () => resolve(null);
            tx.onerror = tx.onabort = () => resolve(null);
            return;
          }
          row.at = Date.now();
          st.put(row);
          resolve({ url: URL.createObjectURL(row.blob), meta: row.meta });
        };
        r.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
  }

  async function idbPut(id, blob, meta) {
    const d = await clipDb;
    if (!d || !blob || !meta || meta.ok === false || meta.dressed === false) return;
    try {
      const tx = d.transaction(IDB_STORE, "readwrite");
      const st = tx.objectStore(IDB_STORE);
      st.put({ id, blob, meta, size: blob.size || 0, at: Date.now() });
      const all = st.getAll();
      all.onsuccess = () => {
        const rows = (all.result || []).sort((a, b) => (a.at || 0) - (b.at || 0));
        let total = rows.reduce((s, r) => s + (r.size || 0), 0);
        while ((rows.length > IDB_MAX_ITEMS || total > IDB_MAX_BYTES) && rows.length > 1) {
          const drop = rows.shift();
          total -= drop.size || 0;
          st.delete(drop.id);
        }
      };
    } catch {
      // Quota or private-browsing storage refusal: in-memory cache still works.
    }
  }

  async function clearPrivate() {
    for (const [k, set] of [...clips.entries()]) {
      if (PRIVATE_KEY_RE.test(String(k))) {
        for (const c of Object.values(set)) deferRevoke(c.url);
        clips.delete(k);
      }
    }
    const d = await clipDb;
    if (!d) return;
    await new Promise((resolve) => {
      try {
        const tx = d.transaction(IDB_STORE, "readwrite");
        const st = tx.objectStore(IDB_STORE);
        const all = st.getAllKeys();
        all.onsuccess = () => {
          for (const id of all.result || []) {
            if (PRIVATE_KEY_RE.test(String(id))) st.delete(id);
          }
        };
        tx.oncomplete = tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  /* ---------- clips by outfit ---------- */

  const DWELL_MS = 700;
  const POSE_DELAY_MS = 800;
  const KEEP = 100;
  const clips = new Map(); // key -> { idle, turn, walk, glance, side }
  const jobs = new Map(); // key:kind -> promise

  async function request(body) {
    const { persist: _persist, ...payload } = body || {};
    const res = await fetch("/api/motion", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.status === 204) return null;
    if (!res.ok) throw new Error(`motion ${res.status}`);
    const rawMeta = res.headers.get("X-Motion");
    const meta = rawMeta ? JSON.parse(rawMeta) : null;
    if (!meta || typeof meta !== "object") return null;
    const blob = await res.blob();
    return { url: URL.createObjectURL(blob), blob, meta };
  }

  function keep(key, kind, clip, persist = true) {
    if (!isGoodClip(clip)) {
      if (clip && clip.url) deferRevoke(clip.url);
      return null;
    }
    const set = clips.get(key) || {};
    if (set[kind] && set[kind].url !== clip.url) deferRevoke(set[kind].url);
    const stored = { url: clip.url, meta: clip.meta };
    set[kind] = stored;
    clips.delete(key);
    clips.set(key, set);
    if (persist && clip.blob) idbPut(`${key}:${kind}`, clip.blob, clip.meta);
    if (clips.size > KEEP) {
      const [oldest, gone] = clips.entries().next().value;
      clips.delete(oldest);
      for (const c of Object.values(gone)) deferRevoke(c.url);
    }
    return stored;
  }

  async function filmOne(key, body, kind, isPrivate, wanted, onClip, onPending, persistOpt = true) {
    const have = (clips.get(key) || {})[kind];
    if (isGoodClip(have)) {
      if (wanted()) onClip(kind, have);
      return have;
    }
    const persist = persistOpt !== false && (!body || body.persist !== false);
    const reqBody = { ...(body || {}) };
    delete reqBody.persist;
    const id = `${key}:${kind}`;
    if (onPending) onPending(kind, true);
    try {
      let job = jobs.get(id);
      if (!job) {
        job = (async () => {
          const clip = await request({ ...reqBody, kind });
          if (isGoodClip(clip)) return keep(key, kind, clip, persist);
          const needsRetry = Boolean(clip && kind === "turn" && (clip.meta.ok === false || clip.meta.dressed === false));
          if (clip && clip.url) deferRevoke(clip.url);
          if (needsRetry) {
            const retry = await request({ ...reqBody, kind, again: true }).catch(() => null);
            if (isGoodClip(retry)) return keep(key, kind, retry, persist);
            if (retry && retry.url) deferRevoke(retry.url);
          }
          return null;
        })();
        jobs.set(id, job);
        job.catch(() => {}).finally(() => {
          if (jobs.get(id) === job) jobs.delete(id);
        });
      }
      const clip = await job.catch(() => null);
      if (isGoodClip(clip)) {
        if (wanted()) onClip(kind, clip);
        return clip;
      }
      return null;
    } finally {
      if (onPending) onPending(kind, false);
    }
  }

  /* Loads all cached clips immediately; films missing core clips first, then remaining poses while user stays. */
  async function ensure(key, { fresh, isPrivate, persist = true, ...body }, wanted, onClip, onPending, onFilming) {
    const shouldPersist = persist !== false;
    const kinds = body.full_body === false ? ["idle", "side"] : ALL_KINDS;
    const have = clips.get(key) || {};
    const missing = [];
    const joining = [];
    let joiningCore = false;
    await Promise.all(
      kinds.map(async (kind) => {
        if (isGoodClip(have[kind])) {
          if (wanted()) onClip(kind, have[kind]);
          return;
        }
        const local = await idbGet(`${key}:${kind}`);
        if (isGoodClip(local)) {
          const saved = keep(key, kind, local, false);
          if (saved && wanted()) onClip(kind, saved);
          return;
        }
        if (jobs.has(`${key}:${kind}`)) {
          if (CORE_KINDS.includes(kind)) joiningCore = true;
          joining.push(filmOne(key, body, kind, isPrivate, wanted, onClip, onPending, shouldPersist));
          return;
        }
        const hit = await request({ ...body, kind, cached_only: true }).catch(() => null);
        if (!isGoodClip(hit)) {
          if (hit && hit.url) deferRevoke(hit.url);
          missing.push(kind);
          return;
        }
        const saved = keep(key, kind, hit, shouldPersist);
        if (saved && wanted()) onClip(kind, saved);
      })
    );
    if (joiningCore && onFilming && wanted() && !((clips.get(key) || {}).idle || (clips.get(key) || {}).turn)) {
      onFilming();
    }
    if ((!missing.length || !wanted())) {
      if (joining.length) await Promise.all(joining);
      return;
    }

    const missCore = missing.filter((k) => CORE_KINDS.includes(k));
    const missPose = missing.filter((k) => POSE_KINDS.includes(k));

    if (missCore.length) {
      if (!fresh) await new Promise((r) => setTimeout(r, DWELL_MS));
      if (!wanted(true)) return;
      if (onFilming && !((clips.get(key) || {}).idle || (clips.get(key) || {}).turn)) onFilming();
      await Promise.all(missCore.map((k) => filmOne(key, body, k, isPrivate, wanted, onClip, onPending, shouldPersist)));
    }
    if (missPose.length && wanted(true)) {
      await new Promise((r) => setTimeout(r, POSE_DELAY_MS));
      if (!wanted(true)) return;
      await Promise.all(missPose.map((k) => filmOne(key, body, k, isPrivate, wanted, onClip, onPending, shouldPersist)));
    }
    if (joining.length) await Promise.all(joining);
  }

  async function requestPose(key, { fresh: _f, isPrivate, persist = true, ...body }, kind, wanted, onClip, onPending) {
    return filmOne(key, body, kind, isPrivate, wanted, onClip, onPending, persist !== false);
  }

  window.AtelierMotion = {
    ALL_KINDS,
    CORE_KINDS,
    POSE_KINDS,
    Player,
    ensure,
    requestPose,
    clearPrivate,
    ready: (key) => Boolean((clips.get(key) || {}).idle || (clips.get(key) || {}).turn),
    reduced,
  };
})();
