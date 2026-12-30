(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const CATS = [
    ["all", "전체"],
    ["top", "상의"],
    ["outer", "아우터"],
    ["bottom", "하의"],
    ["dress", "원피스"],
    ["shoes", "신발"],
    ["accessory", "액세서리"],
  ];
  const VALID_CATS = new Set(["top", "outer", "bottom", "dress", "legwear", "shoes", "accessory"]);
  const VALID_ACC_SLOTS = new Set(["headwear", "neckwear", "eyewear", "bag", "wrist", "waist", "earrings", "other"]);
  const VALID_SLOTS = new Set([...VALID_CATS, ...VALID_ACC_SLOTS]);
  const ORDER = { legwear: 0, dress: 1, bottom: 2, top: 3, outer: 4, shoes: 5, accessory: 6 };
  const ACC_SLOT_PATTERNS = [
    ["eyewear", /(?:선글라스|안경|고글|\b(?:sunglasses|sunglass|glasses|eyewear)\b)/i],
    ["earrings", /(?:귀걸이|이어링|\b(?:earrings|earring)\b)/i],
    ["wrist", /(?:시계|워치|팔찌|브레이슬릿|뱅글|\b(?:watch|watches|bracelet|bangle)\b)/i],
    ["waist", /(?:벨트(?!백)|허리띠|\b(?:belt(?!\s*bag)|belts)\b)/i],
    [
      "bag",
      /(?:가방|핸드백|숄더백|버킷백|크로스백|토트백|클러치백|미니백|벨트백|범백|웨이스트백|호보백|메신저백|에코백|더플백|사첼백|브리프케이스|보스턴백|백팩|파우치|클러치|켈리|버킨|(?:^|[\s/·-])백(?:$|[\s/·-])|\b(?:bag|bags|handbag|tote|clutch|backpack|pouch|kelly|birkin|crossbody|satchel|hobo|messenger|duffel|duffle|briefcase)\b)/i,
    ],
    [
      "headwear",
      /(?:모자|볼캡|버킷햇|비니|페도라|베레모|선캡|헤어밴드|캡모자|(?:^|[\s/·-])캡(?:$|[\s/·-])|\b(?:bucket\s+hat|baseball\s+cap|cap|hat|beanie|fedora|beret|visor)\b)/i,
    ],
    [
      "neckwear",
      /(?:스카프|머플러|목도리|트윌리|넥타이|목걸이|네크리스|초커|숄(?!더)|\b(?:scarf|muffler|shawl|twilly|necktie|tie|necklace|choker|stole)\b)/i,
    ],
  ];
  function inferAccSlot(g) {
    if (!g || g.category !== "accessory") return "";
    if (typeof g.acc_slot === "string" && VALID_ACC_SLOTS.has(g.acc_slot)) return g.acc_slot;
    if (typeof g.slot === "string" && VALID_ACC_SLOTS.has(g.slot)) return g.slot;
    const text = String(g.name || "").trim();
    for (const [slot, pat] of ACC_SLOT_PATTERNS) {
      if (pat.test(text)) return slot;
    }
    return "other";
  }
  function garmentSlot(g) {
    if (!g) return "other";
    if (g.category === "accessory") return inferAccSlot(g);
    return VALID_CATS.has(g.category) ? g.category : "other";
  }
  const CONCRETE_BAG_STYLES = new Set(["left_hand", "right_hand", "left_shoulder", "right_shoulder", "crossbody"]);
  const STYLES_BY_SLOT = {
    outer: new Set(["auto", "open", "closed", "draped"]),
    top: new Set(["auto", "tucked", "untucked"]),
    bag: new Set(["auto", "left_hand", "right_hand", "left_shoulder", "right_shoulder", "crossbody"]),
  };
  const isConcreteBagStyle = (s) => typeof s === "string" && CONCRETE_BAG_STYLES.has(s);
  const isConcreteSlotStyle = (slot, s) =>
    typeof s === "string" && s !== "auto" && Boolean(STYLES_BY_SLOT[slot] && STYLES_BY_SLOT[slot].has(s));
  function resolveOppositeStyle(slot, requested, current) {
    if (slot === "bag") {
      if (requested === "opposite") {
        if (current === "left_hand") return "right_hand";
        if (current === "right_hand") return "left_hand";
        if (current === "left_shoulder") return "right_shoulder";
        if (current === "right_shoulder") return "left_shoulder";
        if (current === "crossbody") return "right_hand";
        return "";
      }
      if (requested === "opposite_hand") {
        if (typeof current === "string" && current.startsWith("left_")) return "right_hand";
        if (typeof current === "string" && current.startsWith("right_")) return "left_hand";
        if (current === "crossbody") return "right_hand";
        return "";
      }
      if (requested === "opposite_shoulder") {
        if (typeof current === "string" && current.startsWith("left_")) return "right_shoulder";
        if (typeof current === "string" && current.startsWith("right_")) return "left_shoulder";
        if (current === "crossbody") return "right_shoulder";
        return "";
      }
      return "";
    }
    if (slot === "outer" && requested === "opposite") {
      if (current === "open") return "closed";
      if (current === "closed") return "open";
      if (current === "draped") return "open";
      return "";
    }
    if (slot === "top" && requested === "opposite") {
      if (current === "tucked") return "untucked";
      if (current === "untucked") return "tucked";
      return "";
    }
    return "";
  }
  const TURNTABLE_DEGS = [0, 45, 90, 135, 180, 225, 270, 315];
  const TURNTABLE_KEYS = ["45", "315", "90", "270", "180", "135", "225"];
  const MOTION_KEYS = ["pose_walk", "pose_side", "pose_back_glance"];
  const BANNED_LEGWEAR_RE = /(?:스타킹|타이즈|팬티스타킹|tights|stockings?|pantyhose)/i;
  const BANNED_LEGWEAR_IDS = new Set(["29_wolford_stockings", "30_dior_tights"]);
  let publicAppUrl = "";
  let hasMobileQr = false;
  const isBannedLegwear = (g) =>
    Boolean(
      g &&
        (BANNED_LEGWEAR_IDS.has(g.id) ||
          BANNED_LEGWEAR_IDS.has(g.sourceId) ||
          BANNED_LEGWEAR_RE.test(String(g.name || "")))
    );
  const TREND_PRESETS = [
    "2027 서울 봄·여름 럭셔리 데일리룩",
    "파리 오트쿠튀르 봄 컬렉션",
    "밀라노 올드머니 테일러링",
    "뉴욕 이브닝 갈라 룩",
    "도쿄 미니멀 하이엔드 캐주얼",
    "지중해 크루즈 리조트룩",
  ];
  const WIZARD_CARDS = [
    {
      slot: "front",
      label: "정면",
      guideClass: "",
      title: "1단계 · 정면을 자연스럽게 바라봐 주세요",
      desc: "피부톤·헤어스타일·얼굴 윤곽만 추출해 깔끔한 흰 티·청바지 전신 마네킹을 만듭니다.",
    },
    {
      slot: "left",
      label: "좌측",
      guideClass: "left",
      title: "2단계 · 고개를 왼쪽으로 35° 돌려 주세요",
      desc: "측면 턱선과 헤어 실루엣을 기억합니다. 정면만으로 바로 만들 수도 있습니다.",
    },
    {
      slot: "right",
      label: "우측",
      guideClass: "right",
      title: "3단계 · 고개를 오른쪽으로 35° 돌려 주세요",
      desc: "마지막 각도입니다. 촬영이 끝나면 자동으로 내 전신 마네킹을 생성합니다.",
    },
  ];

  const DEFAULT_MALE_PROFILE = Object.freeze({ name: "이동욱", gender: "남성", height_cm: 178, weight_kg: 78 });
  const DEFAULT_FEMALE_PROFILE = Object.freeze({ name: "김자연", gender: "여성", height_cm: 168, weight_kg: 52 });
  function defaultProfileForModel(p) {
    if (!p || !p.id) return null;
    if (p.id === "model_host") return DEFAULT_MALE_PROFILE;
    if (p.id === "model_muse") return DEFAULT_FEMALE_PROFILE;
    const g = p.appearance && p.appearance.gender_presentation;
    if (g === "여성") return DEFAULT_FEMALE_PROFILE;
    if (g === "남성") return DEFAULT_MALE_PROFILE;
    return null;
  }
  function isDefaultProfileName(name) {
    const n = String(name || "").trim();
    return n === DEFAULT_MALE_PROFILE.name || n === DEFAULT_FEMALE_PROFILE.name;
  }
  function snapshotIdentity(prof) {
    return {
      name: (prof && prof.name) || "",
      gender: (prof && prof.gender) || "",
      height_cm: (prof && prof.height_cm) || null,
      weight_kg: (prof && prof.weight_kg) || null,
    };
  }
  function persistCustomProfileIfNeeded() {
    if (state.person && !state.person.id) {
      state.customProfile = snapshotIdentity(state.profile);
      store("profile_custom", state.customProfile);
    }
  }

  const state = {
    models: [],
    samples: [],
    mine: [],
    hiddenIds: new Set(),
    looks: [],
    presets: [],
    person: null, // { id | photo, cutout, box, full_body, mannequin, appearance, face_refs }
    profile: { name: "", gender: "", height_cm: null, weight_kg: null, fit_pref: "regular", brands: [], colors: [] },
    customProfile: null,
    weather: null,
    worn: [],
    look: null,
    sizeRec: null, // { recommended_size, fit_summary, tip, per_item }
    cat: "all",
    focus: 0,
    busy: false,
    comparing: false,
    job: 0,
    sizeJob: 0,
    yaw: 0,
    userDragged: false,
    motionIdx: 0,
    avatarMode: "mannequin",
    holoJob: 0,
    inExtension: false,
  };
  const rendered = new Map();
  const holoCache = new Map();
  const holoPending = new Map();
  const holoFailed = new Map();
  const holoQueues = new Map();
  const holoRunning = new Set();
  const mountedImgs = new Map();
  let holoAbort = null;
  let tryonAbort = null;
  let dressInFlight = false;
  let renderGen = 0;
  let stopInertia = () => {};
  let extensionOrigin = "";
  let sizePromise = null;
  let savingLook = false;
  let wizCapturing = false;
  let avatarBuilding = false;

  const BLOCKED_HOST_SUFFIXES = [".localhost", ".local", ".internal", ".arpa", ".lan", ".home", ".corp"];
  const SAFE_RASTER_DATA_RE = /^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]+$/;
  const isSafeRasterDataUrl = (val) => typeof val === "string" && SAFE_RASTER_DATA_RE.test(val);

  function safeHttpUrl(raw) {
    if (typeof raw !== "string" || !raw.trim()) return "";
    try {
      const u = new URL(raw.trim());
      if (u.protocol !== "https:" || u.username || u.password) return "";
      if (u.port && u.port !== "443") return "";
      const host = u.hostname.toLowerCase().replace(/\.+$/, "");
      if (!host || !host.includes(".") || host === "localhost") return "";
      if (BLOCKED_HOST_SUFFIXES.some((sfx) => host.endsWith(sfx))) return "";
      // Reject IPv4 and IPv6 literals
      if (/^\d+(?:\.\d+){1,3}$/.test(host) || host.includes(":") || host.startsWith("[")) return "";
      return u.href;
    } catch {
      // Invalid URL
    }
    return "";
  }

  /* ---------- helpers ---------- */

  function el(tag, props, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === "class") node.className = v;
      else if (k === "on") for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
      else if (v !== undefined && v !== null) node.setAttribute(k, v);
    }
    node.append(...kids.filter((x) => x !== null && x !== undefined && x !== ""));
    return node;
  }

  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", `#i-${name}`);
    svg.append(use);
    return svg;
  }

  function objectOf(word) {
    const code = word.charCodeAt(word.length - 1) - 0xac00;
    return word + (code >= 0 && code <= 11171 && code % 28 ? "을" : "를");
  }

  function dataUrlToBlob(dataUrl) {
    const comma = typeof dataUrl === "string" ? dataUrl.indexOf(",") : -1;
    if (comma < 0) throw new Error("이미지 데이터를 읽지 못했습니다.");
    const head = dataUrl.slice(0, comma);
    const mimeMatch = /^data:([^;,]+)/.exec(head);
    const mime = mimeMatch ? mimeMatch[1] : "image/jpeg";
    const bin = atob(dataUrl.slice(comma + 1));
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: mime });
  }

  function extractUrl(raw) {
    const text = (raw || "").trim();
    const m = /https?:\/\/\S+/.exec(text);
    if (m) return m[0].replace(/[).,\]>"']+$/, "");
    if (/^[a-z0-9.-]+\.[a-z]{2,}(?:\/\S*)?$/i.test(text)) return `https://${text}`;
    return "";
  }

  async function imageUrlToDataUrl(url) {
    if (url.startsWith("data:")) return url;
    const img = new Image();
    img.src = url;
    await img.decode();
    const scale = Math.min(1, 1024 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = el("canvas", { width: Math.round(img.naturalWidth * scale), height: Math.round(img.naturalHeight * scale) });
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.9);
  }

  let toastTimer;
  function toast(text) {
    const t = $("toast");
    t.textContent = text;
    t.hidden = false;
    if (typeof t.showPopover === "function") {
      try {
        if (!t.matches(":popover-open")) t.showPopover();
      } catch {
        // Fallback to standard fixed layer
      }
    }
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      if (typeof t.hidePopover === "function") {
        try {
          if (t.matches(":popover-open")) t.hidePopover();
        } catch {
          // Ignore already closed popover
        }
      }
      t.hidden = true;
    }, 4500);
  }

  async function api(path, options) {
    let res;
    try {
      res = await fetch(path, options);
    } catch (err) {
      if (err && err.name === "AbortError") throw err;
      throw new Error("인터넷 연결을 확인해 주세요.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "처리하지 못했습니다. 다시 시도해 주세요.");
    return data;
  }
  const postJson = (path, body, signal) =>
    api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });

  /* ---------- storage (this browser only) ---------- */

  const db = new Promise((resolve) => {
    const req = indexedDB.open("atelier", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("kv");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
  });
  async function load(key) {
    const d = await db;
    if (!d) return undefined;
    return new Promise((resolve) => {
      const r = d.transaction("kv").objectStore("kv").get(key);
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => resolve(undefined);
    });
  }
  async function store(key, value) {
    const d = await db;
    if (d) d.transaction("kv", "readwrite").objectStore("kv").put(value, key);
  }



  /* ---------- wardrobe ---------- */

  const wardrobe = () => [...state.mine, ...state.samples].filter((g) => !state.hiddenIds.has(g.id));
  // The starter closet follows the person on stage; anything the customer added always shows.
  const suits = (g) => {
    if (g.mine || !g.for || !state.person) return true;
    const appGender = (effectiveAppearance() || {}).gender_presentation;
    const who = state.person.id ? (appGender || state.profile.gender) : (state.profile.gender || appGender);
    return !who || g.for === who;
  };
  const visible = () =>
    wardrobe().filter(suits).filter((g) =>
      state.cat === "all"
        ? true
        : state.cat === "accessory"
          ? g.category === "accessory" || g.category === "legwear"
          : g.category === state.cat
    );
  const isWorn = (g) => state.worn.some((w) => w.id === g.id);

  // Exactly one price per product. Also cleans items saved by earlier versions, e.g. "약 530,000원 (정가 약 1,050,000원)".
  function onePrice(raw) {
    const text = String(raw || "").trim();
    const won = (t) => [...new Set([...t.matchAll(/(\d[\d,]*)\s*원/g)].map((m) => m[1].replace(/,/g, "")))];
    const sale = won(text.replace(/(?:정가|원가|정상가|소비자가|시중가|할인\s*전|기존가)\s*(?:약|:)?\s*\d[\d,]*\s*원?/g, " "));
    const amounts = sale.length ? sale : won(text);
    if (amounts.length) return `${Number(amounts[0]).toLocaleString("ko-KR")}원`;
    return /^[$€£¥A-Z\s]*\d[\d,.]*\s?[A-Z$€£¥]{0,3}$/.test(text) ? text : "";
  }
  /* The voice says "백삼십이만 원"; on screen it always reads "1,320,000원". */
  const KO_DIGIT = { 일: 1, 이: 2, 삼: 3, 사: 4, 오: 5, 육: 6, 칠: 7, 팔: 8, 구: 9 };
  const KO_UNIT = { 십: 10, 백: 100, 천: 1000 };
  const UNIT_SHORT = { 센티미터: "cm", 센티: "cm", 퍼센트: "%", 킬로그램: "kg" };
  function koNumber(raw) {
    let total = 0;
    let group = 0;
    let digit = 0;
    for (const token of raw.replace(/[\s,]/g, "").match(/\d+|./g) || []) {
      if (/\d/.test(token)) digit = Number(token);
      else if (KO_DIGIT[token]) digit = KO_DIGIT[token];
      else if (KO_UNIT[token]) {
        group += (digit || 1) * KO_UNIT[token];
        digit = 0;
      } else {
        total += (group + digit || 1) * (token === "억" ? 1e8 : 1e4);
        group = digit = 0;
      }
    }
    return total + group + digit;
  }
  const inDigits = (text) =>
    text
      .replace(/(?<![가-힣\d,])(?=[^원]*[십백천만억])[\d일이삼사오육칠팔구십백천만억][\d,일이삼사오육칠팔구십백천만억\s]*원(?!피스|단|래|형|하|칙)/g, (m) => `${koNumber(m.slice(0, -1)).toLocaleString("ko-KR")}원`)
      .replace(/(?<![가-힣\d])([일이삼사오육칠팔구십백]+)\s*점\s*([영공일이삼사오육칠팔구]+)(?![가-힣])/g, (m, n, frac) => `${koNumber(n)}.${[...frac].map((c) => KO_DIGIT[c] || 0).join("")}`)
      .replace(/((?:영하|영상|기온은?|섭씨)\s*)([일이삼사오육칠팔구십]+)\s*도/g, (m, lead, n) => `${lead}${koNumber(n)}도`)
      .replace(/(?<![가-힣\d])([일이삼사오육칠팔구십백]+)에서\s*([일이삼사오육칠팔구십백]+)\s*(센티미터|센티|마이크론|미크론|도|퍼센트|온스)/g, (m, lo, hi, unit) => `${koNumber(lo)}~${koNumber(hi)}${UNIT_SHORT[unit] || unit}`)
      .replace(/(?<![가-힣\d])([일이삼사오육칠팔구십백]+)\s*(센티미터|센티|마이크론|미크론|킬로그램|킬로|퍼센트|온스)/g, (m, n, unit) => `${koNumber(n)}${UNIT_SHORT[unit] || unit}`)
      .replace(/(?<![가-힣\d])((?:천|이천)[일이삼사오육칠팔구십백]*)\s*년/g, (m, n) => `${koNumber(n)}년`);

  /* A real product page opens directly; a brand home page is useless, so search the shops instead. */
  function buyLink(g) {
    const page = safeHttpUrl(g.page);
    if (page) {
      const parts = new URL(page).pathname.split("/").filter(Boolean);
      const last = parts[parts.length - 1] || "";
      if (/\d{3}/.test(last) || last.replace(/\.html?$/, "").length > 14 || /[?&](?:id|pid|product\w*|goods\w*|item\w*)=/i.test(page)) return { url: page, label: "구매하기" };
    }
    const q = [g.brand, g.name].filter(Boolean).join(" ");
    return { url: `https://www.google.com/search?udm=28&hl=ko&gl=kr&q=${encodeURIComponent(q)}`, label: "판매처 찾기" };
  }
  // Only a price read from the shop's own page is presented as is.
  const sellerLine = (g) => [g.retailer, g.price && !g.price_checked ? "참고 가격" : ""].filter(Boolean).join(" · ");
  // A garment the customer designed has no shop; its button leads back to the drawing board.
  const buyButton = (g, cls = "btn sm") => {
    if (g.designKey) {
      if (!Studio || !Studio.designOf(g.designKey)) return null;
      return el("button", { type: "button", class: cls, on: { click: () => { if ($("detail-sheet").open) $("detail-sheet").close(); Studio.reopen(g.designKey); } } }, "시안 수정");
    }
    const { url, label } = buyLink(g);
    return el("a", { class: cls, href: url, target: "_blank", rel: "noopener noreferrer" }, label);
  };

  const withOnePrice = (g) => ({ ...g, price: onePrice(g.price) });

  function effectiveAppearance() {
    const base = { ...((state.person && state.person.appearance) || {}) };
    const isCustom = !state.person || !state.person.id;
    if ((isCustom || !base.gender_presentation) && (state.profile.gender === "여성" || state.profile.gender === "남성")) {
      base.gender_presentation = state.profile.gender;
    }
    return base;
  }

  async function loadWeather() {
    try {
      const w = await api("/api/weather");
      state.weather = w;
      const iconId = w.icon === "rain" ? "rain" : w.icon === "snow" ? "snow" : w.icon === "cloud" ? "cloud" : "sun";
      const use = $("weather-icon").querySelector("use");
      if (use) use.setAttribute("href", `#i-${iconId}`);
      const degree = /-?\d+/.exec(String(w.summary || ""));
      $("weather-text").textContent = degree ? `${degree[0]}°` : "";
      $("weather-pill").setAttribute("aria-label", `날씨 ${w.summary || ""}, 자세히 보기`);
      $("weather-pop").replaceChildren(
        el("strong", {}, w.summary || "서울 강남"),
        w.detail ? el("p", {}, w.detail) : null,
        w.styling_tip ? el("p", { class: "tip" }, w.styling_tip) : null
      );
      $("weather-pill").hidden = false;
      syncLiveContext();
    } catch {
      $("weather-pill").hidden = true;
    }
  }

  function renderCats() {
    $("cats").replaceChildren(
      ...CATS.map(([id, name]) =>
        el("button", {
          type: "button",
          "aria-pressed": String(state.cat === id),
          on: {
            click: () => {
              state.cat = id;
              state.focus = 0;
              renderCats();
              renderWardrobe();
            },
          },
        }, name)
      )
    );
  }

  function updateRestoreClosetBtn() {
    const btn = $("restore-closet");
    if (!btn) return;
    btn.hidden = state.hiddenIds.size === 0;
    if (state.hiddenIds.size > 0) {
      btn.textContent = `옷장에서 삭제한 기본 옷 복원 (${state.hiddenIds.size}벌)`;
    }
  }

  function removeFromCloset(g) {
    if (!g) return;
    if (pendingWear.length) {
      pendingWear = pendingWear.filter((item) => item.id !== g.id);
      if (!pendingWear.length) pendingWearPersonKey = "";
    }
    if (g.mine) {
      state.mine = state.mine.filter((item) => item.id !== g.id);
      store("mine", state.mine);
    } else {
      state.hiddenIds.add(g.id);
      store("hidden_ids", [...state.hiddenIds]);
      updateRestoreClosetBtn();
    }
    if (isWorn(g)) takeOff(g);
    renderWardrobe();
    syncLiveContext();
    toast("옷장에서 삭제했습니다.");
  }

  function restoreHiddenDefaults() {
    state.hiddenIds.clear();
    store("hidden_ids", []);
    updateRestoreClosetBtn();
    renderWardrobe();
    syncLiveContext();
    toast("삭제했던 기본 옷을 모두 옷장에 복원했습니다.");
  }

  function renderWardrobe() {
    const items = visible();
    $("track").replaceChildren(
      ...items.map((g) =>
        el("div", { class: "item", "data-id": g.id, "data-slot": garmentSlot(g) },
          el("button", { type: "button", class: "item-main", "aria-label": `${g.name} 입어보기`, on: { click: () => wear(g) } },
            el("img", { src: g.cutout, alt: "", draggable: "false" }),
            el("span", {},
              g.brand ? el("em", { class: "item-brand" }, g.brand) : null,
              g.name,
              g.price ? el("small", {}, g.price) : null
            )
          ),
          el("button", {
            type: "button",
            class: "item-rm",
            title: `${g.name} 옷장에서 삭제`,
            "aria-label": `${g.name} 옷장에서 삭제`,
            on: {
              click: (e) => {
                e.stopPropagation();
                removeFromCloset(g);
              },
            },
          }, icon("close"))
        )
      )
    );
    if (!items.length) {
      $("grid").replaceChildren(
        el("div", { class: "grid-empty" },
          el("p", {}, "이 카테고리에 남은 옷이 없습니다."),
          el("div", { class: "grid-empty-actions" },
            state.hiddenIds.size > 0
              ? el("button", { type: "button", class: "btn sm solid", on: { click: restoreHiddenDefaults } }, `삭제한 기본 옷 복원 (${state.hiddenIds.size}벌)`)
              : null,
            el("button", { type: "button", class: "btn sm", on: { click: openImport } }, "새 옷 가져오기")
          )
        )
      );
    } else {
      $("grid").replaceChildren(
        ...items.map((g) =>
          el("div", { class: `cell${isWorn(g) ? " on" : ""}`, "data-id": g.id, "data-slot": garmentSlot(g) },
            el("button", { type: "button", class: "cell-main", on: { click: () => (isWorn(g) ? takeOff(g) : wear(g)) } },
              el("img", { src: g.cutout, alt: "", loading: "lazy" }),
              g.brand ? el("em", { class: "cell-brand" }, g.brand) : null,
              el("span", {}, g.name),
              g.price ? el("small", {}, g.price) : null
            ),
            el("button", {
              type: "button",
              class: "cell-rm",
              title: `${g.name} 옷장에서 삭제`,
              "aria-label": `${g.name} 옷장에서 삭제`,
              on: {
                click: (e) => {
                  e.stopPropagation();
                  removeFromCloset(g);
                },
              },
            }, icon("close"))
          )
        )
      );
    }
    requestAnimationFrame(placeItems);
  }

  function placeItems() {
    const rack = visible().filter((g) => !isWorn(g));
    const n = rack.length;
    $("prev").hidden = n <= 1;
    $("next").hidden = n <= 1;
    const width = $("stage").clientWidth;
    const slots = new Map();
    if (n) {
      state.focus = ((state.focus % n) + n) % n;
      const spots = n === 1 ? [1] : n === 2 ? [-1, 1] : n === 3 ? [-1, 1, 2] : [-2, -1, 1, 2];
      spots.forEach((slot, i) => slots.set(rack[(state.focus + i) % n].id, slot));
    }
    for (const node of $("track").children) {
      const slot = slots.get(node.dataset.id);
      node.classList.toggle("show", slot !== undefined);
      const mainBtn = node.querySelector(".item-main");
      if (mainBtn) mainBtn.tabIndex = slot === undefined ? -1 : 0;
      const rmBtn = node.querySelector(".item-rm");
      if (rmBtn) rmBtn.tabIndex = slot === undefined ? -1 : 0;
      if (slot === undefined) {
        node.classList.remove("far");
        node.style.setProperty("--s", "0.6");
        continue;
      }
      const far = Math.abs(slot) === 2;
      if (far && width < 900) node.classList.remove("show");
      node.classList.toggle("far", far);
      node.style.setProperty("--x", `${Math.sign(slot) * width * (width < 900 ? 0.36 : far ? 0.415 : 0.262)}px`);
      node.style.setProperty("--s", far ? "0.86" : "1");
    }
  }

  function spin(step) {
    state.focus += step;
    placeItems();
  }

  /* ---------- ZERO-GHOSTING crisp 360 horizontal turntable & zero-hallucination engine ---------- */

  const frontView = () => (state.look && !state.comparing ? state.look : state.person);

  function currentHoloKey() {
    if (!state.person) return "";
    if (!state.look || state.comparing) return `base:${state.person.key}`;
    return `look:${outfitKey(state.person, state.worn)}`;
  }

  function currentOutfitSummary() {
    const active = state.worn.filter((g) => g.visible !== false);
    if (!active.length || state.comparing) {
      const base = state.person && state.person.appearance && state.person.appearance.base_outfit;
      if (base) return String(base).slice(0, 240);
      return state.person && state.person.mannequin
        ? "plain crisp white short-sleeve crewneck t-shirt and medium-blue straight jeans ONLY (NO jacket, NO coat, NO blazer)"
        : "";
    }
    const hasOuter = active.some((g) => g.category === "outer");
    const desc = active
      .map((g) => `${g.brand ? g.brand + " " : ""}${g.name} (${g.category})`)
      .join(", ")
      .slice(0, 190);
    return hasOuter ? desc : `${desc} — NO outer jacket, NO coat, NO blazer`;
  }

  function frameNode(node, ratio, box) {
    const [x0, y0, x1, y1] = box || (state.person && state.person.box) || [0.2, 0.05, 0.8, 0.96];
    const area = $("person");
    const mobile = matchMedia("(max-width: 820px)").matches;
    const cut = y1 > 0.97;
    const w = area.clientWidth;
    // Constant space for the outfit dock so the shoes always stay visible and the avatar never jumps.
    // Only a half-body photo may run behind the dock; shoes near the edge of a full-length render never do.
    const half = cut && state.person && state.person.full_body === false;
    const reserve = half ? 0 : mobile ? 44 : 176;
    const h = area.clientHeight - reserve;
    if (!w || h <= 0) return;
    const height = Math.min(h / (y1 - y0), w / ((x1 - x0) * ratio));
    const width = height * ratio;
    Object.assign(node.style, {
      height: `${height}px`,
      width: `${width}px`,
      left: `${w / 2 - ((x0 + x1) / 2) * width}px`,
      top: `${h - y1 * height + (half && !mobile ? 4 : 0)}px`,
    });
  }

  function layoutPerson() {
    const rig = $("holo-rig");
    for (const node of rig.querySelectorAll(".fig, .sweep")) {
      const box = node.dataset.box ? JSON.parse(node.dataset.box) : state.person && state.person.box;
      frameNode(node, Number(node.dataset.ratio) || 0.75, box);
    }
  }

  async function mountAngleLayer(key, view, gen) {
    if (gen !== renderGen) return null;
    if (mountedImgs.has(key)) return mountedImgs.get(key);
    const img = el("img", { class: "fig", src: view.cutout, alt: "360도 가상 피팅 모습", draggable: "false" });
    img.style.opacity = "0";
    img.dataset.key = key;
    if (view.box) img.dataset.box = JSON.stringify(view.box);
    await img.decode().catch(() => {});
    if (gen !== renderGen) return null;
    const prev = mountedImgs.get(key);
    if (prev) prev.remove();
    img.dataset.ratio = String(img.naturalHeight > 0 ? img.naturalWidth / img.naturalHeight : 0.75);
    $("holo-rig").append(img);
    mountedImgs.set(key, img);
    frameNode(img, Number(img.dataset.ratio), view.box);
    return img;
  }

  function updateProgressPill() {
    // 360° frames stream silently in the background with no intrusive UI badge.
  }

  // CRITICAL ZERO-GHOSTING RENDERER:
  // ALWAYS render EXACTLY ONE .fig in #holo-rig at opacity=1 and ALL others strictly at opacity=0!
  function paintSeamlessFrame() {
    const rig = $("holo-rig");
    if (!mountedImgs.size) return;

    let activeImg = null;
    const moving = Boolean(live && live.player.ready && live.view === frontView());
    $("person").classList.toggle("moving", moving);
    if (moving) {
      activeImg = live.player.canvas;
      const scrubbed = state.userDragged && live.player.scrub(state.yaw);
      const lean = state.userDragged && !scrubbed ? Math.sin((state.yaw * Math.PI) / 180) * 12 : 0;
      rig.style.setProperty("--tilt", `${lean.toFixed(1)}deg`);
    } else if (!state.userDragged && state.look && !state.comparing) {
      const sequence = ["0", ...MOTION_KEYS.filter((k) => mountedImgs.has(k))];
      const activeKey = sequence[state.motionIdx % sequence.length] || "0";
      rig.style.setProperty("--tilt", "0deg");
      activeImg = mountedImgs.get(activeKey) || mountedImgs.values().next().value;
    } else {
      const availDegs = TURNTABLE_DEGS.filter((d) => mountedImgs.has(String(d)));
      if (!availDegs.length) return;
      const yaw = ((state.yaw % 360) + 360) % 360;
      let bestDeg = availDegs[0];
      let bestSigned = 360;
      for (const d of availDegs) {
        const diff = ((yaw - d + 540) % 360) - 180;
        if (Math.abs(diff) < Math.abs(bestSigned)) {
          bestSigned = diff;
          bestDeg = d;
        }
      }
      const tilt = Math.max(-10, Math.min(10, bestSigned * 0.28));
      rig.style.setProperty("--tilt", `${tilt.toFixed(1)}deg`);
      activeImg = mountedImgs.get(String(bestDeg)) || mountedImgs.values().next().value;
      const turned = paintSpin(yaw);
      if (turned) {
        activeImg = turned;
        rig.style.setProperty("--tilt", "0deg");
      }
    }

    for (const node of rig.querySelectorAll(".fig")) {
      node.style.opacity = node === activeImg ? "1" : "0";
      node.classList.toggle("on", node === activeImg);
    }
  }

  /* The default character carries a filmed full turn: one canvas, dozens of real frames, no snapping. */
  let spin360 = null;
  function mountSpin(person, gen) {
    if (!person.spin) return;
    const { path, count, width, height, box } = person.spin;
    const canvas = el("canvas", { class: "fig", width: String(width), height: String(height) });
    canvas.style.opacity = "0";
    canvas.dataset.box = JSON.stringify(box);
    canvas.dataset.ratio = String(width / height);
    const mine = { canvas, count, frames: new Array(count), drawn: -1, person: person.key };
    spin360 = mine;
    $("holo-rig").append(canvas);
    frameNode(canvas, width / height, box);
    // Coarse turn first, then every frame in between.
    const order = [...Array(count).keys()].sort((a, b) => (a % 6 ? 1 : 0) - (b % 6 ? 1 : 0) || a - b);
    let next = 0;
    const pump = async () => {
      while (next < order.length && gen === renderGen) {
        const i = order[next++];
        const img = new Image();
        img.src = path.replace("{i}", String(i).padStart(2, "0"));
        try {
          await img.decode();
          mine.frames[i] = img;
        } catch {
          // A missing frame is simply skipped; its neighbours cover it.
        }
      }
    };
    for (let w = 0; w < 6; w++) pump();
  }
  function paintSpin(yaw) {
    const s = spin360;
    if (!s || !s.canvas.isConnected || state.look || s.person !== state.person.key) return null;
    const want = (s.count - Math.round((yaw / 360) * s.count)) % s.count; // filmed the other way round
    if (want === 0) return null; // the sharp still photo is the front
    for (let d = 0; d <= 3; d++) {
      for (const i of [want + d, want - d]) {
        const k = (i + s.count) % s.count;
        if (!s.frames[k]) continue;
        if (s.drawn !== k) {
          const ctx = s.canvas.getContext("2d");
          ctx.clearRect(0, 0, s.canvas.width, s.canvas.height);
          ctx.drawImage(s.frames[k], 0, 0, s.canvas.width, s.canvas.height);
          s.drawn = k;
        }
        return s.canvas;
      }
    }
    return null;
  }

  /* ---------- living avatar: the still hands over to filmed clips of the same outfit ---------- */

  const Motion = window.AtelierMotion;
  const Studio = window.AtelierStudio || null;
  const GREET_MODELS = new Set(["model_host", "model_muse"]);
  const GREET_VER = "1";
  let motionOn = false;
  let live = null; // { view, player, rec }
  let greetPendingFor = "";
  let greetManifestPromise = null;
  const greetClipPromises = new Map();
  function loadGreetManifest() {
    if (!greetManifestPromise) {
      greetManifestPromise = fetch(`/assets/motion/greet.json?v=${GREET_VER}`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null);
    }
    return greetManifestPromise;
  }
  function loadGreetClip(mid) {
    if (!GREET_MODELS.has(mid)) return Promise.resolve(null);
    if (!greetClipPromises.has(mid)) {
      const p = Promise.all([
        loadGreetManifest(),
        fetch(`/assets/motion/greet_${mid}.mp4?v=${GREET_VER}`)
          .then((r) => (r.ok ? r.blob() : null))
          .catch(() => null),
      ])
        .then(([manifest, blob]) => {
          const meta = manifest && manifest[mid];
          if (!meta || !blob) {
            greetClipPromises.delete(mid);
            return null;
          }
          return { url: URL.createObjectURL(blob), meta };
        })
        .catch(() => {
          greetClipPromises.delete(mid);
          return null;
        });
      greetClipPromises.set(mid, p);
    }
    return greetClipPromises.get(mid);
  }
  const timings = (window.atelierTimings = []); // one record per outfit change, in seconds since the click
  const since = (rec) => Math.round(performance.now() - rec.t0) / 1000;

  let noteTimer = 0;
  function note(text) {
    const node = $("stage-note");
    clearInterval(noteTimer);
    node.hidden = !text;
    if (!text) return;
    const from = performance.now();
    const tick = () => { node.textContent = `${text} ${Math.floor((performance.now() - from) / 1000)}초`; };
    tick();
    noteTimer = setInterval(tick, 1000);
  }

  function syncPoseBar(current, readySet, pendingSet) {
    const bar = $("pose-bar");
    if (!bar) return;
    const show = Boolean(motionOn && live && live.player.usable && !state.busy);
    bar.hidden = !show;
    if (!show) return;
    const full = !state.person || state.person.full_body !== false;
    for (const btn of bar.querySelectorAll("button[data-pose]")) {
      const k = btn.dataset.pose;
      btn.hidden = !full && k !== "idle" && k !== "side";
      btn.setAttribute("aria-pressed", String(current === k || (current === "greet" && k === "idle")));
      btn.classList.toggle("wait", !readySet.has(k));
      btn.classList.toggle("filming", pendingSet.has(k));
    }
  }

  function dropLive() {
    const old = live;
    live = null;
    if (old) old.player.destroy();
    syncPoseBar("", new Set(), new Set());
  }

  function cutoutHash(str) {
    const s = typeof str === "string" ? str : "";
    const len = s.length;
    if (!len) return "0";
    let h = 0x811c9dc5;
    const stride = Math.max(1, Math.floor(len / 2048));
    for (let i = 0; i < len; i += stride) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 0x01000193);
    }
    for (let i = Math.max(0, len - 32); i < len; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 0x01000193);
    }
    return `h${len.toString(36)}-${(h >>> 0).toString(36)}`;
  }

  async function startMotion(view, rec) {
    if (!motionOn || view !== frontView() || (live && live.view === view)) return;
    dropLive();
    const isBase = view === state.person;
    const wantGreet = Boolean(isBase && view.id && greetPendingFor === view.id && !state.comparing && !state.busy && !Motion.reduced.matches);
    if (wantGreet) greetPendingFor = "";
    const entry = { view, rec, player: null, key: "", body: null };
    entry.player = new Motion.Player(
      (player) => {
        if (live !== entry) return;
        abortStaleHologram();
        if (rec) rec.moving ??= since(rec);
        frameNode(player.canvas, Number(player.canvas.dataset.ratio), JSON.parse(player.canvas.dataset.box));
        if (state.busy) {
          $("holo-rig").querySelectorAll(".sweep").forEach((n) => n.remove());
          player.shine(true);
        } else note("");
        paintSeamlessFrame();
        player.emitState();
      },
      (cur, readySet, pendingSet) => { if (live === entry) syncPoseBar(cur, readySet, pendingSet); },
      wantGreet ? "greet" : isBase ? "idle" : rec && rec.action === "take_off" ? "idle" : "turn"
    );
    if (!entry.player.usable) {
      if (view === frontView() && !state.busy) ensureHologramFrames("", true, true);
      return;
    }
    live = entry;
    $("holo-rig").append(entry.player.canvas);
    const worn = isBase ? [] : state.worn.filter((g) => g.visible !== false);
    const isPrivate = Boolean((!state.person.id) || worn.some((g) => g.mine));
    const wornBag = worn.find((g) => garmentSlot(g) === "bag");
    const bagSide = !isBase && wornBag
      ? (isConcreteBagStyle(wornBag.style)
          ? wornBag.style
          : isConcreteBagStyle(view.bag_side)
            ? view.bag_side
            : isConcreteBagStyle(state.look && state.look.bag_side)
              ? state.look.bag_side
              : "")
      : "";
    const body = {
      ...(isBase && view.id ? { person_id: view.id } : { cutout: view.cutout, box: view.box }),
      full_body: state.person.full_body !== false,
      has_outer: worn.some((g) => g.category === "outer"),
      fresh: Boolean((rec && rec.source === "new") || (isBase && view._fresh)),
      isPrivate,
      persist: isBase || view.verified !== false,
      ...(bagSide ? { bag_side: bagSide } : {}),
      required_items: worn.map((g) => ({
        name: `${g.brand ? g.brand + " " : ""}${g.name}`.slice(0, 60),
        category: g.category,
        slot: garmentSlot(g),
        style: g.style || "auto",
      })),
    };
    if (isBase && view._fresh) delete view._fresh;
    const key = isBase ? `base:${state.person.key}` : `look:${outfitKey(state.person, state.worn)}:${cutoutHash(view.cutout || "")}`;
    entry.key = key;
    entry.body = body;
    const wanted = (filming) => live === entry && !(filming && state.busy);
    const onClip = (kind, clip) => {
      if (rec) rec[kind] ??= since(rec);
      entry.player.add(kind, clip);
    };
    const onPending = (kind, on) => {
      if (live !== entry) return;
      entry.player.setPending(kind, on);
      if (!on && entry.player.ready && !state.busy && entry.player.pending.size === 0) note("");
    };
    entry.ensurePose = (kind) => Motion.requestPose(key, body, kind, wanted, onClip, onPending);
    const onFilming = () => { if (live === entry && !state.busy && !entry.player.ready) note("움직임 만드는 중"); };
    if (wantGreet) {
      const mid = view.id;
      const greetDone = loadGreetClip(mid).then((clip) => {
        if (clip && live === entry) entry.player.add("greet", clip);
        for (const other of GREET_MODELS) if (other !== mid) loadGreetClip(other);
        return Boolean(clip);
      });
      // Let the compact greeting blob win first-frame bandwidth before fetching the 5 larger pose clips.
      await Promise.race([greetDone, new Promise((r) => setTimeout(r, 1800))]);
      if (live !== entry) return;
    }
    Motion.ensure(key, body, wanted, onClip, onPending, onFilming)
      .catch(() => {})
      .finally(() => {
        if (live !== entry || state.busy) return;
        note("");
        if (!entry.player.has("idle") && !entry.player.has("turn") && !entry.player.ready) {
          setTimeout(() => { if (live === entry && !entry.player.ready) ensureHologramFrames("", true, true); }, 1500);
        }
      });
  }

  /* The new outfit is revealed from head to toe while the old one is hidden along the same line: never two at once. */
  const WIPE = { duration: 460, easing: "cubic-bezier(0.4, 0, 0.2, 1)", fill: "both" };
  async function wipe(leaving, arriving) {
    const rig = $("holo-rig");
    for (const stale of rig.querySelectorAll(".leaving")) {
      if (stale !== leaving) stale.remove();
    }
    if (!leaving || Motion.reduced.matches || !leaving.isConnected) return;
    leaving.classList.remove("fig", "on");
    leaving.classList.add("leaving");
    const out = leaving.animate([{ clipPath: "inset(0 -20% 0 -20%)" }, { clipPath: "inset(100% -20% 0 -20%)" }], WIPE);
    const into = arriving.animate([{ clipPath: "inset(0 -20% 100% -20%)" }, { clipPath: "inset(0 -20% -5% -20%)" }], WIPE);
    await Promise.all([out.finished, into.finished]).catch(() => {});
    if (arriving.isConnected && !arriving.classList.contains("leaving")) into.cancel();
    if (leaving.isConnected) leaving.remove();
  }

  /* The chosen garment travels from where it was tapped to the avatar. */
  let press = null;
  addEventListener("pointerdown", (e) => { press = { x: e.clientX, y: e.clientY, at: performance.now() }; }, { capture: true, passive: true });
  function flyIn(g) {
    if (!g || !press || performance.now() - press.at > 1500 || Motion.reduced.matches) return;
    const src = g.cutout || g.image;
    const area = $("person").getBoundingClientRect();
    if (!src || !area.width) return;
    const img = el("img", { class: "fly", src, alt: "", "aria-hidden": "true" });
    document.body.append(img);
    const size = 120;
    const low = { bottom: 0.55, shoes: 0.85, legwear: 0.8 }[g.category] || 0.32;
    const to = `translate(${area.left + area.width / 2 - size / 2}px, ${area.top + area.height * low - size / 2}px)`;
    img
      .animate(
        [
          { transform: `translate(${press.x - size / 2}px, ${press.y - size / 2}px) scale(0.7)`, opacity: 0 },
          { transform: `translate(${press.x - size / 2}px, ${press.y - size / 2 - 24}px) scale(1)`, opacity: 1, offset: 0.2 },
          { transform: `${to} scale(1.15)`, opacity: 0.95, offset: 0.85 },
          { transform: `${to} scale(0.9)`, opacity: 0 },
        ],
        { duration: 720, easing: "cubic-bezier(0.3, 0, 0.2, 1)" }
      )
      .finished.catch(() => {})
      .finally(() => img.remove());
  }

  let resumeTimer = 0;
  function resumeSoon() {
    clearTimeout(resumeTimer);
    if (!live || !live.player.ready) return;
    resumeTimer = setTimeout(() => {
      if (!live || $("person").classList.contains("dragging")) return;
      state.userDragged = false;
      state.yaw = 0;
      live.player.release();
      paintSeamlessFrame();
    }, 900);
  }

  let motionTimer = null;
  function restartMotionLoop() {
    if (motionTimer) clearInterval(motionTimer);
    motionTimer = setInterval(() => {
      if (state.userDragged || state.busy || !state.look || state.comparing) return;
      const readyMotions = MOTION_KEYS.filter((k) => mountedImgs.has(k));
      if (!readyMotions.length) return;
      state.motionIdx = (state.motionIdx + 1) % (readyMotions.length + 1);
      paintSeamlessFrame();
    }, 3800);
  }

  async function renderPerson(resetOrbit = false, rec = null) {
    const view = frontView();
    if (!view) return;
    if (motionOn && live && live.view === view && live.player.ready) {
      if (resetOrbit) Object.assign(state, { yaw: 0, userDragged: false });
      layoutPerson();
      paintSeamlessFrame();
      return;
    }
    const gen = ++renderGen;
    if (resetOrbit) {
      stopInertia();
      state.yaw = 0;
      state.userDragged = false;
      state.motionIdx = 0;
    }
    const rig = $("holo-rig");
    const oldNodes = [...rig.querySelectorAll(".fig")];
    mountedImgs.clear();

    const frontImg = await mountAngleLayer("0", view, gen);
    if (!frontImg || gen !== renderGen || view !== frontView()) {
      if (frontImg) frontImg.remove();
      return;
    }
    // Immediately remove previous look's nodes BEFORE painting or mounting extra angles (ZERO double exposure!)
    if (motionOn) {
      const old = live;
      live = null;
      const snapKey = outfitKey(state.person, state.worn);
      const leaving = oldNodes.find((n) => n.classList.contains("on"));
      oldNodes.forEach((n) => n !== leaving && n.remove());
      rig.querySelectorAll(".leaving").forEach((n) => n !== leaving && n.remove());
      paintSeamlessFrame();
      if (leaving) leaving.style.opacity = "1";
      if (rec) rec.still ??= since(rec);
      wipe(leaving, frontImg).finally(() => {
        if (leaving) leaving.remove();
        if (old) old.player.destroy();
        if (
          gen === renderGen &&
          !state.busy &&
          !dressInFlight &&
          view === frontView() &&
          state.person &&
          outfitKey(state.person, state.worn) === snapKey
        ) {
          startMotion(view, rec);
        }
      });
      return;
    }
    oldNodes.forEach((n) => n.remove());
    if (!state.look && state.person.spin) mountSpin(state.person, gen);
    paintSeamlessFrame();
    updateProgressPill();

    const cache = holoCache.get(currentHoloKey());
    if (cache) {
      for (const [k, v] of cache.entries()) {
        if (gen !== renderGen) return;
        await mountAngleLayer(k, v, gen);
      }
    }
    if (gen !== renderGen) return;
    paintSeamlessFrame();
    updateProgressPill();
  }

  function setSweep(on) {
    const rig = $("holo-rig");
    rig.querySelectorAll(".sweep").forEach((n) => n.remove());
    if (live && live.player.ready) {
      live.player.shine(on);
      return;
    }
    if (!on) return;
    const view = frontView();
    const fig = mountedImgs.get("0") || rig.querySelector(".fig");
    const node = el("div", { class: "sweep" });
    node.dataset.ratio = fig ? fig.dataset.ratio : "0.75";
    const cutout = view && typeof view.cutout === "string" ? view.cutout : "";
    if (isSafeRasterDataUrl(cutout) || /^\/assets\/[A-Za-z0-9_./-]+$/.test(cutout)) {
      node.style.maskImage = `url("${cutout}")`;
      node.style.webkitMaskImage = `url("${cutout}")`;
    }
    rig.append(node);
    layoutPerson();
  }

  function abortStaleHologram() {
    if (holoAbort) {
      holoAbort.abort();
      holoAbort = null;
    }
  }

  async function ensureHologramFrames(priorityKey = "", includeMotions = true, fallback = false) {
    if (motionOn && !fallback) return; // the filmed turn replaces separately drawn angles
    const base = frontView();
    if (!base) return;
    if (!state.look && state.person.spin) return; // already filmed
    const key = currentHoloKey();
    if (!holoCache.has(key)) holoCache.set(key, new Map());
    if (!holoPending.has(key)) holoPending.set(key, new Set());
    if (!holoFailed.has(key)) holoFailed.set(key, new Set());
    const cache = holoCache.get(key);
    const pending = holoPending.get(key);
    const failed = holoFailed.get(key);
    const wanted = includeMotions && state.look && !state.comparing
      ? [...MOTION_KEYS, ...TURNTABLE_KEYS]
      : [...TURNTABLE_KEYS];

    // Skip already-cached AND already-QA-rejected angles so dragging NEVER triggers an infinite retry storm!
    if (wanted.every((k) => cache.has(k) || failed.has(k))) return;

    if (holoRunning.has(key)) {
      const q = holoQueues.get(key);
      if (q && priorityKey && priorityKey !== "0") {
        const idx = q.indexOf(priorityKey);
        if (idx > 0) {
          q.splice(idx, 1);
          q.unshift(priorityKey);
        }
      }
      return;
    }

    abortStaleHologram();
    const ctrl = new AbortController();
    holoAbort = ctrl;
    const job = ++state.holoJob;
    holoRunning.add(key);
    updateProgressPill();

    let baseDataUrl;
    try {
      baseDataUrl = await imageUrlToDataUrl(base.photo);
    } catch {
      holoRunning.delete(key);
      updateProgressPill();
      return;
    }
    if (job !== state.holoJob || currentHoloKey() !== key || ctrl.signal.aborted) {
      holoRunning.delete(key);
      updateProgressPill();
      return;
    }

    const queue = wanted.filter((k) => !cache.has(k) && !pending.has(k) && !failed.has(k));
    if (priorityKey && priorityKey !== "0" && queue.includes(priorityKey)) {
      queue.splice(queue.indexOf(priorityKey), 1);
      queue.unshift(priorityKey);
    }
    if (!queue.length) {
      holoRunning.delete(key);
      updateProgressPill();
      return;
    }
    holoQueues.set(key, queue);

    if (holoCache.size > 6) {
      for (const candidate of [...holoCache.keys()]) {
        if (holoCache.size <= 6) break;
        if (candidate !== key && !holoRunning.has(candidate)) {
          holoCache.delete(candidate);
          holoPending.delete(candidate);
          holoFailed.delete(candidate);
          holoQueues.delete(candidate);
        }
      }
    }

    const faceRefs = (state.person && state.person.face_refs) || [];
    const outfitSummary = currentOutfitSummary();
    const appearance = effectiveAppearance();
    const activeWorn = state.worn.filter((g) => g.visible !== false);
    const originalUnreplacedUpper = Boolean(
      state.person &&
        !state.person.id &&
        state.person.mannequin === false &&
        !activeWorn.some((g) => g.category === "top" || g.category === "dress" || g.category === "outer")
    );
    const hasOuter = Boolean(
      originalUnreplacedUpper || (!state.comparing && activeWorn.some((g) => g.category === "outer"))
    );
    const requiredItems = !state.comparing
      ? activeWorn.map((g) => ({
          name: `${g.brand ? g.brand + " " : ""}${g.name}`.slice(0, 60),
          category: g.category,
          slot: garmentSlot(g),
          style: g.style || "auto",
        }))
      : [];
    const workers = Math.min(3, queue.length);
    const runWorker = async () => {
      while (queue.length && job === state.holoJob && currentHoloKey() === key && !ctrl.signal.aborted) {
        const angle = queue.shift();
        if (!angle || cache.has(angle) || pending.has(angle) || failed.has(angle)) continue;
        pending.add(angle);
        try {
          const res = await postJson(
            "/api/hologram/angle",
            {
              photo: baseDataUrl,
              angle,
              face_refs: faceRefs.slice(0, 3),
              outfit_summary: outfitSummary,
              appearance,
              has_outer: hasOuter,
              required_items: requiredItems,
            },
            ctrl.signal
          );
          if (ctrl.signal.aborted) break;
          cache.set(angle, res);
          if (currentHoloKey() === key) {
            const gen = renderGen;
            await mountAngleLayer(angle, res, gen);
            if (gen === renderGen && currentHoloKey() === key) {
              paintSeamlessFrame();
              updateProgressPill();
            }
          }
        } catch {
          if (!ctrl.signal.aborted) failed.add(angle);
        } finally {
          pending.delete(angle);
        }
      }
    };
    try {
      await Promise.all(Array.from({ length: workers }, runWorker));
    } finally {
      holoRunning.delete(key);
      holoQueues.delete(key);
      if (holoAbort === ctrl) holoAbort = null;
      if (currentHoloKey() === key) updateProgressPill();
    }
  }

  function wireSeamless360Drag() {
    const area = $("person");
    let drag = null;
    let vel = 0;
    let lastMoveAt = 0;
    let inertiaRaf = 0;

    stopInertia = () => {
      if (inertiaRaf) {
        cancelAnimationFrame(inertiaRaf);
        inertiaRaf = 0;
      }
      vel = 0;
      area.classList.remove("coasting");
    };

    function runInertia() {
      if (Math.abs(vel) < 0.08) {
        stopInertia();
        resumeSoon();
        return;
      }
      state.yaw = (((state.yaw + vel) % 360) + 360) % 360;
      vel *= 0.91;
      paintSeamlessFrame();
      inertiaRaf = requestAnimationFrame(runInertia);
    }

    area.addEventListener("pointerdown", (e) => {
      if ((e.button !== 0 && e.pointerType === "mouse") || drag) return;
      e.stopPropagation();
      stopInertia();
      area.setPointerCapture(e.pointerId);
      area.classList.add("dragging");
      lastMoveAt = performance.now();
      drag = { id: e.pointerId, lastX: e.clientX, moved: false, startedScan: false };
    });

    area.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.lastX;
      drag.lastX = e.clientX;
      if (Math.abs(dx) > 1) {
        drag.moved = true;
        state.userDragged = true;
        lastMoveAt = performance.now();
      }
      const step = dx * 0.72;
      vel = step;
      state.yaw = (((state.yaw + step) % 360) + 360) % 360;
      paintSeamlessFrame();
      if (drag.moved && !drag.startedScan) {
        drag.startedScan = true;
        const snapped = String((Math.round(state.yaw / 45) * 45) % 360);
        ensureHologramFrames(snapped, Boolean(state.look));
      }
    });

    const endDrag = (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const didMove = drag.moved;
      drag = null;
      area.classList.remove("dragging");
      if (didMove) {
        if (performance.now() - lastMoveAt > 80) vel = 0;
        if (Math.abs(vel) > 0.35) {
          area.classList.add("coasting");
          inertiaRaf = requestAnimationFrame(runInertia);
        } else resumeSoon();
        const snapped = String((Math.round(state.yaw / 45) * 45) % 360);
        ensureHologramFrames(snapped, Boolean(state.look));
      }
    };
    area.addEventListener("pointerup", endDrag);
    area.addEventListener("pointercancel", endDrag);
    area.addEventListener("dblclick", () => {
      stopInertia();
      state.yaw = 0;
      state.userDragged = false;
      state.motionIdx = 0;
      if (!(live && live.player.turnNow())) paintSeamlessFrame();
    });
    document.addEventListener("visibilitychange", () => live && live.player.pause(document.hidden));
    const bar = $("pose-bar");
    if (bar) {
      bar.addEventListener("click", (e) => {
        const btn = e.target.closest("button[data-pose]");
        if (!btn || !live || state.busy) return;
        const k = btn.dataset.pose;
        state.userDragged = false;
        state.yaw = 0;
        stopInertia();
        if (!live.player.playPose(k) && live.ensurePose) {
          live.ensurePose(k);
          note(`${btn.textContent} 만드는 중`);
        }
      });
    }
  }

  /* ---------- layered trying-on + per-item live size recommendation ---------- */

  function outfitKey(base, list) {
    return `${base.key}|${list
      .filter((g) => g.visible !== false)
      .slice()
      .sort((a, b) => (ORDER[a.category] ?? 9) - (ORDER[b.category] ?? 9) || String(a.id).localeCompare(String(b.id)))
      .map((g) => `${g.id}:${g.style || "auto"}`)
      .join("+")}`;
  }

  function nextOutfit(g, worn = state.worn) {
    // STRICT BODY-SLOT METADATA ENGINE:
    // NEVER evict an item from a DIFFERENT body slot (e.g., wearing a hat MUST NEVER remove sunglasses, scarf, watch, or bag)!
    const newSlot = garmentSlot(g);
    let rest = worn.filter((w) => w.id !== g.id && garmentSlot(w) !== newSlot);
    if (g.category === "dress") rest = rest.filter((w) => w.category !== "top" && w.category !== "bottom");
    if (g.category === "top" || g.category === "bottom") rest = rest.filter((w) => w.category !== "dress");
    const entry = {
      ...g,
      slot: newSlot,
      acc_slot: g.category === "accessory" ? newSlot : "",
      style: g.style || (g.category === "outer" ? "open" : "auto"),
      visible: true,
    };
    return [...rest, entry].sort((a, b) => (ORDER[a.category] ?? 9) - (ORDER[b.category] ?? 9));
  }

  const canWear = (g) => (g.category !== "shoes" && g.category !== "legwear") || state.person.full_body;

  async function wearMany(items) {
    const ok = items.filter((g) => canWear(g) && !isWorn(g));
    if (ok.length < items.length && items.some((g) => !canWear(g))) toast("신발은 전신 마네킹에서 신어볼 수 있습니다.");
    if (!ok.length) {
      clearChatProgress();
      return;
    }
    await dress(ok.reduce((outfit, g) => nextOutfit(g, outfit), state.worn), ok[ok.length - 1]);
  }

  async function wear(g) {
    if (isWorn(g)) return false;
    if (!canWear(g)) {
      toast("신발·하의 액세서리는 전신 마네킹이나 전신 사진에서 착용해 볼 수 있습니다.");
      return false;
    }
    await dress(nextOutfit(g), g);
    return true;
  }

  const takeOff = (g) => dress(state.worn.filter((w) => w.id !== g.id), null);

  function toggleLayerVisible(g) {
    const updated = state.worn.map((w) => (w.id === g.id ? { ...w, visible: w.visible === false } : w));
    dress(updated, null);
  }

  function fetchLiveSizeRec(activeItems) {
    const sjob = ++state.sizeJob;
    // Immediately clear stale sizing from any previous outfit so saveLook NEVER attaches wrong sizes!
    state.sizeRec = null;
    renderSizeRec();
    if (!activeItems.length) {
      sizePromise = null;
      syncLiveContext();
      return Promise.resolve(null);
    }
    const p = postJson("/api/size-recommend", {
      items: activeItems.map((g) => ({
        name: g.name,
        category: g.category,
        brand: g.designKey ? "" : g.brand || "",
        price: g.price || "",
        page: g.page || "",
      })),
      height_cm: state.profile.height_cm || null,
      weight_kg: state.profile.weight_kg || null,
      fit_pref: state.profile.fit_pref || "regular",
      appearance: effectiveAppearance(),
    })
      .then((res) => {
        if (sjob !== state.sizeJob) return null;
        state.sizeRec = res;
        renderSizeRec();
        syncLiveContext();
        return res;
      })
      .catch(() => {
        if (sjob === state.sizeJob) {
          state.sizeRec = null;
          renderSizeRec();
        }
        return null;
      });
    sizePromise = p;
    return p;
  }

  function renderSizeRec() {
    if ($("detail-sheet").open) renderDetailSheet();
    fillChatDetail();
  }

  function renderDetailSheet() {
    const active = state.worn.filter((g) => g.visible !== false);
    if (!active.length) {
      $("detail-body").replaceChildren(el("p", { class: "empty" }, "현재 착용 중인 의류가 없습니다."));
      return;
    }
    $("detail-body").replaceChildren(...detailNodes(active));
  }

  /* One product view, used by the detail sheet and by the live chat. */
  function detailNodes(active) {
    const rec = state.sizeRec;
    const perMap = new Map();
    const catMap = new Map();
    const normKey = (s) => String(s || "").trim().toLowerCase().replace(/\s+/g, " ");
    if (rec && Array.isArray(rec.per_item)) {
      for (const row of rec.per_item) {
        perMap.set(`${row.category}|${normKey(row.name)}`, row);
        perMap.set(normKey(row.name), row);
        if (row.brand) perMap.set(normKey(`${row.brand} ${row.name}`), row);
        if (row.category && row.category !== "accessory" && !catMap.has(row.category)) catMap.set(row.category, row);
      }
    }
    const hasMetrics = Boolean(state.profile.height_cm || state.profile.weight_kg);
    const sizeBox = rec
      ? el(
          "div",
          { class: "detail-size-box" },
          el("span", { class: "detail-size-badge" }, `추천 ${rec.recommended_size}`),
          el(
            "p",
            { class: "detail-size-summary" },
            hasMetrics ? rec.fit_summary : `${rec.fit_summary} (키와 몸무게를 넣으면 더 정확해집니다)`
          ),
          rec.tip ? el("p", { class: "detail-size-tip" }, rec.tip) : null
        )
      : el("div", { class: "detail-size-box" }, el("p", { class: "detail-size-tip" }, "맞춤 사이즈를 계산하고 있습니다..."));

    const list = el(
      "div",
      { class: "detail-list" },
      ...active.map((g) => {
        const match =
          perMap.get(`${g.category}|${normKey(g.name)}`) ||
          perMap.get(normKey(g.name)) ||
          (g.brand ? perMap.get(normKey(`${g.brand} ${g.name}`)) : null) ||
          (g.category !== "accessory" ? catMap.get(g.category) : null);
        return el(
          "div",
          { class: "detail-item" },
          el("img", { src: g.cutout, alt: "" }),
          el(
            "div",
            {},
            g.brand ? el("div", { class: "detail-item-brand" }, g.brand) : null,
            el("strong", {}, g.name),
            g.price ? el("div", { class: "detail-item-price" }, g.price) : null,
            sellerLine(g) ? el("div", { class: "detail-item-meta" }, sellerLine(g)) : null,
            match ? el("span", { class: "detail-item-size" }, `추천 ${match.recommended_size}`) : null,
            match && match.fit_note ? el("div", { class: "detail-item-meta" }, match.fit_note) : null,
            el("div", { class: "detail-item-actions" }, buyButton(g, "btn sm solid"))
          )
        );
      })
    );
    return [sizeBox, list];
  }

  function openDetailSheet() {
    renderDetailSheet();
    if (!$("detail-sheet").open) $("detail-sheet").showModal();
  }

  const visit = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
  function requestTryOn(base, active, signal, turn = 0) {
    const ordered = active
      .slice()
      .sort((a, b) => (ORDER[a.category] ?? 9) - (ORDER[b.category] ?? 9) || String(a.id).localeCompare(String(b.id)));
    const layers = ordered.map((g) => {
      const slot = garmentSlot(g);
      const common = {
        category: g.category,
        name: g.name,
        slot,
        acc_slot: g.category === "accessory" ? slot : "",
        style: g.style || "auto",
        visible: true,
      };
      const hasInline = typeof g.image === "string" && g.image.startsWith("data:image/");
      return hasInline ? { ...common, image: g.image } : { ...common, id: g.sourceId || g.id };
    });
    const allowExistingOuter = Boolean(
      !base.id &&
        base.mannequin === false &&
        !active.some((g) => g.category === "top" || g.category === "dress" || g.category === "outer")
    );
    return postJson(
      "/api/tryon",
      {
        ...(base.id ? { person_id: base.id } : { person: base.photo }),
        face_refs: base.face_refs || [],
        appearance: effectiveAppearance(),
        layers,
        allow_existing_outer: allowExistingOuter,
        ...(turn && motionOn ? { film: true, visit, turn, full_body: base.full_body !== false } : {}),
      },
      signal
    );
  }

  // A render takes ~15 s, so while the customer talks we draw the likely "take that off" results ahead of time.
  const REMOVALS_AHEAD = 3;
  const speculative = new Map(); // outfitKey -> { promise, ctrl }; dress() detaches & joins one already under way
  let speculativeBatch = 0;
  function cancelAllSpeculative() {
    speculativeBatch++;
    for (const [k, entry] of [...speculative.entries()]) {
      speculative.delete(k);
      try {
        entry.ctrl.abort();
      } catch {
        // Ignore already aborted controller.
      }
    }
  }
  async function prepareRemovals(base, outfit) {
    cancelAllSpeculative();
    const batch = speculativeBatch;
    // Outer layers and accessories come off most often, and nothing is worth drawing for an outfit already left behind.
    const rank = (w) => (["outer", "headwear", "eyewear", "neckwear"].includes(garmentSlot(w)) ? 0 : 1);
    const now = outfitKey(base, outfit);
    await new Promise((r) => setTimeout(r, 1200));
    if (batch !== speculativeBatch || dressInFlight || state.busy || state.person !== base || outfitKey(base, state.worn) !== now) return;
    for (const g of outfit.filter((w) => w.visible !== false).sort((a, b) => rank(a) - rank(b)).slice(0, REMOVALS_AHEAD)) {
      const rest = outfit.filter((w) => w.id !== g.id);
      const active = rest.filter((w) => w.visible !== false);
      const key = outfitKey(base, rest);
      if (!active.length || rendered.has(key) || speculative.has(key)) continue;
      if (await loadRendered(key)) continue;
      if (batch !== speculativeBatch || dressInFlight || state.busy || state.person !== base || outfitKey(base, state.worn) !== now) return;
      const ctrl = new AbortController();
      const entry = { promise: null, ctrl };
      const promise = requestTryOn(base, active, ctrl.signal)
        .then((result) => {
          if (result && result.verified !== false) keepRendered(key, result);
          return result;
        })
        .finally(() => {
          if (speculative.get(key) === entry) speculative.delete(key);
        });
      promise.catch(() => {}); // unused guesses may fail silently; dress() handles the ones it joins
      entry.promise = promise;
      speculative.set(key, entry);
    }
  }
  const LOOK_DB_NAME = "atelier-looks";
  const LOOK_DB_STORE = "looks";
  const LOOK_DB_MAX = 60;
  const LOOK_DB_MAX_BYTES = 140 * 1024 * 1024;
  const lookDb = new Promise((resolve) => {
    try {
      const req = indexedDB.open(LOOK_DB_NAME, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(LOOK_DB_STORE)) {
          req.result.createObjectStore(LOOK_DB_STORE, { keyPath: "key" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
  async function loadRendered(key) {
    if (rendered.has(key)) return rendered.get(key);
    const d = await lookDb;
    if (!d) return null;
    const result = await new Promise((resolve) => {
      try {
        const tx = d.transaction(LOOK_DB_STORE, "readwrite");
        const st = tx.objectStore(LOOK_DB_STORE);
        const r = st.get(key);
        r.onsuccess = () => {
          const row = r.result;
          if (!row || !row.result) return resolve(null);
          row.at = Date.now();
          st.put(row);
          resolve(row.result);
        };
        r.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
    if (result) {
      rendered.set(key, result);
      if (rendered.size > 64) rendered.delete(rendered.keys().next().value);
    }
    return result;
  }
  const PRIVATE_KEY_RE = /(?:^|[:|+])(?:me|live|imp|mine|search|trend|design)-/;
  async function clearPrivateLooks() {
    for (const k of [...rendered.keys()]) {
      if (PRIVATE_KEY_RE.test(String(k))) rendered.delete(k);
    }
    const d = await lookDb;
    if (!d) return;
    await new Promise((resolve) => {
      try {
        const tx = d.transaction(LOOK_DB_STORE, "readwrite");
        const st = tx.objectStore(LOOK_DB_STORE);
        const keys = st.getAllKeys();
        keys.onsuccess = () => {
          for (const k of keys.result || []) {
            if (PRIVATE_KEY_RE.test(String(k))) st.delete(k);
          }
        };
        tx.oncomplete = tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }
  function keepRendered(key, result) {
    rendered.delete(key);
    rendered.set(key, result);
    if (rendered.size > 64) rendered.delete(rendered.keys().next().value);
    lookDb.then((d) => {
      if (!d || !result) return;
      try {
        const size = (result.photo ? result.photo.length : 0) + (result.cutout ? result.cutout.length : 0);
        const tx = d.transaction(LOOK_DB_STORE, "readwrite");
        const st = tx.objectStore(LOOK_DB_STORE);
        st.put({ key, result, size, at: Date.now() });
        const all = st.getAll();
        all.onsuccess = () => {
          const rows = (all.result || []).sort((a, b) => (a.at || 0) - (b.at || 0));
          let total = rows.reduce((s, r) => s + (r.size || 0), 0);
          while ((rows.length > LOOK_DB_MAX || total > LOOK_DB_MAX_BYTES) && rows.length > 1) {
            const drop = rows.shift();
            total -= drop.size || 0;
            st.delete(drop.key);
          }
        };
      } catch {
        // Ignore storage quota refusal; in-memory map still works.
      }
    });
  }

  function applyResolvedBagSide(base, requestedKey, result) {
    const side =
      result && isConcreteBagStyle(result.bag_side)
        ? result.bag_side
        : result && result.resolved_styles && isConcreteBagStyle(result.resolved_styles.bag)
          ? result.resolved_styles.bag
          : "";
    if (!side) return false;
    let styleChanged = false;
    let touched = false;
    const nextWorn = state.worn.map((g) => {
      if (g.visible !== false && garmentSlot(g) === "bag") {
        if ((g.style || "auto") === "auto") {
          styleChanged = true;
          touched = true;
          return { ...g, style: side, bag_side: side };
        }
        if (g.bag_side !== side) {
          touched = true;
          return { ...g, bag_side: side };
        }
      }
      return g;
    });
    if (touched) state.worn = nextWorn;
    if (styleChanged && result.verified !== false) {
      const resolvedKey = outfitKey(base, state.worn);
      keepRendered(requestedKey, result);
      if (resolvedKey !== requestedKey) keepRendered(resolvedKey, result);
    }
    return styleChanged;
  }

  async function dress(outfit, added) {
    if (Studio) Studio.close(); // whatever changes on the avatar has to be seen
    abortStaleHologram();
    if (tryonAbort) {
      tryonAbort.abort();
      tryonAbort = null;
    }
    const job = ++state.job;
    const base = state.person;
    // While a render is in flight (including async cache lookup), "before" must stay the last outfit really shown.
    const wasInFlight = dressInFlight || state.busy;
    const before =
      wasInFlight && state.lastShown && state.lastShown.base === base
        ? state.lastShown
        : { base, worn: state.worn, look: state.look, sizeRec: state.sizeRec };
    state.lastShown = before;
    dressInFlight = true;
    if (before.look && before.look.verified !== false && before.worn.length) {
      keepRendered(outfitKey(base, before.worn), before.look);
    }
    const rec = { t0: performance.now(), action: added ? "wear" : outfit.length < state.worn.length ? "take_off" : "change", items: outfit.map((g) => g.id) };
    timings.push(rec);
    state.worn = outfit;
    state.comparing = false;
    syncLiveContext();

    const active = outfit.filter((g) => g.visible !== false);
    if (!active.length) {
      cancelAllSpeculative();
      state.sizeJob++;
      dressInFlight = false;
      Object.assign(state, { look: null, busy: false, sizeRec: null });
      state.lastShown = { base, worn: state.worn, look: null, sizeRec: null };
      setSweep(false);
      note("");
      clearChatProgress();
      refresh();
      rec.source = "ready";
      renderPerson(true, rec);
      syncLiveContext();
      await reconcilePendingAiFits(true, true, job);
      return;
    }

    flyIn(added);
    fetchLiveSizeRec(active);

    const key = outfitKey(base, outfit);
    let joined = null;
    if (speculative.has(key)) {
      joined = speculative.get(key);
      speculative.delete(key);
    }
    cancelAllSpeculative();
    if (joined) tryonAbort = joined.ctrl;

    const cachedLook = rendered.has(key) ? rendered.get(key) : await loadRendered(key);
    if (job !== state.job) return;
    if (cachedLook) {
      if (joined) {
        if (tryonAbort === joined.ctrl) tryonAbort = null;
        joined.ctrl.abort();
        joined = null;
      }
      dressInFlight = false;
      Object.assign(state, { look: cachedLook, busy: false });
      applyResolvedBagSide(base, key, cachedLook);
      state.lastShown = { base, worn: state.worn, look: state.look, sizeRec: state.sizeRec };
      rec.source = "ready";
      note("");
      await renderPerson(true, rec);
      if (job !== state.job) return;
      setSweep(false);
      clearChatProgress();
      refresh();
      syncLiveContext();
      ensureHologramFrames("", true);
      prepareRemovals(base, state.worn);
      await reconcilePendingAiFits(true, true, job);
      return;
    }

    state.busy = true;
    refresh(added);
    setSweep(true);
    note("입혀보는 중");
    const ctrl = joined ? joined.ctrl : new AbortController();
    tryonAbort = ctrl;
    try {
      // Quick successive taps end up as one render of the final outfit.
      if (!joined) await new Promise((r) => setTimeout(r, 250));
      if (job !== state.job || ctrl.signal.aborted) return;
      rec.source = joined ? "ahead" : "new";
      const result = await (joined ? joined.promise : requestTryOn(base, active, ctrl.signal, job));
      if (result.cached) rec.source = "kept";
      rec.attempts = result.attempts;
      if (job !== state.job || ctrl.signal.aborted) return;
      if (tryonAbort === ctrl) tryonAbort = null;
      const verified = result.verified !== false;
      dressInFlight = false;
      Object.assign(state, { look: result, busy: false });
      if (verified) {
        keepRendered(key, result);
      }
      applyResolvedBagSide(base, key, result);
      state.lastShown = { base, worn: state.worn, look: state.look, sizeRec: state.sizeRec };
      note("");
      await renderPerson(true, rec);
      if (job !== state.job) return;
      setSweep(false);
      clearChatProgress();
      refresh();
      syncLiveContext();
      let issueDetail = "";
      if (verified) {
        ensureHologramFrames("", true);
        prepareRemovals(base, state.worn);
      } else {
        const issues = [
          ...(Array.isArray(result.missing_items) ? result.missing_items : []),
          ...(Array.isArray(result.hallucinated_items) ? result.hallucinated_items : []),
        ];
        issueDetail = issues.length ? ` (${issues.join(", ")})` : "";
        toast(`착용 검증을 통과하지 못한 항목이 있습니다${issueDetail}. 다시 시도해 주세요.`);
      }
      await reconcilePendingAiFits(true, verified, job, issueDetail);
    } catch (err) {
      if (tryonAbort === ctrl) tryonAbort = null;
      if (job !== state.job || ctrl.signal.aborted) return;
      dressInFlight = false;
      note("");
      state.sizeJob++;
      const validIds = new Set(wardrobe().map((w) => w.id));
      const safeBeforeWorn = before.worn.filter((w) => validIds.has(w.id));
      if (safeBeforeWorn.length !== before.worn.length) {
        // Avoid stale visual/state desync when a deleted garment's takeOff failed!
        const fallbackKey = outfitKey(base, safeBeforeWorn);
        const fallbackLook = safeBeforeWorn.length ? rendered.get(fallbackKey) || null : null;
        Object.assign(state, {
          worn: fallbackLook ? safeBeforeWorn : [],
          look: fallbackLook,
          sizeRec: null,
          busy: false,
        });
        if (fallbackLook) fetchLiveSizeRec(safeBeforeWorn.filter((g) => g.visible !== false));
      } else {
        Object.assign(state, { worn: before.worn, look: before.look, sizeRec: before.sizeRec, busy: false });
      }
      state.lastShown = { base, worn: state.worn, look: state.look, sizeRec: state.sizeRec };
      setSweep(false);
      clearChatProgress();
      refresh();
      renderPerson(false);
      syncLiveContext();
      await reconcilePendingAiFits(false, false, job, err && err.message ? err.message : "");
      toast(err && err.message ? err.message : "처리하지 못했습니다. 다시 시도해 주세요.");
    }
  }

  function refresh(pending) {
    const active = state.worn.filter((g) => g.visible !== false);
    const latest = pending || active[active.length - 1];
    let titleText = "";
    if (state.busy) {
      titleText = pending ? `${objectOf(pending.name)} 입히는 중` : "코디를 맞추는 중";
    } else if (active.length === 1) {
      titleText = `${latest.brand ? latest.brand + " " : ""}${latest.name}`;
    } else if (active.length > 1) {
      titleText = `${latest.brand ? latest.brand + " " : ""}${latest.name} 외 ${active.length - 1}건`;
    } else {
      titleText = state.person && state.person.id
        ? "내 마네킹을 만들고 옷을 입혀보세요"
        : "입어볼 옷을 골라보세요";
    }
    $("card-title").textContent = titleText;

    $("open-detail").hidden = !active.length || state.busy;
    $("compare").hidden = !state.look || state.busy;
    $("compare").textContent = state.comparing ? "입은 모습" : "원래 모습";
    $("save").hidden = !state.look || state.busy;
    $("share").hidden = !state.look || state.busy;
    $("edit-design").hidden = state.busy || !wornDesign();
    document.body.classList.toggle("empty-dock", !active.length && !state.busy);
    if (live) live.player.emitState();
    else syncPoseBar("", new Set(), new Set());
    renderSizeRec();

    $("layers").replaceChildren(
      ...state.worn.map((g) => {
        const hiddenLayer = g.visible === false;
        return el("div", { class: `layer${hiddenLayer ? " muted" : ""}` },
          el("button", {
            type: "button",
            class: "layer-toggle",
            title: hiddenLayer ? `${g.name} 다시 보이기` : `${g.name} 잠시 숨기기`,
            "aria-label": hiddenLayer ? `${g.name} 다시 보이기` : `${g.name} 숨기기`,
            on: { click: () => toggleLayerVisible(g) },
          }, el("img", { src: g.cutout, alt: "", decoding: "sync" })),
          el("span", { class: "layer-eye", "aria-hidden": "true" }, icon(hiddenLayer ? "eye-off" : "eye")),
          el("button", {
            type: "button",
            class: "layer-del",
            title: `${g.name} 벗기`,
            "aria-label": `${g.name} 벗기`,
            on: { click: () => takeOff(g) },
          }, icon("close"))
        );
      })
    );
    $("callouts").replaceChildren(
      ...state.worn.map((g) => {
        const hiddenLayer = g.visible === false;
        return el("div", { class: `callout${hiddenLayer ? " muted" : ""}` },
          el("button", {
            type: "button",
            class: "callout-body",
            on: { click: () => toggleLayerVisible(g) },
          }, el("img", { src: g.cutout, alt: "" }), el("span", {}, hiddenLayer ? `${g.name} (숨김)` : g.name)),
          el("button", { type: "button", "aria-label": `${g.name} 벗기`, on: { click: () => takeOff(g) } }, icon("close"))
        );
      })
    );
    for (const [i, g] of visible().entries()) {
      const cell = $("grid").children[i];
      if (cell) cell.classList.toggle("on", isWorn(g));
    }
    placeItems();
    requestAnimationFrame(startLayersGlide);
  }

  /* ---------- smooth ping-pong auto-glide for overflowing worn layers tray (스르르륵 루핑) ---------- */

  let glideRaf = 0;
  let glidePausedUntil = 0;
  let glideDir = 1;
  let glidePos = 0;
  let glideLastTs = 0;
  let glideMouseHover = false;
  let glideTouching = false;
  let glideWired = false;

  function wireLayersGlide() {
    if (glideWired) return;
    glideWired = true;
    const tray = $("layers");
    const pause = (ms) => {
      glidePausedUntil = Math.max(glidePausedUntil, performance.now() + ms);
    };
    tray.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "mouse") glideMouseHover = true;
    });
    tray.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") {
        glideMouseHover = false;
        glidePos = tray.scrollLeft;
        pause(1200);
      }
    });
    tray.addEventListener("touchstart", () => { glideTouching = true; }, { passive: true });
    const endTouch = () => {
      glideTouching = false;
      glidePos = tray.scrollLeft;
      pause(1500);
    };
    tray.addEventListener("touchend", endTouch, { passive: true });
    tray.addEventListener("touchcancel", endTouch, { passive: true });
    tray.addEventListener("wheel", () => {
      glidePos = tray.scrollLeft;
      pause(1800);
    }, { passive: true });
  }

  function startLayersGlide() {
    wireLayersGlide();
    const tray = $("layers");
    if (glideRaf) {
      cancelAnimationFrame(glideRaf);
      glideRaf = 0;
    }
    // Remove .gliding BEFORE measuring to prevent padding-inline hysteresis!
    tray.classList.remove("gliding");
    const maxScroll = Math.max(0, tray.scrollWidth - tray.clientWidth);
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (maxScroll <= 4) {
      tray.scrollLeft = 0;
      glidePos = 0;
      return;
    }
    tray.classList.add("gliding");
    if (reduced) return;
    glidePos = Math.min(tray.scrollLeft, Math.max(0, tray.scrollWidth - tray.clientWidth));
    glideDir = 1;
    glideLastTs = performance.now();
    glidePausedUntil = glideLastTs + 900;

    const step = (now) => {
      const limit = Math.max(0, tray.scrollWidth - tray.clientWidth);
      if (limit <= 4) {
        tray.classList.remove("gliding");
        glideRaf = 0;
        return;
      }
      const dt = Math.min(0.06, Math.max(0, (now - glideLastTs) / 1000));
      glideLastTs = now;
      const focused = tray.matches(":focus-within");
      if (!glideMouseHover && !glideTouching && !focused && now >= glidePausedUntil) {
        glidePos += glideDir * 28 * dt;
        if (glidePos >= limit) {
          glidePos = limit;
          glideDir = -1;
          glidePausedUntil = now + 1200;
        } else if (glidePos <= 0) {
          glidePos = 0;
          glideDir = 1;
          glidePausedUntil = now + 1200;
        }
        tray.scrollLeft = glidePos;
      } else {
        glidePos = tray.scrollLeft;
      }
      glideRaf = requestAnimationFrame(step);
    };
    glideRaf = requestAnimationFrame(step);
  }

  /* ---------- bringing clothes in ---------- */

  function importView(view, text) {
    $("import-form").hidden = view !== "form";
    $("import-pick").hidden = view !== "pick";
    $("import-busy").hidden = view !== "busy";
    $("import-status").textContent = text || "";
    if (view !== "form") $("import-error").hidden = true;
  }

  function importFailed(err) {
    importView("form");
    $("import-error").textContent = err.message;
    $("import-error").hidden = false;
  }

  let importRun = 0;
  async function importFrom({ file, url, title, page, referer, brand, price, retailer, silent, allowSearchFallback = true }) {
    const run = ++importRun;
    if (!$("import-sheet").open) {
      document.querySelectorAll("dialog[open]").forEach((d) => d.close());
      $("import-sheet").showModal();
    }
    importView("busy", "상품·브랜드·가격 정보를 분석하고 있습니다");
    try {
      const form = new FormData();
      if (file) form.append("file", file, "image");
      else form.append("url", url);
      form.append("title", (title || "").slice(0, 200));
      if (referer) form.append("referer", String(referer).slice(0, 2000));
      if (page) form.append("page", String(page).slice(0, 2000));
      if (brand) form.append("brand", String(brand).slice(0, 60));
      if (price) form.append("price", String(price).slice(0, 40));
      if (retailer) form.append("retailer", String(retailer).slice(0, 60));
      if (!allowSearchFallback) form.append("allow_search_fallback", "false");
      const found = await api("/api/import/detect", { method: "POST", body: form });
      if (run !== importRun) return;
      const source = {
        brand: found.brand || brand || "",
        price: found.price || price || "",
        retailer: found.retailer || retailer || "",
        page: found.page || page || url || "",
      };
      if (found.items.length === 1) {
        await addGarment(found.items[0], source, run);
        return;
      }
      $("picks").replaceChildren(
        ...found.items.map((item) =>
          el("button", { type: "button", on: { click: () => addGarment(item, source, run).catch(importFailed) } },
            el("img", { src: item.crop, alt: "" }), item.name)
        )
      );
      importView("pick");
    } catch (err) {
      if (run === importRun && !silent) importFailed(err);
      throw err;
    }
  }

  async function addGarment(item, source, run) {
    importView("busy", `${objectOf(item.name)} 준비하고 있습니다`);
    const made = await postJson("/api/import/extract", {
      crop: item.crop, name: item.name, category: item.category, clean: item.clean,
    });
    if (run !== importRun) return;
    const g = {
      id: `mine-${Date.now()}`,
      mine: true,
      name: item.name,
      brand: item.brand || source.brand || "",
      retailer: item.retailer || source.retailer || "",
      category: item.category,
      slot: item.slot || garmentSlot(item),
      acc_slot: item.acc_slot || inferAccSlot(item),
      color: item.color,
      image: made.image,
      cutout: made.cutout,
      price: onePrice(item.price || source.price),
      page: safeHttpUrl(source.page),
    };
    state.mine = [g, ...state.mine].slice(0, 36);
    store("mine", state.mine);
    state.cat = "all";
    state.focus = 0;
    renderCats();
    renderWardrobe();
    syncLiveContext();
    $("import-sheet").close();
    wear(g);
  }

  const quiet = () => {};
  const importImage = (file, meta) => importFrom({ file, ...meta }).catch(quiet);

  async function importBySearch(query) {
    const run = ++importRun;
    if (!$("import-sheet").open) {
      document.querySelectorAll("dialog[open]").forEach((d) => d.close());
      $("import-sheet").showModal();
    }
    importView("busy", `인터넷에서 '${query}' 실제 상품을 찾는 중`);
    try {
      const found = await postJson("/api/import/search", {
        query: query.slice(0, 160),
        appearance: effectiveAppearance(),
      });
      if (run !== importRun) return;
      if (!isSafeRasterDataUrl(found.image) || !isSafeRasterDataUrl(found.cutout)) {
        throw new Error("상품 이미지를 안전하게 불러오지 못했습니다. 다시 시도해 주세요.");
      }
      const g = {
        id: `search-${Date.now()}`,
        mine: true,
        name: String(found.name || query).slice(0, 40),
        brand: String(found.brand || "").slice(0, 32),
        category: VALID_CATS.has(found.category) ? found.category : "outer",
        slot: String(found.slot || ""),
        acc_slot: String(found.acc_slot || ""),
        color: String(found.color || "").slice(0, 20),
        price: onePrice(found.price),
        retailer: String(found.retailer || "").slice(0, 40),
        page: safeHttpUrl(found.page),
        image: found.image,
        cutout: found.cutout,
      };
      state.mine = [g, ...state.mine].slice(0, 36);
      store("mine", state.mine);
      state.cat = "all";
      state.focus = 0;
      renderCats();
      renderWardrobe();
      syncLiveContext();
      $("import-sheet").close();
      wear(g);
    } catch (err) {
      if (run === importRun) importFailed(err);
    }
  }

  function openImport() {
    importRun++;
    importView("form");
    $("import-error").hidden = true;
    $("capture-tab-btn").hidden = !state.inExtension;
    if (!$("import-sheet").open) $("import-sheet").showModal();
  }

  function wireImport() {
    const touch = matchMedia("(pointer: coarse)").matches;
    if (touch) {
      $("dropbox-main").textContent = "캡처한 상품 화면 고르기";
      $("dropbox-sub").textContent = "쇼핑 앱에서 화면을 캡처한 뒤 사진첩에서 고르세요.";
    }
    $("open-import").addEventListener("click", openImport);
    $("capture-tab-btn").addEventListener("click", () => {
      if (parent !== window && extensionOrigin) {
        importView("busy", "현재 쇼핑 화면을 캡처하고 있습니다");
        parent.postMessage({ type: "atelier:capture-active" }, extensionOrigin);
      }
    });
    $("import-file").addEventListener("change", (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      if (file) importImage(file);
    });
    $("paste-btn").hidden = !(navigator.clipboard && navigator.clipboard.read);
    $("paste-btn").addEventListener("click", async () => {
      try {
        for (const item of await navigator.clipboard.read()) {
          const type = item.types.find((t) => t.startsWith("image/"));
          if (type) return importImage(await item.getType(type));
        }
        const url = extractUrl(await navigator.clipboard.readText());
        if (url) return importFrom({ url }).catch(quiet);
        throw new Error("복사된 이미지가 없습니다. 상품 이미지를 먼저 복사해 주세요.");
      } catch (err) {
        importFailed(err.name === "NotAllowedError" ? new Error("클립보드 접근이 막혀 있습니다. Ctrl+V 또는 파일 선택을 이용해 주세요.") : err);
      }
    });
    $("url-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const raw = $("url-input").value.trim();
      const url = extractUrl(raw);
      if (url) importFrom({ url }).catch(quiet);
      else if (raw.length >= 2) importBySearch(raw).catch(quiet);
      else importFailed(new Error("상품 링크(https://) 또는 브랜드·상품명을 2글자 이상 입력해 주세요."));
    });

    document.addEventListener("paste", (e) => {
      if ($("photo-sheet").open) return;
      const file = [...e.clipboardData.files].find((f) => f.type.startsWith("image/"));
      if (Studio && Studio.isOpen()) {
        if (!file || document.querySelector("dialog[open]")) return;
        e.preventDefault();
        Studio.upload(file);
        return;
      }
      if (file) {
        e.preventDefault();
        importImage(file);
        return;
      }
      const url = extractUrl(e.clipboardData.getData("text"));
      if (!(e.target instanceof HTMLInputElement) && url) importFrom({ url }).catch(quiet);
    });

    let depth = 0;
    const carries = (e) => [...e.dataTransfer.types].some((t) => t === "Files" || t === "text/uri-list");
    document.addEventListener("dragenter", (e) => { if (carries(e)) { depth++; $("drop").hidden = false; } });
    document.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) $("drop").hidden = true; });
    document.addEventListener("dragover", (e) => { if (carries(e)) e.preventDefault(); });
    document.addEventListener("drop", (e) => {
      if (!carries(e)) return;
      e.preventDefault();
      depth = 0;
      $("drop").hidden = true;
      const files = [...e.dataTransfer.files].filter((f) => f.type.startsWith("image/"));
      if (files.length && $("photo-sheet").open) {
        buildFromFileList(files);
        return;
      }
      if (Studio && Studio.isOpen()) {
        if (files.length) Studio.upload(files[0]);
        return;
      }
      if (files.length) return importImage(files[0]);
      const doc = new DOMParser().parseFromString(e.dataTransfer.getData("text/html"), "text/html");
      const img = doc.querySelector("img[src^='http']");
      const url = img ? img.getAttribute("src") : e.dataTransfer.getData("text/uri-list").split("\n")[0];
      if (url) {
        try {
          if (new URL(url, location.href).origin === location.origin) return;
        } catch {
          return;
        }
        importFrom({ url }).catch(quiet);
      }
    });

    addEventListener("message", async (e) => {
      if (!extensionOrigin || e.origin !== extensionOrigin || !e.data) return;
      state.inExtension = true;
      if (e.data.type === "atelier:ping") {
        if (parent !== window) parent.postMessage({ type: "atelier:ready" }, extensionOrigin);
        return;
      }
      if (e.data.type !== "atelier:import") return;
      const seq = importRun + 1;
      const { url, shot, cropped, minDim, title, page, brand, price, retailer } = e.data;
      const meta = { title, page, brand, price, retailer };
      const preferShot = Boolean(shot && (!url || (cropped && (minDim || 0) >= 320)));
      if (preferShot) {
        try {
          await importFrom({ file: dataUrlToBlob(shot), ...meta, silent: Boolean(url) });
          return;
        } catch (err) {
          if (importRun !== seq) return;
          if (url) {
            await importFrom({ url, ...meta, referer: page }).catch(quiet);
            return;
          }
          importFailed(err);
          return;
        }
      }
      if (url) {
        try {
          await importFrom({ url, ...meta, referer: page, silent: Boolean(shot), allowSearchFallback: !shot });
          return;
        } catch (err) {
          if (importRun !== seq) return;
          if (shot) {
            try {
              await importFrom({ file: dataUrlToBlob(shot), ...meta });
            } catch (shotErr) {
              if (importRun === seq + 1) importFailed(shotErr);
            }
            return;
          }
          importFailed(err);
          return;
        }
      }
      if (shot) {
        try {
          await importFrom({ file: dataUrlToBlob(shot), ...meta });
        } catch (err) {
          if (importRun === seq) importFailed(err);
        }
        return;
      }
      openImport();
      importFailed(new Error("이 페이지에서는 화면 캡처를 허용하지 않습니다. 이미지를 복사해 붙여넣어 주세요."));
    });
    if (parent !== window && extensionOrigin) {
      state.inExtension = true;
      parent.postMessage({ type: "atelier:ready" }, extensionOrigin);
    }
  }

  /* ---------- Card-Guided Avatar Capture Wizard & Persistent Appearance Profile ---------- */

  const wizBlobs = { front: null, left: null, right: null };
  const wizObjUrls = [];
  let wizStep = 0;
  let camStream = null;
  let camFacing = "user";
  let camCountdown = null;
  let camReqId = 0;

  function renderProfileInputs() {
    $("prof-name").value = state.profile.name || "";
    $("prof-height").value = state.profile.height_cm || "";
    $("prof-weight").value = state.profile.weight_kg || "";
    renderTaste("brands");
    renderTaste("colors");
    $("prof-gender").querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.gender === (state.profile.gender || "")))
    );
    $("fit-pref").querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.fit === (state.profile.fit_pref || "regular")))
    );
  }

  /* Favourite brands and colours as hashtags: type and press Enter, or tap a suggestion. */
  const TASTES = {
    brands: { label: "좋아하는 브랜드", hint: "#브랜드 입력", ideas: ["로로피아나", "디올", "셀린느", "막스마라", "에르메스", "더로우", "샤넬"] },
    colors: { label: "좋아하는 컬러", hint: "#컬러 입력", ideas: ["블랙", "아이보리", "카멜", "네이비", "그레이", "버건디", "블루"] },
  };
  const SWATCH = { 블랙: "black", 아이보리: "ivory", 카멜: "camel", 네이비: "navy", 그레이: "grey", 버건디: "burgundy", 블루: "blue" };

  function setTaste(key, tags, focus) {
    state.profile[key] = tags;
    store("profile", state.profile);
    renderTaste(key);
    if (focus) $(`taste-${key}`).querySelector("input").focus();
    syncLiveContext();
  }
  function addTaste(key, raw, focus) {
    const have = state.profile[key] || [];
    const more = String(raw).split(/[#,\n]+/).map((x) => x.trim().replace(/\s+/g, " ").slice(0, 20)).filter((x) => x && !have.includes(x));
    if (more.length) setTaste(key, [...have, ...new Set(more)].slice(0, 8), focus);
  }
  function renderTaste(key) {
    const { label, hint, ideas } = TASTES[key];
    const tags = Array.isArray(state.profile[key]) ? state.profile[key] : [];
    const dot = (x) => (key === "colors" && SWATCH[x] ? el("i", { class: `dot ${SWATCH[x]}` }) : null);
    const input = el("input", { type: "text", maxlength: "40", placeholder: tags.length ? "추가" : hint, "aria-label": `${label} 추가`, enterkeyhint: "done" });
    input.addEventListener("keydown", (e) => {
      if (e.isComposing) return;
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        addTaste(key, input.value, true);
      } else if (e.key === "Backspace" && !input.value && tags.length) setTaste(key, tags.slice(0, -1), true);
    });
    input.addEventListener("change", () => addTaste(key, input.value, false));
    $(`taste-${key}`).replaceChildren(
      el("p", { class: "taste-label" }, label),
      el(
        "div",
        { class: "taste-box" },
        ...tags.map((x) =>
          el("button", { type: "button", class: "tag", "aria-label": `${x} 빼기`, on: { click: () => setTaste(key, tags.filter((y) => y !== x)) } }, dot(x), `#${x}`, el("span", { "aria-hidden": "true" }, "×"))
        ),
        tags.length < 8 ? input : null
      ),
      el(
        "div",
        { class: "taste-ideas" },
        ...ideas.filter((x) => !tags.includes(x)).map((x) => el("button", { type: "button", on: { click: () => addTaste(key, x) } }, dot(x), `#${x}`))
      )
    );
  }

  /* ---------- backdrop: a different scene on every visit, or whatever the customer asks for ---------- */

  const SCENES = ["terrace", "lake", "pearl", "skyline", "pink"];
  let roomImage = "/assets/terrace_tall.jpg"; // what the share image stands in
  let sceneNow = "";
  function showRoom(scene, image) {
    const old = document.querySelector(".room:not(.leaving)");
    const room = el("div", { class: "room", "aria-hidden": "true" });
    if (image) {
      room.classList.add("custom");
      room.style.backgroundImage = `url("${image}")`;
    } else room.classList.add(scene);
    sceneNow = scene;
    roomImage = image || `/assets/${scene}_tall.jpg`;
    old.before(room);
    old.classList.add("leaving");
    setTimeout(() => old.remove(), 900);
  }
  async function changeBackdrop(scene, image) {
    if (image) {
      if (!isSafeRasterDataUrl(image)) return;
      const img = new Image();
      img.src = image;
      await img.decode().catch(() => {});
      showRoom("custom", image);
      return;
    }
    const next = SCENES.includes(scene) ? scene : SCENES.filter((x) => x !== sceneNow)[Math.floor(Math.random() * (SCENES.length - (SCENES.includes(sceneNow) ? 1 : 0)))];
    const img = new Image();
    img.src = `/assets/${next}_${matchMedia("(max-width: 820px)").matches && !document.body.matches(".talking, .closet-open") ? "tall" : "wide"}.jpg`;
    await img.decode().catch(() => {});
    showRoom(next);
    store("scene", next);
  }

  function renderAppearanceCard() {
    const card = $("appearance-card");
    const app = effectiveAppearance();
    const tags = [
      state.profile.name ? `이름: ${state.profile.name}` : "",
      app.gender_presentation ? `성별: ${app.gender_presentation}` : "",
      app.personal_color ? `퍼스널컬러: ${app.personal_color}` : "",
      app.skin_tone ? `피부톤: ${app.skin_tone}` : "",
      app.hair_style ? `헤어: ${app.hair_style}` : "",
      app.build_summary ? `체형: ${app.build_summary}` : "",
    ].filter(Boolean);
    if (!tags.length) {
      card.hidden = true;
      return;
    }
    $("app-tags").replaceChildren(...tags.map((t) => el("span", { class: "app-tag" }, t)));
    card.hidden = false;
  }

  function saveProfileFromInputs() {
    const nextName = $("prof-name").value.trim().slice(0, 24);
    const h = parseInt($("prof-height").value, 10);
    const w = parseInt($("prof-weight").value, 10);
    const nextH = h >= 120 && h <= 220 ? h : null;
    const nextW = w >= 30 && w <= 180 ? w : null;
    const changed =
      nextName !== (state.profile.name || "") ||
      nextH !== state.profile.height_cm ||
      nextW !== state.profile.weight_kg;
    state.profile.name = nextName;
    state.profile.height_cm = nextH;
    state.profile.weight_kg = nextW;
    store("profile", state.profile);
    if (changed) persistCustomProfileIfNeeded();
    renderAppearanceCard();
    if (changed) {
      const active = state.worn.filter((g) => g.visible !== false);
      if (active.length) fetchLiveSizeRec(active);
      syncLiveContext();
    }
  }

  function syncAvatarModeUI() {
    const isMannequin = state.avatarMode === "mannequin";
    $("avatar-mode").querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.mode === state.avatarMode))
    );
    $("start-wizard").querySelector("span").textContent = isMannequin
      ? "아바타 자동 가이드 촬영 시작"
      : "원본 사진 1장 촬영하기";
    $("file-mode-hint").textContent = isMannequin
      ? "정면 1장만 골라도 되며, 좌·우까지 최대 3장을 한 번에 고르면 얼굴 정확도가 올라갑니다."
      : "원본 사진 그대로 입혀보려면 상반신 이상 나온 사진 1장을 골라 주세요.";
    $("photo-file-input").multiple = isMannequin;
  }

  function clearWizardCountdown() {
    if (camCountdown) {
      clearInterval(camCountdown);
      camCountdown = null;
    }
    $("cam-count").hidden = true;
  }

  function resetWizardBlobs() {
    wizBlobs.front = null;
    wizBlobs.left = null;
    wizBlobs.right = null;
    wizObjUrls.forEach((u) => URL.revokeObjectURL(u));
    wizObjUrls.length = 0;
    $("wiz-thumbs").replaceChildren();
    $("wiz-thumbs").hidden = true;
    $("wiz-finish-now").hidden = true;
  }

  function renderWizardStep() {
    const card = WIZARD_CARDS[wizStep] || WIZARD_CARDS[0];
    const isSingle = state.avatarMode === "original";
    $("wiz-steps").hidden = isSingle;
    $("wiz-steps").querySelectorAll(".wiz-step").forEach((node) => {
      const idx = Number(node.dataset.wstep);
      node.classList.toggle("active", idx === wizStep);
      node.classList.toggle("done", idx < wizStep);
    });
    $("wiz-title").textContent = isSingle ? "정면 사진 촬영" : card.title;
    $("wiz-desc").textContent = isSingle
      ? "상반신 또는 전신이 잘 나오도록 맞춰 촬영해 주세요."
      : card.desc;
    const guide = $("cam-guide");
    guide.className = `cam-guide${!isSingle && card.guideClass ? " " + card.guideClass : ""}`;
    $("wiz-finish-now").hidden = isSingle || !wizBlobs.front;
  }

  function appendWizardThumb(label, blob) {
    const url = URL.createObjectURL(blob);
    wizObjUrls.push(url);
    $("wiz-thumbs").append(el("div", { class: "wiz-thumb" }, el("img", { src: url, alt: label }), el("span", {}, label)));
    $("wiz-thumbs").hidden = false;
  }

  function stopWizardCamera() {
    camReqId++;
    clearWizardCountdown();
    wizCapturing = false;
    if (camStream) {
      camStream.getTracks().forEach((t) => t.stop());
      camStream = null;
    }
    $("cam-video").srcObject = null;
    $("wizard-box").hidden = true;
    $("photo-entry").hidden = false;
    resetWizardBlobs();
  }

  async function startWizard() {
    if (avatarBuilding) return;
    if (stylist && stylist.camStream) {
      stylist.stopCamera($("live-cam-video"));
      $("live-cam-wrap").hidden = true;
      $("live-cam-btn").setAttribute("aria-pressed", "false");
    }
    clearWizardCountdown();
    resetWizardBlobs();
    wizStep = 0;
    renderWizardStep();
    $("photo-error").hidden = true;
    $("photo-entry").hidden = true;
    $("wizard-box").hidden = false;
    await openWizardCameraStream(false);
  }

  async function openWizardCameraStream(isFlip = false) {
    const reqId = ++camReqId;
    const prevFacing = camFacing === "user" ? "environment" : "user";
    if (camStream) {
      camStream.getTracks().forEach((t) => t.stop());
      camStream = null;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: camFacing, width: { ideal: 1080 }, height: { ideal: 1440 } },
        audio: false,
      });
      if (reqId !== camReqId || !$("photo-sheet").open || $("wizard-box").hidden) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      camStream = stream;
      $("cam-video").srcObject = stream;
      await $("cam-video").play();
      if (reqId !== camReqId || !$("photo-sheet").open || $("wizard-box").hidden) {
        stopWizardCamera();
        return;
      }
      $("wizard-box").querySelector(".cam-frame").classList.toggle("rear", camFacing !== "user");
    } catch {
      if (reqId !== camReqId) return;
      if (isFlip) {
        camFacing = prevFacing;
        toast("다른 카메라를 찾지 못해 현재 카메라를 유지합니다.");
        await openWizardCameraStream(false);
        return;
      }
      stopWizardCamera();
      $("photo-error").textContent = "카메라를 열 수 없습니다. 브라우저에서 카메라 권한을 허용하거나 사진 파일을 골라 주세요.";
      $("photo-error").hidden = false;
    }
  }

  async function captureVideoToBlob(videoEl) {
    if (!videoEl.videoWidth || !videoEl.videoHeight) throw new Error("카메라 화면이 준비되지 않았습니다.");
    const canvas = el("canvas", { width: videoEl.videoWidth, height: videoEl.videoHeight });
    canvas.getContext("2d").drawImage(videoEl, 0, 0);
    return await new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("촬영에 실패했습니다."))), "image/jpeg", 0.92)
    );
  }

  async function snapWizardStep() {
    if (wizCapturing || avatarBuilding) return;
    clearWizardCountdown();
    wizCapturing = true;
    try {
      const blob = await captureVideoToBlob($("cam-video"));
      const card = WIZARD_CARDS[wizStep];
      wizBlobs[card.slot] = blob;
      appendWizardThumb(card.label, blob);

      if (state.avatarMode === "original" || wizStep >= WIZARD_CARDS.length - 1) {
        const f = wizBlobs.front;
        const l = wizBlobs.left;
        const r = wizBlobs.right;
        wizCapturing = false;
        await buildMannequinFromBlobs(f, l, r, state.avatarMode);
        return;
      }
      wizStep++;
      renderWizardStep();
    } finally {
      wizCapturing = false;
    }
  }

  async function buildFromFileList(files) {
    const list = [...files].filter((f) => f.type.startsWith("image/")).slice(0, 3);
    if (!list.length) return;
    await buildMannequinFromBlobs(list[0], list[1] || null, list[2] || null, state.avatarMode);
  }

  function setPerson(p, opts = {}) {
    state.job++;
    state.sizeJob++;
    dressInFlight = false;
    abortStaleHologram();
    if (tryonAbort) { tryonAbort.abort(); tryonAbort = null; }
    cancelAllSpeculative();
    dropLive();
    pendingWear = [];
    pendingWearPersonKey = "";
    liveSearching = false;
    lastBrowsedItems = [];
    state.lastShown = null;
    clearChatProgress();
    note("");
    const prev = state.person;
    const isInit = opts.isInit === true;
    const isFresh = opts.fresh === true;
    const nextPerson = { ...p, key: p.id || p.key || `me-${Date.now()}` };
    greetPendingFor = !opts.skipGreet && nextPerson.id && GREET_MODELS.has(nextPerson.id) ? nextPerson.id : "";
    if (greetPendingFor) loadGreetClip(greetPendingFor);
    const switched = Boolean(prev && (prev.id || prev.key) !== (nextPerson.id || nextPerson.key));
    if (prev && !prev.id && nextPerson.id) {
      state.customProfile = snapshotIdentity(state.profile);
      store("profile_custom", state.customProfile);
    }
    const dp = defaultProfileForModel(nextPerson);
    let profileChanged = false;
    const applyIdentity = (idProf) => {
      for (const k of ["name", "gender", "height_cm", "weight_kg"]) {
        if (state.profile[k] !== idProf[k]) {
          state.profile[k] = idProf[k];
          profileChanged = true;
        }
      }
    };
    if (dp) {
      const resetOnInit =
        isInit &&
        (!state.profile.name ||
          isDefaultProfileName(state.profile.name) ||
          (state.profile.gender && state.profile.gender !== dp.gender));
      if ((!isInit && (switched || !prev)) || resetOnInit) {
        applyIdentity(dp);
      } else if (isInit) {
        applyIdentity({
          name: state.profile.name || dp.name,
          gender: state.profile.gender || dp.gender,
          height_cm: state.profile.height_cm || dp.height_cm,
          weight_kg: state.profile.weight_kg || dp.weight_kg,
        });
      }
    } else if (!nextPerson.id && !isFresh && switched && state.customProfile) {
      applyIdentity(snapshotIdentity(state.customProfile));
    } else if (!nextPerson.id && isFresh && prev && prev.id && isDefaultProfileName(state.profile.name)) {
      const detected = nextPerson.appearance && nextPerson.appearance.gender_presentation;
      if (detected && state.profile.gender && detected !== state.profile.gender) {
        applyIdentity({ name: "", gender: detected, height_cm: null, weight_kg: null });
      }
    }
    if (profileChanged) store("profile", state.profile);
    Object.assign(state, {
      person: nextPerson,
      worn: [],
      look: null,
      sizeRec: null,
      busy: false,
      comparing: false,
      yaw: 0,
      userDragged: false,
      motionIdx: 0,
    });
    if (profileChanged) renderProfileInputs();
    setSweep(false);
    renderAppearanceCard();
    state.focus = 0;
    renderWardrobe();
    renderLooks();
    refresh();
    renderPerson(true);
    cancelPendingAiFits();
    syncLiveContext();
    if (stylist && !stylist.camStream) sendLook();
    $("models").replaceChildren(
      ...state.models.map((m) =>
        el("button", { type: "button", "aria-pressed": String(state.person.id === m.id), "aria-label": m.name, on: { click: () => { if (state.person.id !== m.id) { store("person", { id: m.id }); setPerson(m); } $("photo-sheet").close(); } } },
          el("img", { src: m.photo, alt: "", loading: "lazy" }))
      ),
      ...(state.prevPerson && state.prevPerson.photo
        ? [el("button", { type: "button", "aria-pressed": "false", "aria-label": "이전에 만든 내 마네킹", on: { click: () => { const mine = state.prevPerson; store("person", mine); setPerson(mine); $("photo-sheet").close(); } } }, el("img", { src: state.prevPerson.photo, alt: "" }))]
        : [])
    );
    if (!p.id && !p.key) store("person", state.person);
    const sw = $("model-switch");
    const defaults = state.models.filter((m) => m.id === "model_host" || m.id === "model_muse");
    if (sw && defaults.length === 2) {
      sw.hidden = false;
      sw.replaceChildren(
        ...defaults.map((m) => {
          const mdp = defaultProfileForModel(m);
          const label = mdp ? `${mdp.name} · ${m.name}` : m.name;
          return el("button", {
            type: "button",
            "aria-pressed": String(state.person.id === m.id),
            "aria-label": label,
            title: label,
            on: { click: () => { if (state.person.id === m.id) return; store("person", { id: m.id }); setPerson(m); } },
          }, el("img", { src: m.photo, alt: "" }));
        })
      );
    }
    $("forget").hidden = Boolean(p.id);
  }

  async function buildMannequinFromBlobs(front, left, right, forceMode) {
    if (avatarBuilding) return;
    stopWizardCamera();
    saveProfileFromInputs();
    if (!front) {
      $("photo-error").textContent = "정면 사진을 먼저 촬영하거나 골라 주세요.";
      $("photo-error").hidden = false;
      return;
    }
    avatarBuilding = true;
    const mode = forceMode || state.avatarMode;
    $("photo-form").hidden = true;
    $("photo-busy").hidden = false;
    $("photo-busy-text").textContent = mode === "mannequin"
      ? "내 피부톤·헤어스타일·얼굴을 기억하고 흰 티·청바지 전신 마네킹을 생성하고 있습니다"
      : "내 피부톤·헤어스타일을 분석하고 사진을 준비하고 있습니다";
    $("photo-error").hidden = true;
    try {
      const form = new FormData();
      form.append("file", front, "front.jpg");
      if (mode === "mannequin" && left) form.append("file_left", left, "left.jpg");
      if (mode === "mannequin" && right) form.append("file_right", right, "right.jpg");
      form.append("mode", mode);
      if (state.profile.height_cm) form.append("height_cm", String(state.profile.height_cm));
      if (state.profile.weight_kg) form.append("weight_kg", String(state.profile.weight_kg));
      const p = await api("/api/avatar/create", { method: "POST", body: form });
      p.key = `me-${Date.now()}`;
      store("person", p);
      const outfit = state.worn;
      setPerson(p, { fresh: true });
      $("photo-sheet").close();
      const appSummary = p.appearance && p.appearance.personal_color ? ` (${p.appearance.personal_color} 기억 완료)` : "";
      toast(mode === "mannequin"
        ? `내 전신 마네킹이 완성되었습니다${appSummary}. 좌우로 드래그해 360도 돌려보세요.`
        : `내 사진이 적용되었습니다${appSummary}.`);
      const keep = outfit.filter((g) => (g.category !== "shoes" && g.category !== "legwear") || p.full_body);
      if (keep.length) dress(keep, null);
      else ensureHologramFrames("", false);
    } catch (err) {
      $("photo-error").textContent = err.message;
      $("photo-error").hidden = false;
    } finally {
      avatarBuilding = false;
      $("photo-form").hidden = false;
      $("photo-busy").hidden = true;
    }
  }

  /* ---------- saved looks with per-item size recommendations & buy links ---------- */

  async function saveLook() {
    if (!state.look || state.busy || savingLook) return;
    savingLook = true;
    const targetLook = state.look;
    const active = state.worn.filter((g) => g.visible !== false);
    try {
      const rec = state.sizeRec;
      const pendingRec = !rec && active.length ? sizePromise || fetchLiveSizeRec(active) : null;
      const lookEntry = {
        at: Date.now(),
        photo: targetLook.photo,
        cutout: targetLook.cutout,
        box: targetLook.box,
        room: roomImage,
        items: active.map(({ id, name, brand, category, style, price, retailer, page }) => ({
          id,
          name,
          brand: brand || "",
          category,
          style: style || "auto",
          price: price || "",
          retailer: retailer || "",
          page: safeHttpUrl(page),
        })),
        sizeRec: rec || null,
        sketch: (wornDesign() || {}).image || "",
        profileSnapshot: { ...state.profile },
      };
      state.looks = [lookEntry, ...state.looks].slice(0, 24);
      store("looks", state.looks);
      renderLooks();
      syncLiveContext();
      toast("내 룩에 저장했습니다.");
      if (pendingRec) {
        // Saving never waits for the size; it is filled in as soon as it is known.
        pendingRec.then((late) => {
          if (!late || !state.looks.includes(lookEntry)) return;
          lookEntry.sizeRec = late;
          store("looks", state.looks);
          renderLooks();
        });
      }
    } finally {
      savingLook = false;
    }
  }

  async function shareLook(look) {
    const blob = dataUrlToBlob(look.photo);
    const file = new File([blob], "atelier-look.jpg", { type: blob.type || "image/jpeg" });
    if (matchMedia("(pointer: coarse)").matches && navigator.canShare && navigator.canShare({ files: [file] })) {
      navigator.share({ files: [file] }).catch(quiet);
      return;
    }
    const url = URL.createObjectURL(blob);
    el("a", { href: url, download: file.name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  function applyPreset(preset) {
    const model = state.models.find((m) => m.id === preset.model_id);
    const styleMap = preset.styles && typeof preset.styles === "object" ? preset.styles : {};
    const items = (preset.items || [])
      .map((entry) => {
        if (entry && typeof entry === "object") {
          const g = state.samples.find((s) => s.id === entry.id);
          return g ? { g, style: entry.style } : null;
        }
        const g = state.samples.find((s) => s.id === entry);
        return g ? { g, style: styleMap[entry] || g.style } : null;
      })
      .filter(Boolean)
      .map(({ g, style }) => {
        const slot = garmentSlot(g);
        return {
          ...g,
          slot,
          acc_slot: g.category === "accessory" ? slot : "",
          style: style || g.style || (g.category === "outer" ? "open" : "auto"),
          visible: true,
        };
      });
    if (!model || !items.length) return;
    pendingWear = [];
    pendingWearPersonKey = "";
    if ($("looks-sheet").open) $("looks-sheet").close();
    if (!state.person || state.person.id !== model.id) {
      store("person", { id: model.id });
      setPerson(model, { skipGreet: true });
    }
    dress(items, null);
  }

  function renderLooks() {
    $("looks-count").hidden = !state.looks.length;
    $("looks-count").textContent = state.looks.length;
    const nodes = [];
    if (state.presets && state.presets.length) {
      const curId = state.person && state.person.id;
      const ordered = [...state.presets].sort((a, b) => (b.model_id === curId ? 1 : 0) - (a.model_id === curId ? 1 : 0));
      nodes.push(
        el("h3", { class: "looks-sec" }, "추천 코디 · 즉시 재생"),
        el("div", { class: "presets" }, ...ordered.map((pr) => {
          const names = (pr.items || []).map((entry) => {
            const id = typeof entry === "object" && entry ? entry.id : entry;
            const g = state.samples.find((s) => s.id === id);
            return g ? g.name : "";
          }).filter(Boolean).join(" · ");
          const who = pr.model_id === "model_muse" ? "여성" : "남성";
          return el("button", { type: "button", class: "preset", on: { click: () => applyPreset(pr) } },
            el("img", { src: pr.photo, alt: pr.title, loading: "lazy" }),
            el("div", { class: "preset-meta" },
              el("span", { class: "preset-tag" }, who),
              el("strong", {}, pr.title),
              el("small", {}, names)
            )
          );
        })),
        el("h3", { class: "looks-sec" }, "내가 저장한 룩")
      );
    }
    if (!state.looks.length) {
      nodes.push(el("p", { class: "empty" }, "저장한 룩이 여기에 모입니다."));
      $("looks-body").replaceChildren(...nodes);
      return;
    }
    nodes.push(
      el("div", { class: "looks" }, ...state.looks.map((look) => {
        const rec = look.sizeRec;
        const norm = (v) => String(v || "").trim().toLowerCase().replace(/\s+/g, " ");
        const sizes = new Map((rec && Array.isArray(rec.per_item) ? rec.per_item : []).map((r) => [norm(r.name), r.recommended_size]));
        return el("article", { class: "look" },
          el("img", { src: look.photo, alt: "저장한 룩" }),
          el("ul", { class: "look-items" },
            ...look.items.map((i) => {
              const url = safeHttpUrl(i.page);
              const size = sizes.get(norm(i.name));
              return el("li", {},
                url
                  ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, i.name)
                  : el("strong", {}, i.name),
                el("span", {}, [i.price, size].filter(Boolean).join(" · "))
              );
            })
          ),
          el("div", { class: "look-btns" },
            el("button", { type: "button", on: { click: () => window.AtelierShare.open(look) } }, "공유"),
            el("button", { type: "button", on: { click: () => shareLook(look) } }, "사진 받기"),
            el("button", { type: "button", on: { click: () => { state.looks = state.looks.filter((l) => l !== look); store("looks", state.looks); renderLooks(); syncLiveContext(); } } }, "삭제"))
        );
      }))
    );
    $("looks-body").replaceChildren(...nodes);
  }

  /* ---------- Trend-to-Closet Explorer (Real Brands, Prices, Retailers & Auto-Add to Wardrobe!) ---------- */

  let trendRun = 0;

  function openTrends() {
    if (!$("trend-sheet").open) $("trend-sheet").showModal();
    if (!matchMedia("(pointer: coarse)").matches) $("trend-input").focus();
  }

  function addTrendItemsToCloset(trendRows) {
    const itemsByIdx = new Array(trendRows.length).fill(null);
    let addedCount = 0;
    let changed = false;

    for (let idx = 0; idx < trendRows.length; idx++) {
      const row = trendRows[idx];
      if (!row || !row.image || !row.cutout) continue;
      if (isBannedLegwear({ category: row.category, name: row.item_name || row.title })) continue;
      const norm = (s) => String(s || "").trim().toLowerCase().replace(/\s+/g, " ");
      const tKey = `${norm(row.brand)}|${norm(row.item_name || row.title)}|${norm(row.category)}`;
      const isGenerated = Boolean(row.generated) && typeof row.image === "string" && row.image.startsWith("data:image/");
      const existing = state.mine.find((g) => g.trendKey === tKey);
      if (existing) {
        existing.mine = true;
        if (isGenerated && !(typeof existing.image === "string" && existing.image.startsWith("data:image/"))) {
          existing.image = row.image;
          existing.cutout = row.cutout;
          delete existing.sourceId;
          changed = true;
        }
        itemsByIdx[idx] = existing;
        continue;
      }
      const g = {
        id: `trend-${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 6)}`,
        trendKey: tKey,
        mine: true,
        sourceId: isGenerated ? "" : row.garment_id || "",
        name: row.item_name || row.title,
        brand: row.brand || "",
        category: row.category || "outer",
        slot: row.slot || garmentSlot({ category: row.category || "outer", name: row.item_name || row.title }),
        acc_slot: row.acc_slot || inferAccSlot({ category: row.category || "outer", name: row.item_name || row.title }),
        color: row.color || "",
        price: onePrice(row.price),
        retailer: row.retailer || "",
        page: safeHttpUrl(row.buy_url),
        image: row.image,
        cutout: row.cutout,
      };
      state.mine = [g, ...state.mine].slice(0, 36);
      itemsByIdx[idx] = g;
      addedCount++;
      changed = true;
    }
    if (changed) {
      store("mine", state.mine);
      state.cat = "all";
      state.focus = 0;
      renderCats();
      renderWardrobe();
      syncLiveContext();
    }
    return { itemsByIdx, addedCount };
  }

  async function searchTrends(query) {
    const q = (query || "").trim();
    if (!q) return;
    $("trend-input").value = q;
    const run = ++trendRun;
    $("trend-body").replaceChildren(
      el("div", { class: "busy" }, el("i"), el("p", {}, `'${q}' 최신 트렌드와 추천 브랜드 의상을 검색·생성해 옷장에 담고 있습니다`))
    );
    try {
      const t = await postJson("/api/trends/ask", {
        query: q,
        appearance: effectiveAppearance(),
        favorites: [...(state.profile.brands || []), ...(state.profile.colors || [])],
      });
      if (run !== trendRun) return;
      const rows = t.trends || [];
      const { itemsByIdx, addedCount } = addTrendItemsToCloset(rows);
      const bannerText = addedCount > 0
        ? `옷장에 ${addedCount}벌을 넣었습니다.`
        : rows.length
          ? "이 트렌드의 추천 의상은 이미 옷장에 담겨 있습니다. 아래에서 바로 입어보실 수 있습니다."
          : "";
      $("trend-body").replaceChildren(
        bannerText ? el("div", { class: "trend-banner" }, bannerText) : null,
        el("p", { class: "trend-lead" }, t.headline),
        el("p", { class: "trend-sum" }, t.summary),
        Studio ? el("button", { type: "button", class: "btn sm trend-design", on: { click: () => { $("trend-sheet").close(); Studio.open({ stage: "trend", query: q }); } } }, icon("pen"), "이 트렌드로 직접 디자인하기") : null,
        ...rows.map((row, idx) => {
          const closetItem = itemsByIdx[idx] || state.samples.find((s) => s.id === row.garment_id);
          const safeBuy = safeHttpUrl(row.buy_url);
          const metaLine = [onePrice(row.price), sellerLine({ retailer: row.retailer, price: row.price })].filter(Boolean).join(" · ");
          return el("div", { class: "trend" },
            el("img", { src: row.cutout || (closetItem && closetItem.cutout) || "", alt: "" }),
            el("div", {},
              row.brand ? el("span", { class: "trend-brand" }, row.brand) : null,
              el("strong", {}, row.item_name || row.title),
              metaLine ? el("div", { class: "trend-meta" }, metaLine) : null,
              el("p", {}, row.detail),
              el("div", { class: "trend-actions" },
                closetItem ? el("button", { type: "button", class: "btn sm solid", on: { click: () => { $("trend-sheet").close(); wear(closetItem); } } }, "바로 입어보기") : null,
                safeBuy ? el("a", { class: "btn sm", href: safeBuy, target: "_blank", rel: "noopener noreferrer" }, "구매처 보기") : null
              )
            )
          );
        }),
        (t.sources || []).length
          ? el(
              "p",
              { class: "sources" },
              "출처 ",
              ...t.sources
                .map((s) => ({ title: s.title, url: safeHttpUrl(s.url) }))
                .filter((s) => Boolean(s.url))
                .map((s) => el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.title))
            )
          : null
      );
    } catch (err) {
      if (run === trendRun) $("trend-body").replaceChildren(el("p", { class: "err" }, err.message));
    }
  }

  /* ---------- live voice & camera stylist (FULL MEMORY + WEATHER + PRODUCT CARDS + RESILIENT MIC) ---------- */

  let stylist = null;
  let ctxSeq = 0;
  const pendingAiFits = new Map(); // fit_id -> { fit_id, kind, garment_id, slot, target_style, target_ids, started_at }
  const ASKS = [
    "오늘 날씨에 맞는 코트 찾아 입혀줘",
    "지금 착장 가격과 사이즈 알려줘",
    "내년 트렌드로 옷 디자인해 줘",
  ];

  const DESIGN_ASKS = [
    "내년에 유행할 코트 알려 줘",
    "벨벳 재킷 시안 그려 줘",
    "이걸로 입어 볼래",
  ];
  const renderAsks = (list) => $("asks").replaceChildren(...list.map((t) => el("button", { type: "button", on: { click: () => ask(t) } }, t)));

  function buildLiveMemoryPayload() {
    const lookBagSide = (state.look && state.look.bag_side) || "";
    const concreteLookBagSide = isConcreteBagStyle(lookBagSide) ? lookBagSide : "";
    return {
      ctx_seq: ++ctxSeq,
      closet: wardrobe().filter(suits).map(({ id, name, brand, category, price, price_checked, retailer }) => ({
        price_checked: price_checked === true,
        id,
        name,
        brand: brand || "",
        category,
        price: price || "",
        retailer: retailer || "",
      })),
      profile: state.profile,
      portrait: innerHeight > innerWidth,
      appearance: effectiveAppearance(),
      weather: state.weather || {},
      worn: state.worn
        .filter((g) => g.visible !== false)
        .map((g) => {
          const slot = garmentSlot(g);
          const bagSide =
            slot === "bag"
              ? (isConcreteBagStyle(g.style)
                  ? g.style
                  : isConcreteBagStyle(g.bag_side)
                    ? g.bag_side
                    : !state.busy && !dressInFlight
                      ? concreteLookBagSide
                      : "")
              : "";
          return {
            id: g.id,
            slot,
            style: g.style || "auto",
            bag_side: bagSide,
            name: g.name,
            brand: g.brand || "",
            category: g.category,
            price: g.price || "",
            price_checked: g.price_checked === true,
            retailer: g.retailer || "",
          };
        }),
      bag_side: !state.busy && !dressInFlight ? lookBagSide : "",
      current_angle: String(Math.round(((state.yaw || 0) % 360 + 360) % 360)),
      size_rec: state.sizeRec || {},
      has_look: Boolean(state.look && !state.busy),
      saved_looks: state.looks.slice(0, 5).map(({ items, sizeRec }) => ({ items, sizeRec })),
      studio: Studio ? Studio.context() : null,
    };
  }

  let progressNode = null;
  let paintNote = null;
  let liveSearching = false;
  function showChatProgress(text) {
    if (!progressNode) {
      progressNode = el("div", { class: "chat-progress", role: "status" }, el("i"), el("span", {}, text));
      $("lines").append(progressNode);
    } else {
      const sp = progressNode.querySelector("span");
      if (sp) sp.textContent = text;
      $("lines").append(progressNode);
    }
    $("lines").scrollTop = $("lines").scrollHeight;
  }

  function clearChatProgress() {
    liveSearching = false;
    if (progressNode) {
      progressNode.remove();
      progressNode = null;
    }
    if (stylist && stylist.isReady) {
      $("voice-state").textContent = stylist.micState === "on" ? listeningText() : "글로 대화할 수 있어요";
    }
  }

  /* Asked for details, sizes, prices or links: the same product rows as the detail sheet, inside the chat. */
  let chatDetail = null;
  function fillChatDetail() {
    if (!chatDetail || !chatDetail.node.isConnected) return;
    const all = [...state.worn, ...wardrobe()];
    const items = chatDetail.ids.map((id) => all.find((g) => g.id === id)).filter(Boolean);
    const [sizeBox, list] = detailNodes(items);
    const wearing = items.some((g) => isWorn(g));
    chatDetail.node.replaceChildren(...(wearing && items.length > 1 ? [sizeBox, list] : [list]));
  }
  function appendChatDetail(ids, replace) {
    if (replace && chatDetail && chatDetail.node.isConnected) {
      chatDetail.ids = ids;
      fillChatDetail();
      keepInView();
      return;
    }
    lastLine = null;
    chatDetail = { ids, node: el("div", { class: "chat-detail" }) };
    $("lines").append(chatDetail.node);
    fillChatDetail();
    pinned = chatDetail.node;
    keepInView();
  }

  // A tall card stays readable from its top while the stylist keeps talking below it.
  let pinned = null;
  function keepInView() {
    const box = $("lines");
    if (pinned && pinned.isConnected) box.scrollTop = Math.min(pinned.offsetTop - box.offsetTop - 4, box.scrollHeight);
    else box.scrollTop = box.scrollHeight;
  }

  const listeningText = () => "듣고 있어요";

  function appendChatProductCard(g, opts = {}) {
    const browseOnly = opts.browseOnly === true;
    // Never split a sentence that is still being spoken: only start a new bubble after closing punctuation.
    if (lastLine && /[.!?요다]\s*$/.test(lastLine.textContent)) lastLine = null;
    pinned = null;
    const wearBtn = el("button", { type: "button", class: "btn sm solid" }, browseOnly ? "입어보기" : "다시 입기");
    wearBtn.addEventListener("click", () => {
      wearBtn.textContent = "다시 입기";
      wear(g);
    });
    const card = el(
      "div",
      { class: "chat-product" },
      el("img", { src: g.cutout || g.image || "", alt: "" }),
      el(
        "div",
        {},
        g.brand ? el("div", { class: "chat-product-brand" }, g.brand) : null,
        el("strong", {}, g.name),
        g.price ? el("div", { class: "chat-product-price" }, g.price) : null,
        sellerLine(g) ? el("div", { class: "chat-product-retailer" }, sellerLine(g)) : null,
        g.redrawn ? el("div", { class: "chat-product-note" }, "AI로 재현한 상품 이미지") : null,
        el(
          "div",
          { class: "chat-product-actions" },
          wearBtn,
          buyButton(g)
        )
      )
    );
    $("lines").append(card);
    if (progressNode) $("lines").append(progressNode);
    $("lines").scrollTop = $("lines").scrollHeight;
  }

  function updateMicUI(micState) {
    const on = micState === "on";
    const blocked = micState === "blocked";
    const ready = Boolean(stylist && stylist.isReady);
    const btn = $("live-mic-btn");
    btn.setAttribute("aria-pressed", String(on));
    const use = $("live-mic-icon").querySelector("use");
    if (use) use.setAttribute("href", on ? "#i-mic" : "#i-mic-off");
    $("live-mic-label").textContent = on ? "마이크 켜짐" : "마이크 꺼짐";
    $("mic-banner").hidden = !ready || on;
    $("mic-banner-text").textContent = blocked
      ? (state.inExtension
          ? "사이드 패널에서 마이크 권한이 차단되었습니다. 먼저 권한을 허용하거나 글로 바로 질문하세요."
          : "마이크 권한이 꺼져 있어요. 글로도 대화할 수 있어요.")
      : "마이크가 꺼져 있어요.";
    $("mic-grant-tab").hidden = !(ready && blocked && state.inExtension);
    if (ready) {
      $("voice-state").textContent = on ? listeningText() : "글로 대화할 수 있어요";
    }
  }

  function syncLiveContext() {
    if (stylist) stylist.syncContext(buildLiveMemoryPayload());
  }

  function currentBagSide() {
    const bag = state.worn.find((g) => g.visible !== false && garmentSlot(g) === "bag");
    if (bag && isConcreteBagStyle(bag.style)) return bag.style;
    if (state.look && isConcreteBagStyle(state.look.bag_side)) return state.look.bag_side;
    return "";
  }

  function currentWornIds() {
    return state.worn.filter((g) => g.visible !== false).map((g) => g.id);
  }

  function sendFitted(payload) {
    if (!stylist) return;
    const fitId = payload && typeof payload.fit_id === "string" ? payload.fit_id : "";
    const resolvedIds =
      payload && Array.isArray(payload.resolved_fit_ids)
        ? payload.resolved_fit_ids.filter(Boolean)
        : fitId
          ? [fitId]
          : [];
    stylist.send({
      type: "fitted",
      ok: Boolean(payload && payload.ok),
      fit_id: fitId,
      resolved_fit_ids: resolvedIds,
      status: (payload && payload.status) || (payload && payload.ok ? "applied" : "error"),
      applied_style: (payload && payload.applied_style) || "",
      slot: (payload && payload.slot) || "",
      bag_side: payload && payload.bag_side !== undefined ? payload.bag_side : currentBagSide(),
      worn_ids: currentWornIds(),
      ctx_seq: ctxSeq,
      detail: (payload && payload.detail) || "",
    });
  }

  /* The stylist sees the finished look, comments on it and asks what is next. */
  async function tellFitted(payload, job = state.job) {
    if (!stylist) return;
    const session = stylist;
    if (!session.camStream && session.isReady) {
      await sendLook();
      if (job !== state.job || stylist !== session) return;
    }
    sendFitted(typeof payload === "boolean" ? { ok: payload, status: payload ? "applied" : "error" } : payload);
  }

  function cancelPendingAiFits() {
    if (!pendingAiFits.size) return;
    const entries = [...pendingAiFits.values()];
    pendingAiFits.clear();
    if (!stylist) return;
    for (const pf of entries) {
      sendFitted({ fit_id: pf.fit_id, ok: false, status: "cancelled", slot: pf.slot || "" });
    }
  }

  function evaluatePendingFit(pf, ok, verified, detail) {
    const activeWorn = state.worn.filter((g) => g.visible !== false);
    if (!ok) {
      return { ok: false, status: "error", slot: pf.slot || "", applied_style: "", detail: detail || "" };
    }
    if (pf.kind === "adjust_wearing") {
      const target = pf.garment_id
        ? activeWorn.find((g) => g.id === pf.garment_id) || null
        : pf.slot
          ? activeWorn.find((g) => garmentSlot(g) === pf.slot) || null
          : null;
      if (!target) {
        return { ok: false, status: "removed_by_user", slot: pf.slot || "", applied_style: "", detail: "" };
      }
      if (!verified) {
        return {
          ok: false,
          status: "error",
          slot: pf.slot || garmentSlot(target),
          applied_style: "",
          detail: detail || "착용 검증을 통과하지 못했습니다",
        };
      }
      const curStyle = target.style || "auto";
      if (!pf.target_style || curStyle === pf.target_style) {
        return {
          ok: true,
          status: "applied",
          slot: pf.slot || garmentSlot(target),
          applied_style: curStyle,
          detail: "",
        };
      }
      return { ok: false, status: "cancelled", slot: pf.slot || garmentSlot(target), applied_style: curStyle, detail: "" };
    }
    if (pf.kind === "try_on" || pf.kind === "import_and_wear") {
      const ids =
        Array.isArray(pf.target_ids) && pf.target_ids.length
          ? pf.target_ids
          : pf.garment_id
            ? [pf.garment_id]
            : [];
      const stillWorn = ids.length ? ids.some((id) => activeWorn.some((g) => g.id === id)) : activeWorn.length > 0;
      if (!stillWorn) {
        return { ok: false, status: "removed_by_user", slot: pf.slot || "", applied_style: "", detail: "" };
      }
      if (!verified) {
        return {
          ok: false,
          status: "error",
          slot: pf.slot || "",
          applied_style: "",
          detail: detail || "착용 검증을 통과하지 못했습니다",
        };
      }
      const first = ids.map((id) => activeWorn.find((g) => g.id === id)).find(Boolean);
      return {
        ok: true,
        status: "applied",
        slot: pf.slot || (first ? garmentSlot(first) : ""),
        applied_style: first ? first.style || "auto" : "",
        detail: "",
      };
    }
    if (pf.kind === "take_off") {
      const ids = Array.isArray(pf.target_ids) ? pf.target_ids : [];
      const anyLeft = ids.some((id) => activeWorn.some((g) => g.id === id));
      if (anyLeft || !verified) {
        return { ok: false, status: "error", slot: pf.slot || "", applied_style: "", detail: detail || "" };
      }
      return { ok: true, status: "applied", slot: pf.slot || "", applied_style: "", detail: "" };
    }
    return { ok: Boolean(verified), status: verified ? "applied" : "error", slot: pf.slot || "", applied_style: "", detail: detail || "" };
  }

  async function reconcilePendingAiFits(ok, verified, job = state.job, detail = "") {
    if (!pendingAiFits.size) return;
    if (!stylist) {
      pendingAiFits.clear();
      return;
    }
    const ready = [...pendingAiFits.values()].filter((pf) => !pf.resolving && !pf.awaiting_batch);
    if (!ready.length) return;
    const session = stylist;
    if (!session.camStream && session.isReady) {
      await sendLook();
      if (job !== state.job || stylist !== session) return;
    }
    const finalReady = ready.filter((pf) => pendingAiFits.get(pf.fit_id) === pf);
    if (!finalReady.length) return;
    const groups = new Map();
    for (const pf of finalReady) {
      pendingAiFits.delete(pf.fit_id);
      const outcome = evaluatePendingFit(pf, ok, verified, detail);
      const gKey = `${outcome.ok}|${outcome.status}|${outcome.slot}|${outcome.applied_style}`;
      if (!groups.has(gKey)) {
        groups.set(gKey, { outcome, fitIds: [pf.fit_id], lastFitId: pf.fit_id });
      } else {
        const g = groups.get(gKey);
        g.fitIds.push(pf.fit_id);
        g.lastFitId = pf.fit_id;
      }
    }
    for (const g of groups.values()) {
      sendFitted({
        fit_id: g.lastFitId,
        resolved_fit_ids: g.fitIds,
        ok: g.outcome.ok,
        status: g.outcome.status,
        applied_style: g.outcome.applied_style,
        slot: g.outcome.slot,
        detail: g.outcome.detail,
      });
    }
  }

  async function handleAdjustWearing(m) {
    const fitId = typeof m.fit_id === "string" ? m.fit_id.trim() : "";
    const slot = typeof m.slot === "string" ? m.slot.trim() : "";
    const rawStyle = typeof m.style === "string" ? m.style.trim() : "";
    const rawGid = typeof m.garment_id === "string" ? m.garment_id.trim() : "";
    const resolvedGid = rawGid ? liveIdAlias.get(rawGid) || rawGid : "";
    const pf = fitId
      ? {
          fit_id: fitId,
          kind: "adjust_wearing",
          garment_id: resolvedGid,
          slot,
          target_style: "",
          target_ids: resolvedGid ? [resolvedGid] : [],
          started_at: Date.now(),
          resolving: true,
        }
      : null;
    if (pf) pendingAiFits.set(fitId, pf);

    const findWornTarget = () => {
      const active = state.worn.filter((g) => g.visible !== false);
      if (resolvedGid) {
        return active.find((g) => g.id === resolvedGid) || null;
      }
      if (slot) {
        return active.find((g) => garmentSlot(g) === slot) || null;
      }
      return null;
    };

    let target = findWornTarget();
    if (!target) {
      if (fitId) pendingAiFits.delete(fitId);
      if (!state.busy) clearChatProgress();
      if (fitId) sendFitted({ fit_id: fitId, ok: false, status: "not_worn", slot });
      return;
    }
    const targetSlot = slot || garmentSlot(target);
    if (pf) {
      pf.garment_id = target.id;
      pf.slot = targetSlot;
      pf.target_ids = [target.id];
    }

    let targetStyle = rawStyle;
    if (rawStyle === "opposite" || rawStyle === "opposite_hand" || rawStyle === "opposite_shoulder") {
      const lookFresh = Boolean(!state.busy && !dressInFlight && state.look && state.look.photo);
      let curStyle = isConcreteSlotStyle(targetSlot, target.style)
        ? target.style
        : targetSlot === "outer" && (target.style || "auto") === "auto"
          ? "open"
          : targetSlot === "bag" && lookFresh && isConcreteBagStyle(state.look.bag_side)
            ? state.look.bag_side
            : "";
      if (!curStyle && targetSlot === "bag" && lookFresh) {
        const basePerson = state.person;
        const lookView = state.look;
        const initialTargetId = target.id;
        try {
          const photoData = await imageUrlToDataUrl(lookView.photo);
          const det = await postJson("/api/detect-bag-side", { photo: photoData, angle: "0" });
          if (det && isConcreteBagStyle(det.bag_side)) curStyle = det.bag_side;
        } catch {
          // Leave curStyle empty to report honestly below.
        }
        if (state.person !== basePerson || (fitId && pendingAiFits.get(fitId) !== pf)) {
          if (fitId && pendingAiFits.get(fitId) === pf) {
            pendingAiFits.delete(fitId);
            sendFitted({ fit_id: fitId, ok: false, status: "cancelled", slot: targetSlot });
          }
          return;
        }
        target = state.worn.find((g) => g.visible !== false && g.id === initialTargetId) || null;
        if (!target) {
          if (fitId) pendingAiFits.delete(fitId);
          if (!state.busy) clearChatProgress();
          if (fitId) sendFitted({ fit_id: fitId, ok: false, status: "removed_by_user", slot: targetSlot });
          return;
        }
        if (!curStyle && isConcreteBagStyle(target.style)) curStyle = target.style;
      }
      targetStyle = resolveOppositeStyle(targetSlot, rawStyle, curStyle);
      if (!targetStyle) {
        if (fitId) pendingAiFits.delete(fitId);
        if (!state.busy) clearChatProgress();
        if (fitId) {
          sendFitted({
            fit_id: fitId,
            ok: false,
            status: "error",
            slot: targetSlot,
            detail: "현재 착용 방향을 확인하지 못했습니다",
          });
        }
        return;
      }
    }

    if (!isConcreteSlotStyle(targetSlot, targetStyle)) {
      if (fitId) pendingAiFits.delete(fitId);
      if (!state.busy) clearChatProgress();
      if (fitId) {
        sendFitted({
          fit_id: fitId,
          ok: false,
          status: "error",
          slot: targetSlot,
          detail: "지원하지 않는 착용 스타일입니다",
        });
      }
      return;
    }

    if ((target.style || "auto") === targetStyle) {
      if (fitId) pendingAiFits.delete(fitId);
      if (!state.busy) clearChatProgress();
      if (fitId) {
        sendFitted({
          fit_id: fitId,
          ok: true,
          status: "unchanged",
          applied_style: targetStyle,
          slot: targetSlot,
        });
      }
      return;
    }

    if (pf) {
      pf.target_style = targetStyle;
      pf.garment_id = target.id;
      pf.slot = targetSlot;
      pf.resolving = false;
    }
    const patched = state.worn.map((g) => (g.id === target.id ? { ...g, style: targetStyle, bag_side: "" } : g));
    showChatProgress(`${target.name} 착용 방식을 바꾸는 중`);
    await dress(patched, null);
  }

  async function sendLook() {
    if (!stylist) return;
    try {
      const sheet = Studio ? await Studio.frame() : "";
      if (sheet) {
        if (stylist) stylist.send({ type: "video", data: sheet.split(",")[1] });
        return;
      }
      const view = frontView();
      if (!view) return;
      const img = new Image();
      img.src = view.photo;
      await img.decode();
      const scale = Math.min(1, 768 / Math.max(img.naturalWidth, img.naturalHeight));
      const canvas = el("canvas", { width: Math.round(img.naturalWidth * scale), height: Math.round(img.naturalHeight * scale) });
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      if (stylist) stylist.send({ type: "video", data: canvas.toDataURL("image/jpeg", 0.85).split(",")[1] });
    } catch {
      // Non-fatal: never block user ask() if preview frame fails to decode
    }
  }

  /* ---------- the customer's own designs ---------- */

  const wornDesign = () => {
    const g = state.worn.find((w) => w.visible !== false && w.designKey && Studio && Studio.designOf(w.designKey));
    return g ? Studio.designOf(g.designKey) : null;
  };
  const shareTarget = () => ({ ...state.look, room: roomImage, items: state.worn.filter((g) => g.visible !== false), sketch: (wornDesign() || {}).image || "" });

  /* Puts a finished design on the avatar. Its earlier version leaves the closet, so edits do not pile up. */
  async function wearDesign(items, sketchId) {
    const wearable = items.filter(canWear);
    if (!wearable.length) {
      toast("신발은 전신 마네킹에서 신어볼 수 있습니다.");
      return { ok: false, detail: "전신 마네킹이 아니라 입힐 수 없습니다." };
    }
    const ids = new Set(items.map((g) => g.id));
    const old = new Set(state.mine.filter((g) => !ids.has(g.id) && String(g.designKey || "").startsWith(`${sketchId}.`)).map((g) => g.id));
    state.mine = [...items, ...state.mine.filter((g) => !ids.has(g.id))].slice(0, 48);
    store("mine", state.mine);
    state.cat = "all";
    state.focus = 0;
    renderCats();
    renderWardrobe();
    // A coat from another look would hide the design.
    const covers = !wearable.some((g) => g.category === "outer") && wearable.some((g) => g.category === "dress" || g.category === "top");
    const base = state.worn.filter((w) => !old.has(w.id) && !(covers && w.category === "outer"));
    const same = base.length === state.worn.length && wearable.every((g) => isWorn(g));
    if (!same || !state.look) await dress(wearable.reduce((outfit, g) => nextOutfit(g, outfit), base), wearable[wearable.length - 1]);
    if (state.busy || dressInFlight) return { ok: false, cancelled: true, detail: "다른 옷으로 바뀌었습니다." };
    const on = wearable.every((g) => isWorn(g)) && Boolean(state.look) && state.look.verified !== false;
    if (on && old.size) {
      // Only now: if this fitting had failed, the earlier version would have been put back on.
      state.mine = state.mine.filter((g) => !old.has(g.id));
      store("mine", state.mine);
      renderWardrobe();
      syncLiveContext();
    }
    return on ? { ok: true, designs: wearable.map((g) => g.name) } : { ok: false, detail: "옷은 만들었지만 입히지 못했습니다. 옷장에서 다시 입어볼 수 있습니다." };
  }

  const DESIGN_DOING = { trend: "다음 시즌 트렌드를 찾는 중", sketch: "시안을 그리는 중", edit: "시안에 반영하는 중", wear: "디자인한 옷을 만드는 중" };
  let designRuns = 0;
  async function runDesign(m, session) {
    if (DESIGN_DOING[m.action]) showChatProgress(DESIGN_DOING[m.action]);
    designRuns++;
    let result;
    try {
      result = Studio ? await Studio.command(m) : { ok: false, detail: "디자인 스튜디오를 열 수 없습니다." };
    } catch (err) {
      result = { ok: false, detail: err.message };
    }
    designRuns--;
    if (!designRuns && !state.busy && !liveSearching) clearChatProgress();
    if (stylist !== session) return;
    if (!session.camStream) await sendLook();
    if (stylist === session) session.send({ type: "design_done", request_id: m.request_id, ...result });
  }

  // Items from one request are worn together, in a single render.
  let pendingWear = [];
  let pendingWearPersonKey = "";
  let lastBrowsedItems = [];
  const liveIdAlias = new Map();
  function upsertLiveGarment(raw) {
    const norm = (s) => String(s || "").trim().toLowerCase().replace(/\s+/g, " ");
    const name = String(raw.name || "추천 의상").slice(0, 40);
    const brand = String(raw.brand || "").slice(0, 32);
    const category = VALID_CATS.has(raw.category) ? raw.category : "outer";
    const sig = `${norm(brand)}|${norm(name)}|${category}`;
    const existing = state.mine.find(
      (x) => x.id === raw.id || `${norm(x.brand)}|${norm(x.name)}|${x.category}` === sig
    );
    if (existing && raw.id && existing.id !== raw.id) liveIdAlias.set(String(raw.id), existing.id);
    const g = {
      id: existing ? existing.id : String(raw.id || `live-${Date.now()}`).slice(0, 60),
      mine: true,
      name,
      brand,
      category,
      slot: String(raw.slot || ""),
      acc_slot: String(raw.acc_slot || ""),
      color: String(raw.color || "").slice(0, 20),
      price: onePrice(raw.price),
      price_checked: raw.price_checked === true,
      retailer: String(raw.retailer || "").slice(0, 40),
      page: safeHttpUrl(raw.page),
      redrawn: raw.photo_source === "studio_synthesis",
      image: raw.image,
      cutout: raw.cutout,
    };
    state.mine = [g, ...state.mine.filter((x) => x.id !== g.id)].slice(0, 48);
    store("mine", state.mine);
    return g;
  }
  function flushPendingWear() {
    if (!pendingWear.length) return;
    if (pendingWearPersonKey && (!state.person || state.person.key !== pendingWearPersonKey)) {
      pendingWear = [];
      pendingWearPersonKey = "";
      return;
    }
    const items = pendingWear;
    pendingWear = [];
    pendingWearPersonKey = "";
    const batchFitIds = [];
    for (const [fid, pf] of pendingAiFits.entries()) {
      if (pf.kind === "import_and_wear") {
        pf.awaiting_batch = false;
        batchFitIds.push(fid);
      }
    }
    const wearable = items.filter(canWear);
    const toWear = wearable.filter((g) => !isWorn(g));
    if (toWear.length) {
      const names = toWear.map((g) => g.name).join(", ");
      showChatProgress(`${names} 입혀보는 중`);
      wearMany(items);
      return;
    }
    if (items.some((g) => !canWear(g))) toast("신발은 전신 마네킹에서 신어볼 수 있습니다.");
    clearChatProgress();
    const status = wearable.length ? "unchanged" : "unwearable";
    const ok = status === "unchanged";
    for (const fid of batchFitIds) {
      const pf = pendingAiFits.get(fid);
      pendingAiFits.delete(fid);
      if (pf) sendFitted({ fit_id: fid, ok, status, slot: pf.slot || "" });
    }
  }

  const LEAK_TAGS = "function_calls?|tool_code|tool_call|tool_response|invoke|parameter|thought|thinking|arg_key|arg_value|antml:[a-z_]+|ctrl\\d+";
  const LEAK_PAIR_RE = new RegExp(`<\\s*(${LEAK_TAGS})\\b[^>]*>[\\s\\S]*?<\\s*/\\s*\\1\\s*>`, "gi");
  const LEAK_CLOSE_RE = new RegExp(`<\\s*/\\s*(?:${LEAK_TAGS}|call(?::[a-z0-9_]+)?)\\s*>`, "gi");
  const LEAK_OPEN_RE = new RegExp(`<\\s*(?:${LEAK_TAGS}|call\\s*:[a-z0-9_]+)\\b[\\s\\S]*$`, "i");
  const LEAK_STUB_RE = /<\s*\/?\s*[a-z_|][a-z0-9_:|.-]*$/i;
  const LEAK_CALL_RE = /(?:print\s*\(\s*)?(?:default_api\s*\.\s*)?(?:search_and_try_on|browse_items|take_off|wear_from_closet|adjust_wearing|show_item_info|rotate_avatar|fashion_insight|change_background|save_look|share_look|email_look|design_studio)\s*\([\s\S]*$/i;
  const LEAK_JSON_RE = /\{\s*"(?:action|items|query|slots?|style|garment_ids?|scene|angle|arguments|parameters|function_call|tool_name)"[\s\S]*$/i;
  function stripLeakedMarkup(text) {
    let s = String(text || "");
    for (let i = 0; i < 4; i++) {
      const next = s.replace(LEAK_PAIR_RE, " ");
      if (next === s) break;
      s = next;
    }
    return s
      .replace(/```[\s\S]*?(?:```|$)/g, " ")
      .replace(LEAK_CLOSE_RE, " ")
      .replace(LEAK_OPEN_RE, " ")
      .replace(/<\|[^|>]*\|?>/g, " ")
      .replace(LEAK_CALL_RE, " ")
      .replace(LEAK_JSON_RE, " ")
      .replace(LEAK_STUB_RE, "")
      .replace(/[ \t]{2,}/g, " ");
  }

  let lastLine = null;
  function line(role, text) {
    const prevRaw = lastLine && lastLine.className === role ? lastLine.raw : "";
    const nextRaw = prevRaw + text;
    const display = inDigits(role === "stylist" ? stripLeakedMarkup(nextRaw).replace(/\*\*|__/g, "").replace(/([가-힣][.!?])(?=[가-힣])/g, "$1 ") : nextRaw).trim();
    if (!lastLine || lastLine.className !== role) {
      if (!display && role === "stylist") {
        lastLine = el("p", { class: role, hidden: true });
        lastLine.raw = nextRaw;
        return;
      }
      lastLine = el("p", { class: role });
      lastLine.raw = "";
      if (role === "user") pinned = null;
      $("lines").append(lastLine);
    }
    lastLine.raw = nextRaw;
    if (!display && role === "stylist") {
      if (lastLine.isConnected) lastLine.remove();
      return;
    }
    lastLine.hidden = false;
    if (!lastLine.isConnected) $("lines").append(lastLine);
    lastLine.textContent = display;
    if (progressNode) $("lines").append(progressNode);
    keepInView();
  }

  async function ask(text) {
    if (!stylist) {
      await openVoice();
      if (!stylist) return;
    }
    stylist.resumePlayback();
    lastLine = null;
    line("user", text);
    if (!stylist.camStream) await sendLook();
    if (stylist) stylist.send({ type: "text", text });
  }

  async function toggleLiveCamera() {
    if (!stylist) return;
    const btn = $("live-cam-btn");
    const wrap = $("live-cam-wrap");
    const video = $("live-cam-video");
    if (stylist.camStream) {
      stylist.stopCamera(video);
      wrap.hidden = true;
      btn.setAttribute("aria-pressed", "false");
      sendLook();
      return;
    }
    try {
      await stylist.startCamera(video);
      wrap.hidden = false;
      btn.setAttribute("aria-pressed", "true");
    } catch {
      toast("카메라 권한을 허용해 주세요.");
    }
  }

  function handleVoiceRotate(angle) {
    if (angle === "spin" && live && live.player.turnNow()) {
      state.userDragged = false;
      return;
    }
    state.userDragged = true;
    const deg = angle === "spin" ? 180 : Number(angle) || 0;
    state.yaw = deg;
    paintSeamlessFrame();
    ensureHologramFrames(String(deg), Boolean(state.look));
  }

  /* On phones the closet is a bottom sheet, so the avatar stays in view while choosing. */
  function toggleCloset(open) {
    document.body.classList.toggle("closet-open", open);
    $("open-closet").classList.toggle("on", open);
    if (open) closeVoice();
  }

  function wireMobile() {
    const phone = matchMedia("(max-width: 820px)");
    const place = () => {
      if (phone.matches) $("closet-head").after($("cats"));
      else {
        document.querySelector("nav.rail").before($("cats"));
        toggleClosetOff();
      }
    };
    const toggleClosetOff = () => {
      document.body.classList.remove("closet-open");
      $("open-closet").classList.remove("on");
    };
    phone.addEventListener("change", place);
    place();
    $("open-closet").addEventListener("click", () => toggleCloset(!document.body.classList.contains("closet-open")));
    $("closet-close").addEventListener("click", () => toggleCloset(false));
    $("card-title").addEventListener("click", () => {
      if (state.worn.length && !state.busy) openDetailSheet();
    });
    const root = document.documentElement;
    new ResizeObserver(() => root.style.setProperty("--dock", `${$("card").offsetHeight}px`)).observe($("card"));
    if (window.visualViewport) {
      const lift = () => {
        const kb = Math.max(0, innerHeight - visualViewport.height - visualViewport.offsetTop);
        root.style.setProperty("--kb", `${kb > 80 ? kb : 0}px`);
      };
      visualViewport.addEventListener("resize", lift);
      visualViewport.addEventListener("scroll", lift);
    }
  }

  async function openVoice() {
    if (stylist) return;
    if (document.body.classList.contains("closet-open")) toggleCloset(false);
    pendingWear = [];
    pendingWearPersonKey = "";
    pendingAiFits.clear();
    $("lines").replaceChildren();
    lastLine = null;
    $("live-cam-wrap").hidden = true;
    $("live-cam-btn").setAttribute("aria-pressed", "false");
    $("voice").hidden = false;
    $("open-voice").classList.add("on");
    document.body.classList.add("talking");
    requestAnimationFrame(() => { layoutPerson(); placeItems(); });
    $("voice-state").textContent = "연결하는 중";
    $("asks").hidden = true;
    $("mic-banner").hidden = true;
    updateMicUI("off");
    let failed = "";
    const session = new window.LiveStylist({
      getHello: () => buildLiveMemoryPayload(),
      reconnecting: (attempt) => {
        // Brief drops heal silently; only mention it once the customer would actually notice.
        if (attempt > 3) $("voice-state").textContent = "잠시만 기다려 주세요";
      },
      ready: (isReconnect) => {
        failed = "";
        if (!isReconnect) clearChatProgress();
        $("asks").hidden = false;
        updateMicUI(session.micState);
        syncLiveContext();
        return session.camStream ? undefined : sendLook();
      },
      micState: (st) => updateMicUI(st),
      level: (v, source) => {
        const orb = $("orb");
        orb.style.setProperty("--level", v.toFixed(3));
        orb.classList.toggle("pulse-user", source === "user");
        orb.classList.toggle("pulse-ai", source === "ai");
      },
      message: (m) => {
        if (m.type === "transcript") line(m.role, m.text);
        else if (m.type === "interrupted") {
          lastLine = null;
          if (!state.busy && !designRuns) clearChatProgress();
        } else if (m.type === "turn_complete") {
          lastLine = null;
          if (!liveSearching && !state.busy && !designRuns) clearChatProgress();
        } else if (m.type === "design") {
          runDesign(m, session);
        } else if (m.type === "adjust_wearing") {
          handleAdjustWearing(m);
        } else if (m.type === "try_on") {
          const fitId = typeof m.fit_id === "string" ? m.fit_id.trim() : "";
          const targetId = liveIdAlias.get(m.garment_id) || m.garment_id;
          const g = wardrobe().find((x) => x.id === targetId);
          if (!g) {
            if (!state.busy) clearChatProgress();
            if (fitId) sendFitted({ fit_id: fitId, ok: false, status: "not_found", detail: String(m.garment_id || "") });
          } else if (!canWear(g)) {
            appendChatProductCard(g);
            toast("신발·하의 액세서리는 전신 마네킹이나 전신 사진에서 착용해 볼 수 있습니다.");
            if (!state.busy) clearChatProgress();
            if (fitId) sendFitted({ fit_id: fitId, ok: false, status: "unwearable", slot: garmentSlot(g) });
          } else if (isWorn(g)) {
            appendChatProductCard(g);
            if (!state.busy) clearChatProgress();
            if (fitId) {
              const cur = state.worn.find((w) => w.id === g.id);
              sendFitted({
                fit_id: fitId,
                ok: true,
                status: "unchanged",
                slot: garmentSlot(g),
                applied_style: cur ? cur.style || "auto" : "auto",
              });
            }
          } else {
            appendChatProductCard(g);
            if (fitId) {
              pendingAiFits.set(fitId, {
                fit_id: fitId,
                kind: "try_on",
                garment_id: g.id,
                slot: garmentSlot(g),
                target_style: "",
                target_ids: [g.id],
                started_at: Date.now(),
              });
            }
            showChatProgress(`${g.name} 입혀보는 중`);
            wear(g);
          }
        } else if (m.type === "item_info") {
          if (Array.isArray(m.garment_ids)) appendChatDetail(m.garment_ids.map(String), m.replace === true);
        } else if (m.type === "backdrop") {
          if (paintNote) paintNote.remove();
          changeBackdrop(m.scene, m.image);
        } else if (m.type === "backdrop_status") {
          if (paintNote) paintNote.remove();
          if (m.text) {
            paintNote = el("div", { class: "chat-progress", role: "status" }, el("i"), el("span", {}, String(m.text).slice(0, 100)));
            $("lines").append(paintNote);
            keepInView();
          }
        } else if (m.type === "take_off") {
          const fitId = typeof m.fit_id === "string" ? m.fit_id.trim() : "";
          const rawIds = Array.isArray(m.garment_ids) ? m.garment_ids : [];
          const ids = new Set(rawIds.map((id) => liveIdAlias.get(String(id)) || String(id)));
          const off = state.worn.filter((w) => ids.has(w.id));
          if (off.length) {
            if (fitId) {
              pendingAiFits.set(fitId, {
                fit_id: fitId,
                kind: "take_off",
                garment_id: off[0].id,
                slot: garmentSlot(off[0]),
                target_style: "",
                target_ids: off.map((w) => w.id),
                started_at: Date.now(),
              });
            }
            const rest = state.worn.filter((w) => !ids.has(w.id));
            if (rest.some((w) => w.visible !== false)) showChatProgress(`${off.map((w) => w.name).join(", ")} 벗기는 중`);
            dress(rest, null);
          } else if (fitId) {
            sendFitted({ fit_id: fitId, ok: false, status: "not_worn" });
          }
        } else if (m.type === "search_done") {
          if (m.wear !== false) {
            liveSearching = false;
            if (pendingWear.length) flushPendingWear();
            else {
              for (const [fid, pf] of [...pendingAiFits.entries()]) {
                if (pf.kind === "import_and_wear" && pf.awaiting_batch) {
                  pendingAiFits.delete(fid);
                  sendFitted({ fit_id: fid, ok: false, status: "error", detail: "search incomplete" });
                }
              }
              if (!state.busy) {
                clearChatProgress();
                if (!m.found) ensureHologramFrames("", true);
              }
            }
          } else {
            const hasPendingImport =
              pendingWear.length > 0 ||
              [...pendingAiFits.values()].some((pf) => pf.kind === "import_and_wear" && pf.awaiting_batch);
            if (!hasPendingImport) liveSearching = false;
            if (!state.busy && !hasPendingImport) {
              clearChatProgress();
              if (!m.found) ensureHologramFrames("", true);
            }
          }
          if (Array.isArray(m.missed) && m.missed.length) toast(`찾지 못한 상품: ${m.missed.join(", ").slice(0, 80)}`);
        } else if (m.type === "notice") {
          toast(String(m.text || "").slice(0, 80));
        } else if (m.type === "import_and_wear" || m.type === "browse_item") {
          const isBrowse = m.type === "browse_item";
          const fitId = !isBrowse && typeof m.fit_id === "string" ? m.fit_id.trim() : "";
          const validGarment = Boolean(
            m.garment &&
              isSafeRasterDataUrl(m.garment.image) &&
              isSafeRasterDataUrl(m.garment.cutout)
          );
          if (!validGarment) {
            if (!isBrowse) {
              if (m.remaining > 0) {
                if (fitId && !pendingAiFits.has(fitId)) {
                  pendingAiFits.set(fitId, {
                    fit_id: fitId,
                    kind: "import_and_wear",
                    garment_id: "",
                    slot: "",
                    target_style: "",
                    target_ids: [],
                    awaiting_batch: true,
                    started_at: Date.now(),
                  });
                }
              } else {
                liveSearching = false;
                if (pendingWear.length) {
                  flushPendingWear();
                } else {
                  if (!state.busy) clearChatProgress();
                  if (fitId) {
                    const existing = pendingAiFits.get(fitId);
                    if (!existing || !existing.target_ids.length) {
                      pendingAiFits.delete(fitId);
                      sendFitted({ fit_id: fitId, ok: false, status: "error", detail: "invalid garment image" });
                    }
                  }
                }
              }
            }
          } else {
            const g = upsertLiveGarment(m.garment);
            state.cat = "all";
            state.focus = 0;
            renderCats();
            renderWardrobe();
            syncLiveContext();
            appendChatProductCard(g, { browseOnly: isBrowse });
            if (isBrowse) {
              if (!lastBrowsedItems.some((x) => x.id === g.id)) lastBrowsedItems.push(g);
              if (!(m.remaining > 0)) {
                liveSearching = false;
                if (!state.busy) clearChatProgress();
              }
            } else {
              if (fitId) {
                const prev = pendingAiFits.get(fitId);
                if (prev) {
                  if (!prev.garment_id) prev.garment_id = g.id;
                  if (!prev.slot) prev.slot = garmentSlot(g);
                  if (!prev.target_ids.includes(g.id)) prev.target_ids.push(g.id);
                  prev.awaiting_batch = m.remaining > 0;
                } else {
                  pendingAiFits.set(fitId, {
                    fit_id: fitId,
                    kind: "import_and_wear",
                    garment_id: g.id,
                    slot: garmentSlot(g),
                    target_ids: [g.id],
                    target_style: "",
                    started_at: Date.now(),
                    awaiting_batch: m.remaining > 0,
                  });
                }
              }
              pendingWearPersonKey = state.person ? state.person.key : "";
              pendingWear.push(g);
              if (!(m.remaining > 0)) {
                liveSearching = false;
                flushPendingWear();
              }
            }
          }
        } else if (m.type === "status") {
          if (m.text) {
            if (!liveSearching) {
              // Give the search every bit of model capacity; angles of the old outfit are about to be stale anyway.
              abortStaleHologram();
              cancelAllSpeculative();
              if (String(m.text).includes("후보")) lastBrowsedItems = [];
            }
            liveSearching = true;
            showChatProgress(m.text);
          } else {
            liveSearching = false;
            if (!state.busy) clearChatProgress();
          }
        } else if (m.type === "rotate_avatar") {
          handleVoiceRotate(m.angle);
        } else if (m.type === "save_look") saveLook();
        else if (m.type === "share_look") {
          if (Studio && Studio.isOpen() && Studio.share({ format: m.format, network: m.network, caption: m.caption })) {
            // The sketch on the board is what the customer is looking at.
          } else if (state.look && !state.busy) {
            window.AtelierShare.open(
              shareTarget(),
              { format: m.format, network: m.network, caption: m.caption }
            );
          } else if (state.looks.length) {
            if (!$("looks-sheet").open) $("looks-sheet").showModal();
            toast("저장한 룩에서 공유 버튼을 눌러 주세요.");
          } else {
            toast("먼저 옷을 입어본 뒤 공유할 수 있습니다.");
          }
        } else if (m.type === "email_look") {
          const to = String(m.to || "").trim();
          const noteTxt = String(m.note || "").trim();
          if (state.look && !state.busy) {
            window.AtelierShare.emailLook(
              shareTarget(),
              to,
              noteTxt
            );
          } else if (lastBrowsedItems.length) {
            window.AtelierShare.emailLook({ items: lastBrowsedItems }, to, noteTxt || "추천 상품 리스트입니다.");
          } else if (state.looks.length) {
            window.AtelierShare.emailLook(state.looks[0], to, noteTxt);
          } else {
            toast("이메일로 보낼 룩이나 추천 리스트가 아직 없습니다.");
          }
        }
        else if (m.type === "error") failed = m.message;
      },
      end: () => {
        if (stylist !== session) return;
        stylist = null;
        pendingAiFits.clear();
        if (pendingWear.length && (!pendingWearPersonKey || (state.person && state.person.key === pendingWearPersonKey))) {
          flushPendingWear();
        } else {
          pendingWear = [];
          pendingWearPersonKey = "";
        }
        if (!state.busy) clearChatProgress();
        $("live-cam-video").srcObject = null;
        $("live-cam-wrap").hidden = true;
        $("live-cam-btn").setAttribute("aria-pressed", "false");
        $("mic-banner").hidden = true;
        $("orb").style.setProperty("--level", "0");
        $("orb").classList.remove("pulse-user", "pulse-ai");
        $("voice-state").textContent = failed || "대화가 끝났습니다";
        $("asks").hidden = true;
      },
    });
    stylist = session;
    try {
      await session.start(buildLiveMemoryPayload());
    } catch {
      session.stop();
      $("voice-state").textContent = "라이브 연결에 실패했습니다. 다시 열어 주세요.";
    }
  }

  function closeVoice() {
    const s = stylist;
    stylist = null;
    pendingAiFits.clear();
    if (pendingWear.length && (!pendingWearPersonKey || (state.person && state.person.key === pendingWearPersonKey))) {
      flushPendingWear();
    } else {
      pendingWear = [];
      pendingWearPersonKey = "";
    }
    clearChatProgress();
    if (s) s.stop();
    $("live-cam-video").srcObject = null;
    $("live-cam-wrap").hidden = true;
    $("live-cam-btn").setAttribute("aria-pressed", "false");
    $("voice").hidden = true;
    $("open-voice").classList.remove("on");
    document.body.classList.remove("talking");
    requestAnimationFrame(() => { layoutPerson(); placeItems(); });
  }

  /* ---------- how it is built ---------- */

  const ICON = (n) => `/assets/gcp/${n}.svg`;
  const TECH = {
    entry: [["web", "고객 화면", "웹, 휴대폰, 크롬 확장"]],
    core: [["run", "Cloud Run", "앱 서버. 대화 연결을 지키고 모든 AI 호출을 안전하게 대신합니다"]],
    ai: [
      ["agents", "Gemini Live 1", "듣고 보고 말하는 스타일리스트. 말하는 도중에도 옷을 찾고 입힙니다"],
      ["vertex", "Nano Banana 3", "내 사진에 옷을 2K 원본 화질로 입히고, 디자인 시안을 그리고 고칩니다"],
      ["ai", "Gemini Omni 1.2 Flash", "입힌 사진 한 장으로 자연스러운 움직임·360° 회전·5종 포즈 영상을 생성합니다"],
      ["vertex", "Gemini 4 Hydrogen · Helium", "상품과 트렌드를 찾고, 입힌 결과에 빠진 것이 없는지 검사합니다"],
      ["ai", "Gemini Embedding 2", "패션 전문 자료실에서 질문과 뜻이 가까운 지식을 찾습니다"],
      ["vertex", "Google 검색 근거", "실제 판매 상품과 이번 시즌 소식을 확인합니다"],
    ],
    ops: [
      ["security", "Secret Manager", "키는 화면에 내려가지 않습니다"],
      ["vertex", "Cloud Storage", "기본 모델의 사전 생성 포즈·회전 영상을 저장해 1초 안에 재생합니다"],
      ["devops", "Cloud Build · Artifact Registry", "빌드하고 새 버전을 배포합니다"],
      ["observability", "Cloud Logging", "오류와 응답 상태를 기록합니다"],
    ],
    steps: ["\"가을 코트 찾아줘\"라고 말하면 Gemini Live가 바로 알아듣습니다", "Google 검색으로 실제 상품과 사진, 가격, 판매처를 찾습니다", "Nano Banana 3가 그 옷을 내 모습에 입힙니다", "Helium이 빠지거나 잘못된 것이 없는지 확인한 뒤에만 보여 줍니다", "Gemini Omni 1.2 Flash가 5종 포즈와 360° 회전 영상을 만들어 입체적으로 움직입니다", "전문 자료실을 근거로 왜 어울리는지 설명합니다"],
  };
  function renderTech() {
    const node = ([icon, name, text]) => el("div", { class: "node" }, el("img", { src: ICON(icon), alt: "", width: "34", height: "34" }), el("div", {}, el("strong", {}, name), el("p", {}, text)));
    const arrow = () => el("div", { class: "flow", "aria-hidden": "true" });
    $("tech-body").replaceChildren(
      el("div", { class: "arch" }, el("div", { class: "tier" }, ...TECH.entry.map(node)), arrow(), el("div", { class: "tier" }, ...TECH.core.map(node)), arrow(), el("div", { class: "tier ai" }, el("h3", {}, "Google의 최신 AI"), ...TECH.ai.map(node))),
      el("div", { class: "ops" }, el("h3", {}, "안전하고 끊김 없이"), ...TECH.ops.map(node)),
      el("h3", { class: "how" }, "말 한마디가 옷이 되기까지"),
      el("ol", { class: "steps" }, ...TECH.steps.map((s) => el("li", {}, s)))
    );
  }

  /* ---------- start ---------- */

  function wire() {
    document.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
    document.querySelectorAll("dialog").forEach((d) =>
      d.addEventListener("click", (e) => {
        const r = d.getBoundingClientRect();
        if (e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) d.close();
      })
    );
    $("import-sheet").addEventListener("close", () => importRun++);
    $("photo-sheet").addEventListener("close", () => {
      stopWizardCamera();
      saveProfileFromInputs();
    });

    $("prev").addEventListener("click", () => spin(-1));
    $("next").addEventListener("click", () => spin(1));
    addEventListener("keydown", (e) => {
      if (document.querySelector("dialog[open]") || e.target instanceof HTMLInputElement || (Studio && Studio.isOpen())) return;
      if (e.key === "ArrowLeft") spin(-1);
      if (e.key === "ArrowRight") spin(1);
    });
    let from = null;
    $("stage").addEventListener("pointerdown", (e) => {
      if (e.target.closest("#person")) return;
      from = e.clientX;
    });
    addEventListener("pointerup", (e) => {
      if (from !== null && Math.abs(e.clientX - from) > 60) spin(e.clientX < from ? 1 : -1);
      from = null;
    });

    $("compare").addEventListener("click", () => {
      state.comparing = !state.comparing;
      refresh();
      renderPerson(true);
    });
    $("open-detail").addEventListener("click", openDetailSheet);
    $("save").addEventListener("click", () => saveLook());
    $("share").addEventListener("click", () => {
      if (!state.look || state.busy) return;
      window.AtelierShare.open(shareTarget());
    });

    for (const id of ["open-tech", "open-tech-tab"]) $(id).addEventListener("click", () => { renderTech(); $("tech-sheet").showModal(); });
    const pop = $("weather-pop");
    const showWeather = (on) => {
      pop.hidden = !on;
      $("weather-pill").setAttribute("aria-expanded", String(on));
    };
    $("weather-pill").addEventListener("click", (e) => { e.stopPropagation(); showWeather(pop.hidden); });
    document.addEventListener("click", (e) => { if (!pop.hidden && !pop.contains(e.target)) showWeather(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") showWeather(false); });

    $("open-photo").addEventListener("click", () => {
      $("photo-error").hidden = true;
      renderProfileInputs();
      renderAppearanceCard();
      if (!$("photo-sheet").open) $("photo-sheet").showModal();
    });
    $("prof-name").addEventListener("change", saveProfileFromInputs);
    $("prof-height").addEventListener("change", saveProfileFromInputs);
    $("prof-weight").addEventListener("change", saveProfileFromInputs);
    $("prof-gender").querySelectorAll("button").forEach((btn) =>
      btn.addEventListener("click", () => {
        const nextGender = btn.dataset.gender || "";
        if ((state.profile.gender || "") === nextGender) return;
        state.profile.gender = nextGender;
        renderProfileInputs();
        renderAppearanceCard();
        renderWardrobe();
        store("profile", state.profile);
        persistCustomProfileIfNeeded();
        const active = state.worn.filter((g) => g.visible !== false);
        if (active.length) fetchLiveSizeRec(active);
        syncLiveContext();
      })
    );
    $("fit-pref").querySelectorAll("button").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (state.profile.fit_pref === btn.dataset.fit) return;
        state.profile.fit_pref = btn.dataset.fit;
        renderProfileInputs();
        store("profile", state.profile);
        const active = state.worn.filter((g) => g.visible !== false);
        if (active.length) fetchLiveSizeRec(active);
        syncLiveContext();
      })
    );
    $("avatar-mode").querySelectorAll("button").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (state.avatarMode === btn.dataset.mode) return;
        state.avatarMode = btn.dataset.mode;
        syncAvatarModeUI();
        if (!$("wizard-box").hidden) {
          clearWizardCountdown();
          resetWizardBlobs();
          wizStep = 0;
          renderWizardStep();
        }
      })
    );
    $("start-wizard").addEventListener("click", startWizard);
    $("photo-file-input").addEventListener("change", (e) => {
      const files = e.target.files;
      if (files && files.length) buildFromFileList(files);
      e.target.value = "";
    });
    $("cam-stop").addEventListener("click", stopWizardCamera);
    $("wiz-finish-now").addEventListener("click", () => {
      if (wizBlobs.front && !avatarBuilding) {
        clearWizardCountdown();
        buildMannequinFromBlobs(wizBlobs.front, wizBlobs.left, wizBlobs.right, state.avatarMode);
      }
    });
    $("cam-flip").addEventListener("click", () => {
      clearWizardCountdown();
      camFacing = camFacing === "user" ? "environment" : "user";
      openWizardCameraStream(true);
    });
    $("cam-snap").addEventListener("click", async () => {
      try {
        await snapWizardStep();
      } catch (err) {
        $("photo-error").textContent = err.message;
        $("photo-error").hidden = false;
      }
    });
    $("cam-timer").addEventListener("click", () => {
      if (camCountdown) return;
      let left = 3;
      $("cam-count").textContent = String(left);
      $("cam-count").hidden = false;
      camCountdown = setInterval(async () => {
        left--;
        if (left > 0) {
          $("cam-count").textContent = String(left);
          return;
        }
        clearInterval(camCountdown);
        camCountdown = null;
        $("cam-count").hidden = true;
        try {
          await snapWizardStep();
        } catch (err) {
          $("photo-error").textContent = err.message;
          $("photo-error").hidden = false;
        }
      }, 1000);
    });

    $("forget").addEventListener("click", () => {
      abortStaleHologram();
      if (Motion && Motion.clearPrivate) Motion.clearPrivate();
      clearPrivateLooks();
      if (Studio) Studio.clear();
      store("person", { id: state.models[0].id });
      rendered.clear();
      holoCache.clear();
      holoPending.clear();
      holoFailed.clear();
      holoQueues.clear();
      holoRunning.clear();
      state.holoJob++;
      setPerson(state.models[0]);
      $("photo-sheet").close();
    });
    $("restore-closet").addEventListener("click", restoreHiddenDefaults);

    $("open-trends").addEventListener("click", openTrends);
    if (Studio) {
      $("open-studio").addEventListener("click", () => Studio.open());
      $("studio-door").addEventListener("click", () => { $("trend-sheet").close(); Studio.open(); });
      $("edit-design").addEventListener("click", () => { const d = wornDesign(); if (d) Studio.reopen(d.key); });
    }
    $("trend-form").addEventListener("submit", (e) => {
      e.preventDefault();
      searchTrends($("trend-input").value);
    });
    $("trend-chips").replaceChildren(
      ...TREND_PRESETS.map((q) => el("button", { type: "button", on: { click: () => searchTrends(q) } }, q))
    );

    $("open-looks").addEventListener("click", () => { if (!$("looks-sheet").open) $("looks-sheet").showModal(); });
    const qrCard = $("qr-card");
    const qrImg = $("mobile-qr-img");
    const qrPrompt = $("mobile-qr-prompt");
    const hideQr = () => {
      hasMobileQr = false;
      if (qrCard) qrCard.hidden = true;
      if (qrPrompt) qrPrompt.textContent = "아래 주소를 복사해 휴대폰 브라우저에서 열면 모바일 전용 풀스크린 아틀리에가 바로 열립니다.";
    };
    if (qrImg) qrImg.addEventListener("error", hideQr);
    $("open-mobile").addEventListener("click", () => {
      $("mobile-url-text").textContent = publicAppUrl || `${location.origin}/`;
      if (hasMobileQr && qrCard && qrImg) {
        if (!qrImg.getAttribute("src")) qrImg.src = "/assets/mobile_qr.png";
        qrCard.hidden = false;
        if (qrPrompt) qrPrompt.textContent = "휴대폰 기본 카메라로 아래 QR 코드를 스캔하면 모바일 전용 풀스크린 아틀리에가 바로 열립니다.";
      } else {
        hideQr();
      }
      $("copy-mobile-url").textContent = "주소 복사";
      if (!$("mobile-sheet").open) $("mobile-sheet").showModal();
    });
    let copyResetTimer = null;
    $("copy-mobile-url").addEventListener("click", async () => {
      const url = $("mobile-url-text").textContent.trim();
      const btn = $("copy-mobile-url");
      try {
        await navigator.clipboard.writeText(url);
        btn.textContent = "복사됨";
        clearTimeout(copyResetTimer);
        copyResetTimer = setTimeout(() => { btn.textContent = "주소 복사"; }, 2000);
        toast("모바일 접속 주소를 복사했습니다.");
      } catch {
        toast(url);
      }
    });
    $("open-voice").addEventListener("click", () => ($("voice").hidden ? openVoice() : closeVoice()));
    $("voice-close").addEventListener("click", closeVoice);
    $("live-cam-btn").addEventListener("click", toggleLiveCamera);
    $("live-mic-btn").addEventListener("click", async () => {
      if (!stylist) return;
      if (stylist.micState === "on") stylist.disableMic();
      else {
        const ok = await stylist.enableMic();
        if (!ok) toast("브라우저 주소창에서 마이크 권한을 허용해 주세요.");
      }
    });
    $("mic-enable-btn").addEventListener("click", async () => {
      if (!stylist) return;
      const ok = await stylist.enableMic();
      if (!ok) toast("마이크 권한이 차단되어 있습니다. 권한 허용 후 다시 눌러 주세요.");
    });
    $("voice-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const text = $("voice-input").value.trim();
      if (text) ask(text);
      $("voice-input").value = "";
    });
    renderAsks(ASKS);

    wireSeamless360Drag();
    restartMotionLoop();
    new ResizeObserver(() => { layoutPerson(); placeItems(); startLayersGlide(); }).observe($("stage"));
  }

  /* The studio lies over the room: the room rests and cannot be reached with the keyboard meanwhile. */
  function restStage(on) {
    for (const node of document.body.children) {
      if (!node.matches("#studio, #voice, dialog, script, svg, #toast, #drop")) node.inert = !on;
    }
    if (live) live.player.pause(!on || document.hidden);
    renderAsks(on ? ASKS : DESIGN_ASKS);
    $("voice-input").placeholder = on ? "예: 모자 벗겨줘" : "예: 카라를 더 넓게 해 줘";
    if (!on && document.body.classList.contains("closet-open")) toggleCloset(false);
  }

  async function shrinkImage(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      const scale = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
      const c = el("canvas", { width: Math.max(1, Math.round(img.naturalWidth * scale)), height: Math.max(1, Math.round(img.naturalHeight * scale)) });
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#ffffff"; // a drawing exported with a clear background is meant to be on paper
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.92);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  (async () => {
    loadWeather();
    loadGreetManifest();
    loadGreetClip("model_host");
    if (new URLSearchParams(location.search).get("grant_mic") === "1" && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      navigator.mediaDevices
        .getUserMedia({ audio: true })
        .then((s) => {
          s.getTracks().forEach((t) => t.stop());
          toast("마이크 권한이 허용되었습니다. 이제 사이드 패널에서 '마이크 켜기'를 눌러 말씀해 주세요.");
        })
        .catch(() => toast("브라우저 주소창 왼쪽 아이콘에서 마이크를 '허용'으로 바꿔 주세요."));
    }
    const data = await api("/api/catalog");
    extensionOrigin = data.extension_origin || "";
    publicAppUrl = typeof data.public_app_url === "string" ? data.public_app_url : "";
    hasMobileQr = data.has_mobile_qr === true;
    if (window.AtelierShare && window.AtelierShare.setEmailConfigured) {
      window.AtelierShare.setEmailConfigured(data.email_configured === true);
    }
    state.models = data.models;
    motionOn = Boolean(data.motion && Motion);
    state.samples = data.garments.map(withOnePrice);
    state.presets = Array.isArray(data.presets) ? data.presets : [];
    sceneNow = (await load("scene")) || "";
    changeBackdrop("random");
    const rawMine = (await load("mine")) || [];
    const sampleIds = new Set(state.samples.map((s) => s.id));
    state.mine = rawMine.filter(
      (g) =>
        g &&
        typeof g === "object" &&
        !isBannedLegwear(g) &&
        (isSafeRasterDataUrl(g.image) || sampleIds.has(g.sourceId || g.id))
    );
    const repriced = state.mine.some((g) => (g.price || "") !== onePrice(g.price));
    state.mine = state.mine.map(withOnePrice);
    if (repriced || state.mine.length !== rawMine.length) store("mine", state.mine);
    const rawHidden = (await load("hidden_ids")) || [];
    const cleanedHidden = Array.isArray(rawHidden) ? rawHidden.filter((x) => typeof x === "string" && sampleIds.has(x)) : [];
    state.hiddenIds = new Set(cleanedHidden);
    if (Array.isArray(rawHidden) && cleanedHidden.length !== rawHidden.length) store("hidden_ids", cleanedHidden);
    updateRestoreClosetBtn();
    state.looks = ((await load("looks")) || []).map((lk) => ({
      ...lk,
      items: Array.isArray(lk.items) ? lk.items.map(withOnePrice) : [],
    }));
    const savedProfile = await load("profile");
    if (savedProfile && typeof savedProfile === "object") state.profile = { ...state.profile, ...savedProfile };
    for (const key of ["brands", "colors"]) if (!Array.isArray(state.profile[key])) state.profile[key] = [];
    const savedCustom = await load("profile_custom");
    if (savedCustom && typeof savedCustom === "object") state.customProfile = savedCustom;
    renderProfileInputs();
    syncAvatarModeUI();
    let saved = await load("person");
    if (!(await load("host_default"))) {
      // New default character: start everyone with him once. An earlier own mannequin stays available.
      if (saved && saved.photo) store("person_prev", saved);
      saved = null;
      store("person", { id: state.models[0].id });
      store("host_default", 1);
    }
    state.prevPerson = await load("person_prev");
    wire();
    wireMobile();
    wireImport();
    if (Studio) {
      await Studio.attach({
        el,
        icon,
        toast,
        store,
        load,
        post: postJson,
        appearance: effectiveAppearance,
        context: syncLiveContext,
        frame: sendLook,
        live: () => Boolean(stylist && !stylist.camStream),
        voice: () => ($("voice").hidden ? openVoice() : closeVoice()),
        stage: restStage,
        safeImage: isSafeRasterDataUrl,
        safeUrl: safeHttpUrl,
        shrink: shrinkImage,
        wear: wearDesign,
        share: (target, options) => window.AtelierShare.open(target, options),
      });
    }
    renderCats();
    renderWardrobe();
    setPerson((saved && (saved.photo ? saved : state.models.find((m) => m.id === saved.id))) || state.models[0], { isInit: true });
    renderLooks();
  })().catch((err) => toast(err.message));
})();
