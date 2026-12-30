<div align="center">

<img src="frontend/assets/icon-192.png" alt="Atelier Gemini" width="64" height="64" />

# Atelier Gemini

2K Multi-Layer AI Virtual Try-On & Real-Time Voice/Camera Stylist on Google Cloud

Gemini Live 1 · Nano Banana 3 · Gemini Omni 1.2 Flash · Gemini 4 Hydrogen · Gemini Helium · Gemini Embedding 2 · Cloud Run

[![Version](https://img.shields.io/badge/version-v15.0.0-18181B?style=flat-square)](backend/main.py)
[![License](https://img.shields.io/badge/license-Apache%202.0-18181B?style=flat-square)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-18181B?style=flat-square&logo=python&logoColor=white)](#8-quick-start-local-development)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-18181B?style=flat-square&logo=fastapi&logoColor=white)](#6-api--websocket-reference)
[![Cloud Run](https://img.shields.io/badge/Google%20Cloud-Cloud%20Run-18181B?style=flat-square&logo=googlecloud&logoColor=white)](#9-deploying-to-google-cloud-run)
[![Chrome MV3](https://img.shields.io/badge/Chrome%20Extension-MV3%20v1.3.0-18181B?style=flat-square&logo=googlechrome&logoColor=white)](#10-chrome-extension-setup)

[한국어](README.md) &nbsp;|&nbsp; **English**

[Overview](#1-overview) &nbsp;·&nbsp; [Demo Videos & Screenshots](#2-demo-videos--screenshots) &nbsp;·&nbsp; [Architecture](#3-architecture) &nbsp;·&nbsp; [Security & Privacy](#5-security-privacy--secret-hygiene) &nbsp;·&nbsp; [Local Setup](#8-quick-start-local-development) &nbsp;·&nbsp; [Cloud Run Deploy](#9-deploying-to-google-cloud-run)

</div>

<br/>

<p align="center">
  <a href="docs/assets/demos/01-tryon-motion.mp4">
    <img src="docs/assets/demos/01-tryon-motion.webp" alt="Atelier Gemini 2K multi-layer try-on and 5-pose 360-degree motion demo" width="100%" />
  </a>
</p>
<p align="center"><em>Atelier Gemini v15.0.0 live recording — 2K multi-layer try-on and Gemini Omni 1.2 Flash 5-pose / 360° motion (click to open 720p30 MP4)</em></p>

> [!NOTE]
> This is a full-stack reference demo built on Google Cloud Vertex AI and the Gemini Live API. It is not an officially supported Google product. Brand names, prices, and store links in the bundled sample wardrobe are for demonstration purposes only.

> [!IMPORTANT]
> No GCP project IDs, API keys, service account keys, personal emails, live Cloud Run URLs, deployment QR codes, or Chrome extension public keys are committed to this repository. Supply all environment-specific settings via environment variables or a gitignored `.env` file.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Demo Videos & Screenshots](#2-demo-videos--screenshots)
   - [2.1 Feature Demo Videos (Click for 720p30 MP4)](#21-feature-demo-videos-click-for-720p30-mp4)
   - [2.2 Desktop & Mobile Screenshots](#22-desktop--mobile-screenshots)
3. [Architecture](#3-architecture)
   - [3.1 High-Level System Architecture](#31-high-level-system-architecture)
   - [3.2 2K Virtual Try-On & Fail-Closed Visual QA Pipeline](#32-2k-virtual-try-on--fail-closed-visual-qa-pipeline)
   - [3.3 14 Body Slots & 13-Item Simultaneous Layering](#33-14-body-slots--13-item-simultaneous-layering)
   - [3.4 Gemini Live 1 Real-Time Voice & Camera Stylist](#34-gemini-live-1-real-time-voice--camera-stylist)
   - [3.5 Hybrid Fashion Knowledge RAG Pipeline](#35-hybrid-fashion-knowledge-rag-pipeline)
   - [3.6 Chrome Extension (MV3) & SSRF-Safe Import Pipeline](#36-chrome-extension-mv3--ssrf-safe-import-pipeline)
   - [3.7 Head-Crop Avatar Isolation & Off-Loop Background Removal](#37-head-crop-avatar-isolation--off-loop-background-removal)
4. [AI Model Matrix](#4-ai-model-matrix)
5. [Security, Privacy & Secret Hygiene](#5-security-privacy--secret-hygiene)
6. [API & WebSocket Reference](#6-api--websocket-reference)
7. [Repository Structure](#7-repository-structure)
8. [Quick Start (Local Development)](#8-quick-start-local-development)
9. [Deploying to Google Cloud Run](#9-deploying-to-google-cloud-run)
10. [Chrome Extension Setup](#10-chrome-extension-setup)
11. [Environment Variables](#11-environment-variables)
12. [Offline Data Scripts & Testing](#12-offline-data-scripts--testing)
13. [License & Notices](#13-license--notices)

---

## 1. Overview

**Atelier Gemini** is a private virtual fitting studio where users create a full-body digital twin mannequin from a photo, layer up to **13 simultaneous items** from the curated wardrobe, live web search, trend discovery, or any shopping site, inspect 360° rotations and editorial poses, receive per-item AI sizing advice, converse with a live Korean-speaking voice/camera stylist, and export watermarked social share cards — all with browser-only personal storage.

| Capability | Summary |
|---|---|
| 2K Multi-Layer Try-On | Renders tops, outerwear, bottoms, dresses, legwear, shoes, and 8 accessory slots simultaneously using `Nano Banana 3` at 2K resolution with styling controls (`open`, `closed`, `draped`, `tucked`, `untucked`). |
| Fail-Closed Visual QA Gate | Before returning any fitted frame, `Gemini Helium` audits missing items, hallucinated unworn slots (`outer`, `eyewear`, `headwear`, `neckwear`, `bag`), placement defects, and cropped feet (`box[3] > 0.985`), triggering automatic corrective retries. |
| 360° Turntable & Poses | 72-frame spin for the default character, plus on-demand 8-angle rotations (`0°–315°`) and 3 editorial poses (`pose_walk`, `pose_side`, `pose_back_glance`). Rotated frames that fail QA are never exposed. |
| Digital Twin Mannequin | Crops strictly around the **head and neck** from 1 front photo (plus optional left/right 35° angles, up to 3 total) so existing clothes never bleed into the generated white-tee/jeans/sneakers studio mannequin. |
| Live Voice & Camera Stylist | Bidirectional WebSocket bridge to `Gemini Live 1` featuring 13 function-calling tools, session resumption, 60-second browser reattach grace period, Korean spoken-price formatting (`spoken_won`), and adaptive RMS barge-in/floor detection. |
| Hybrid Fashion Knowledge RAG | 174 search-grounded expert notes across 87 topics embedded with `Gemini Embedding 2` (768-dim), ranked with cosine similarity + bigram lexical tie-breaking + gender filtering (with optional live fashion news). |
| Trend-to-Closet | Uses `Google Search` grounding to analyze trends and synthesize 4 studio packshots in parallel with real brands, single numeric prices, and official retailers (filtering out parallel importers and open markets). |
| Design Studio | Pick next-season colors and design elements grounded in Google Search, or upload your own drawing, and `Nano Banana 3` sketches up to 4 directions. Draw on the chosen sketch with a palette, pin comments, or just say the change, then turn it into real garments to try on and share. |
| Budget guard | A spoken budget is split into a cap per item. Products above the cap, or without a readable price, are rejected and searched again before anything is shown. |
| Multi-Channel Import | Supports file upload, drag-and-drop, clipboard paste, product URLs, keyword search, and a **Chrome Extension MV3** side panel. Blocked luxury-mall URLs fall back to Google Search grounding. |
| Per-Item AI Size Advisor | Combines gender, height, weight, fit preference, and appearance profile with brand-specific grounding to output an overall summary and 1:1 per-item sizes (inches, KR/EU/FR/IT, mm). |
| Live Weather & Backdrops | Open-Meteo real-time Seoul Gangnam weather (15-minute TTL cache) with temperature-based tips, 5 curated dual-orientation scenes (`terrace`, `lake`, `pearl`, `skyline`, `pink`), and voice-prompted custom backdrops. |
| Client-Side Social Sharing | Renders `1080×1350` (4:5 feed) and `1080×1920` (9:16 story) composites locally on HTML5 Canvas with an `"Atelier Gemini · AI 가상 피팅"` credit. Enforces Instagram/Threads/X limits and integrates with mobile Web Share sheets. |
| Mobile PWA & Privacy | Installable standalone PWA (`manifest.webmanifest`). All user photos, face references, profiles, saved looks, and custom closet items live exclusively in browser IndexedDB (`atelier`). |

---

## 2. Demo Videos & Screenshots

### 2.1 Feature Demo Videos (Click for 720p30 MP4)

All three recordings below are captured directly from production Atelier Gemini v15.0.0. Click any animated preview to open its 720p 30fps MP4 file.

#### 1) 2K Multi-Layer Virtual Try-On & Gemini Omni 5-Pose / 360° Motion

<p align="center">
  <a href="docs/assets/demos/01-tryon-motion.mp4">
    <img src="docs/assets/demos/01-tryon-motion.webp" alt="2K multi-layer virtual try-on and 5-pose 360-degree motion demo" width="100%" />
  </a>
</p>
<p align="center"><em>Paris Trench Chic Look -> 360° spin, Walk, Back Glance, and Side poses -> instant switch to Classic Tweed Look (<a href="docs/assets/demos/01-tryon-motion.mp4">Open HD MP4</a>)</em></p>

#### 2) Design Studio (Trends, 4 AI Sketches, Freehand Drawing, Live Edits, Wear & Share)

<p align="center">
  <a href="docs/assets/demos/02-design-studio.mp4">
    <img src="docs/assets/demos/02-design-studio.webp" alt="Design Studio trend board, croquis freehand drawing, live edits, wear and share demo" width="100%" />
  </a>
</p>
<p align="center"><em>Pick 2027 trend colors & elements -> 4 Nano Banana 3 sketches -> draw on blank croquis + pin comment -> live boatneck edit -> wear in 2K, spin 360°, and share with sketch (<a href="docs/assets/demos/02-design-studio.mp4">Open HD MP4</a>)</em></p>

#### 3) Gemini Live 1 Stylist, Budget Guard & Custom Paris Backdrop

<p align="center">
  <a href="docs/assets/demos/03-live-stylist-budget.mp4">
    <img src="docs/assets/demos/03-live-stylist-budget.webp" alt="Live stylist spoken budget guard and custom Paris Eiffel Tower terrace backdrop demo" width="100%" />
  </a>
</p>
<p align="center"><em>Spoken 500,000 KRW budget request -> verified under-budget COS dress (220,000 KRW) fitted in 2K -> real-time custom Paris Eiffel Tower terrace backdrop (<a href="docs/assets/demos/03-live-stylist-budget.mp4">Open HD MP4</a>)</em></p>

---

### 2.2 Desktop & Mobile Screenshots

#### Main Stage (2K Multi-Slot Try-On & 5-Pose Motion Bar)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/01-hero-stage.png" alt="Paris Trench Chic Look 2K try-on" width="100%" />
      <p align="center"><em>Butter-yellow trench coat, cream turtleneck, and ivory wide trousers with 5-pose bar</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/02-womens-fitting.png" alt="Classic Tweed Look 2K try-on" width="100%" />
      <p align="center"><em>Ivory tweed jacket, pink organza ribbon blouse, and black pleated midi skirt in 2K</em></p>
    </td>
  </tr>
</table>

#### Design Studio (4 AI Sketches & Blank Croquis Drawing + Pin Comments)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/03-design-studio-trends.png" alt="Design Studio 4 AI sketches" width="100%" />
      <p align="center"><em>Four Nano Banana 3 direction sketches grounded in 2027 trends</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/04-design-studio-draw.png" alt="Design Studio freehand drawing and pin comment" width="100%" />
      <p align="center"><em>Freehand croquis drawing with color palette and numbered pin comment</em></p>
    </td>
  </tr>
</table>

#### Live Stylist (Budget Guard) & Avatar Wizard

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/05-live-stylist.png" alt="Gemini Live 1 stylist drawer with budget-checked product card" width="100%" />
      <p align="center"><em>Gemini Live 1 real-time stylist drawer with budget-verified product card</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/06-avatar-wizard.png" alt="My Mannequin and profile sheet" width="100%" />
      <p align="center"><em>Mannequin wizard, profile metrics, taste tags, and remembered style</em></p>
    </td>
  </tr>
</table>

#### Per-Item AI Sizing & Social Share Sheet (with Sketch)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/07-detail-size.png" alt="Outfit detail and per-item AI sizing" width="100%" />
      <p align="center"><em>Outfit detail sheet with brand-specific 1:1 AI size recommendations</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/08-share-sheet.png" alt="Client-side social share sheet with sketch toggle" width="100%" />
      <p align="center"><em>Client-side 4:5 feed / 9:16 story share sheet with original design sketch option</em></p>
    </td>
  </tr>
</table>

#### Garment Import & In-App Google Cloud Architecture (v15)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/10-import-sheet.png" alt="Garment import sheet" width="100%" />
      <p align="center"><em>Paste/upload, URL/search import, and Chrome MV3 extension v1.3.0 guide</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/09-tech-architecture.png" alt="In-app Google Cloud architecture view" width="100%" />
      <p align="center"><em>Built-in Google Cloud architecture modal featuring Gemini Omni 1.2 Flash and Cloud Storage cache</em></p>
    </td>
  </tr>
</table>

#### Mobile PWA (390×844)

<p align="center">
  <img src="docs/assets/screens/11-mobile-stage.png" alt="Mobile full-screen fitting stage with 5-pose bar" width="38%" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="docs/assets/screens/12-mobile-closet.png" alt="Mobile closet drawer" width="38%" />
</p>
<p align="center"><em>Mobile full-screen stage with 5-pose bar (left) and closet drawer (right)</em></p>

---

## 3. Architecture

### 3.1 High-Level System Architecture

```mermaid
flowchart LR
    subgraph Clients["Client Layer (User Browser)"]
        WEB["Desktop Web SPA<br/>Vanilla JS / CSS / Pretendard"]
        PWA["Mobile PWA<br/>Fullscreen / Canvas Share"]
        EXT["Chrome Extension MV3<br/>Side Panel + Right-Click"]
        IDB[("IndexedDB (atelier)<br/>Photos · Profile · Closet · Looks")]
        AW["AudioWorklet<br/>16 kHz PCM in / 24 kHz out"]
        WEB <--> IDB
        PWA <--> IDB
        WEB <--> AW
        EXT -- "postMessage (origin-checked)" --> WEB
    end

    subgraph CloudRun["Google Cloud Run (FastAPI / Uvicorn · Python 3.13)"]
        MW["Security Headers / CSP<br/>IP Rate Limit (1200/10m)"]
        REST["REST API<br/>/api/* · /extension.zip"]
        WSB["Live WebSocket Bridge<br/>/ws/live · Resumption · 60s Grace"]
        AI["fashion_ai.py<br/>Try-On · QA Gate · Budget · Trends · Sizing"]
        STU["design_studio.py<br/>Trends · Sketches · Drawing Edits"]
        MOT["motion.py<br/>5-Pose · 360° Chroma-Key · GCS Cache"]
        RAG["fashion_knowledge.py<br/>174 Notes · 768-dim float16"]
        WF["web_fetch.py<br/>SSRF Defense + DNS IP Pinning"]
        WX["weather.py<br/>15m TTL Cache"]
        IMG["imaging.py<br/>Isolated ProcessPool (rembg)"]
        LW["loop_watch.py<br/>0.7s Event-Loop Stall Watchdog"]
        MW --> REST
        MW --> WSB
        REST --> AI
        REST --> STU
        REST --> MOT
        REST --> WF
        REST --> WX
        WSB --> AI
        WSB --> STU
        WSB --> RAG
        AI --> IMG
        AI --> WF
    end

    subgraph GCP["Google Cloud AI & External Services"]
        NB3["Vertex AI<br/>gemini-nano-banana-3 (2K)"]
        OMNI["Vertex AI<br/>gemini-omni-1.2-flash (720p)"]
        HYD["Vertex AI<br/>gemini-4-hydrogen"]
        HEL["Vertex AI<br/>gemini-helium"]
        NEO["Vertex AI<br/>gemini-4-neon (fallback)"]
        EMB["Vertex AI<br/>gemini-embedding-2"]
        GS["Google Search Grounding"]
        GCS["Cloud Storage<br/>MOTION_CACHE_BUCKET"]
        LIVE["Gemini Developer API v1beta<br/>gemini-live-1"]
        SM["Secret Manager<br/>GEMINI_API_KEY"]
        METEO["Open-Meteo API"]
        MALL["Public Retailer HTTPS"]
    end

    WEB -- "HTTPS / REST" --> MW
    PWA -- "HTTPS / REST" --> MW
    WEB -- "WSS /ws/live" --> MW

    AI --> NB3
    STU --> NB3
    STU --> HEL
    MOT --> OMNI
    MOT --> GCS
    AI --> HYD
    AI --> HEL
    AI --> NEO
    AI --> GS
    RAG --> EMB
    WSB -- "Bidirectional Live Session" --> LIVE
    SM -. "Runtime env injection" .-> WSB
    WX --> METEO
    WF -- "HTTPS (443, SNI)" --> MALL
```

### 3.2 2K Virtual Try-On & Fail-Closed Visual QA Pipeline

Every try-on (`/api/tryon`) and angle/pose request (`/api/hologram/angle`) passes through a **generate -> parallel cutout + Visual QA -> JSON-bounded corrective retry** loop:

```mermaid
flowchart TD
    REQ["POST /api/tryon<br/>Person + Face Refs (<=3) + Sorted Layers (<=13)"] --> FLOOR{"Subject touches<br/>bottom edge?"}
    FLOOR -- "Yes" --> PAD["_add_floor()<br/>Append 12% backdrop margin"]
    FLOOR -- "No" --> FORB
    PAD --> FORB["_compute_forbidden_slots()<br/>Lock unworn slots<br/>(outer/eyewear/headwear/neckwear/bag)"]
    FORB --> GEN["Nano Banana 3 (2K, 3:4)<br/>Up to 3 transient retries"]
    GEN --> PAR_CUT["Parallel 1: imaging.cut_out()<br/>Isolated rembg + edge cleanup"]
    GEN --> PAR_QA["Parallel 2: Gemini Helium QA Gate<br/>1024px preview, temperature=0.0, JSON"]
    PAR_CUT --> FOOT{"box[3] > 0.985<br/>(cropped feet)?"}
    PAR_QA --> MERGE["Score defects<br/>missing*3 + hallucinated*4 + placement*2"]
    FOOT -- "Yes" --> MERGE
    FOOT -- "No" --> MERGE
    MERGE --> PASS{"QA Passed?"}
    PASS -- "Yes" --> RET["Return 2K JPEG + transparent WebP<br/>+ box + verified=true"]
    PASS -- "No" --> TRY{"attempt < 3<br/>and within deadline?"}
    TRY -- "Yes" --> FB["Build JSON-bounded defect feedback<br/>(blocks second-order prompt injection)"]
    FB --> GEN
    TRY -- "No" --> BEST["Return lowest-defect candidate<br/>(verified, missing_items, hallucinated_items)"]
```

- **Deadlines & strictness**: `/api/tryon` allows up to 3 attempts within 150 s; `/api/hologram/angle` allows up to 2 attempts within 90 s and raises `HTTP 422` if both fail so broken rotations are never displayed.
- **Occlusion awareness**: Pure rear views (`180°`) skip `eyewear`/`earrings`/`wrist`/`waist`; rear angles with outerwear skip `top`/`waist`; long trousers skip `legwear` to avoid false rejections.
- **Fail-closed on QA errors**: If the QA model call fails or returns malformed JSON, the gate returns `passed: False`, `qa_error: True`.

### 3.3 14 Body Slots & 13-Item Simultaneous Layering

`backend/config.py` defines 7 categories (`CATEGORIES`) and 8 accessory sub-slots (`ACCESSORY_SLOTS`), totaling **14 canonical body slots (`BODY_SLOTS`)**. Because `dress` is mutually exclusive with `top` + `bottom`, up to **13 distinct items (`MAX_WORN_SLOTS`)** can be worn simultaneously without cross-slot eviction.

| Layer Order | Category | Slots | Style Options (`VALID_STYLES`) | Unworn Hallucination Lock |
|---:|---|---|---|---|
| 0 | `legwear` | `legwear` | `auto` | No |
| 1 | `dress` | `dress` (excludes `top`+`bottom`) | `auto` | No |
| 2 | `bottom` | `bottom` | `auto` | No |
| 3 | `top` | `top` | `auto`, `tucked`, `untucked` | No |
| 4 | `outer` | `outer` | `auto` (`open`), `open`, `closed`, `draped` | Yes (`outer`) |
| 5 | `shoes` | `shoes` | `auto` | No |
| 6 | `accessory` | `headwear`, `eyewear`, `neckwear`, `bag`, `wrist`, `waist`, `earrings`, `other` | `auto` | Yes (`headwear`, `eyewear`, `neckwear`, `bag`) |

### 3.4 Gemini Live 1 Real-Time Voice & Camera Stylist

The browser WebSocket and `Gemini Live 1` session have decoupled lifetimes so idle disconnects, `GoAway` signals, or brief client network drops stay invisible to the user.

```mermaid
sequenceDiagram
    participant U as Browser (live.js + AudioWorklet)
    participant B as _Bridge (live_bridge.py)
    participant G as Gemini Live 1 (v1beta)
    participant T as Worker Pool (Search / RAG / Backdrop)

    U->>B: WSS /ws/live + hello(sid, closet, profile, worn, weather)
    B->>G: client.aio.live.connect(Aoede, ko-KR, resumption handle, 13 tools)
    G-->>B: Session open + session_resumption_update
    B-->>U: ready(model, sid)

    par Realtime audio
        U->>B: audio (16 kHz PCM, 80 ms, 60-chunk buffer)
        B->>B: _listen() adaptive RMS floor detection
        B->>G: send_realtime_input(audio)
    and Optional camera
        U->>B: video (JPEG, <=720px, every 1.8 s)
        B->>G: send_realtime_input(video)
    end

    G-->>B: tool_call: search_and_try_on(items)
    B->>T: ThreadPoolExecutor(24) parallel search
    B-->>G: Immediate FunctionResponse ("searching") — non-blocking
    G-->>U: audio (24 kHz PCM) + transcript

    T-->>B: Verified product + packshot/cutout
    B-->>U: import_and_wear + search_done
    U->>B: fitted(ok=true)
    B->>B: Wait until user & model are idle (_tell)
    B->>T: fashion_knowledge.search() (top 2 notes)
    B->>G: [Fitting complete] system note (turn_complete=true)
    G-->>U: audio + transcript (grounded 1-sentence comment)

    Note over U,B: Temporary browser drop
    U--xB: Socket closes
    Note over B: 60s REATTACH_GRACE_S kept alive<br/>Up to 60 non-audio events queued
    U->>B: Exponential backoff reconnect + hello(same sid)
    B-->>U: ready + queued backlog flushed
```

#### Registered Live Tools (13)

| Tool | Purpose | Limits / Guards |
|---|---|---|
| `search_and_try_on` | Search the web for real products and try them on | Max 4 items/call, 40/session, 75 s timeout, spoken budget cap enforcement |
| `browse_items` | Show candidate product cards without dressing the avatar | Max 4 items/call; leaves avatar unchanged when user asks to browse only |
| `adjust_wearing` | Adjust how a worn item sits (bag hand side, open/closed coat, sleeves) | Allowlisted slots & styles; confirms visual result before reporting done |
| `take_off` | Remove specified slots (or `all`) | Deterministic `wants_take_off` fallback if the model only speaks without calling |
| `wear_from_closet` | Wear an existing closet item when explicitly requested | Rejects unsolicited substitutions when the user did not reference the closet |
| `show_item_info` | Render product cards (photo, price, size, store link) in chat | Deterministic `wants_item_info` fallback early and on `turn_complete` |
| `rotate_avatar` | Rotate avatar (`0`, `90`, `180`, `270`) | Rejects unsupported angles |
| `fashion_insight` | Query hybrid fashion RAG (+ live news when `latest=true`) | 14 s timeout, opposite-gender penalty |
| `change_background` | Switch to 5 preset scenes, `random`, or `custom` painted place | 5 s debounce, max 12 custom backdrops/session |
| `save_look` | Save current outfit to browser `'My Looks'` | Only invoked when asked |
| `share_look` | Open share sheet (`feed`/`story`, `instagram`/`threads`/`x`, `caption`) | Refuses when no look is worn; never auto-posts |
| `email_look` | Open email composer with outfit summary and items | Reports truthfully when SMTP is not configured |
| `design_studio` | Drive Design Studio (`trend`, `sketch`, `pick`, `edit`, `previous`, `wear`, `share`) | Rejects overlapping jobs; deterministic `wants_design` fallback on turn end |

### 3.5 Hybrid Fashion Knowledge RAG Pipeline

- **Offline build** (`scripts/build_fashion_knowledge.py`): Researches **87 topics** (common, men, women) via Google Search grounding into **174 sourced Korean expert notes** (`backend/data/fashion_knowledge.json`), embedded with `gemini-embedding-2` (768-dim L2-normalized) and stored as `float16` (`backend/data/fashion_knowledge.npy`, ~264 KB).
- **Runtime scoring** (`backend/services/fashion_knowledge.py`): Combines cosine similarity + `0.12 * bigram_lexical_overlap` minus `0.25` when a note targets the opposite gender. Falls back cleanly to lexical scoring if the embedding endpoint is unreachable.

### 3.6 Chrome Extension (MV3) & SSRF-Safe Import Pipeline

```mermaid
flowchart TD
    SRC1["Upload / Drag-and-Drop / Paste"] --> DET["detect_garments()<br/>Gemini Helium (up to 4 boxes)"]
    SRC2["Chrome Extension MV3<br/>1) inline data: URL (>=80px)<br/>2) captureVisibleTab + DOM rect crop<br/>3) in-browser session fetch"] --> DET
    SRC3["Product URL"] --> SSRF["web_fetch.fetch_product()<br/>HTTPS(443) · DNS check · IP pinning · SNI"]
    SSRF -- "HTTP 200 (image/HTML)" --> DET
    SSRF -- "401/403/406/429/5xx" --> FALL["resolve_blocked_product_url()<br/>Google Search + studio packshot"]
    SRC4["Keyword Search (/api/import/search)"] --> SRCH["search_and_create_garment()<br/>Google Search -> official filter -> packshot"]
    DET --> ENR["enrich_garment_metadata()<br/>Fill brand, single price, retailer"]
    ENR --> EXT["extract_garment()<br/>Ghost-mannequin synthesis + rembg cutout"]
    FALL --> EXT
    SRCH --> OUT["Add to Closet + Try On"]
    EXT --> OUT
```

- **SSRF defense (`backend/services/web_fetch.py`)**: Enforces `https://` on port 443 with no credentials; resolves DNS and verifies **every** returned IP is globally routable (blocking private, loopback, link-local, multicast, reserved, unspecified, IPv4-mapped, and NAT64 `64:ff9b::/96` / `64:ff9b:1::/48`); connects directly to the vetted IP with `Host` and TLS `sni_hostname` to prevent DNS rebinding; re-checks every redirect hop (max 8); sets `trust_env=False`, 8 MB response cap, 15 s total deadline, and origin-only `Referer`.
- **Official retailer filtering**: `_GREY_MARKET_RE` excludes open markets, parallel importers, and resale sites, while `one_price()` normalizes prices to a single payable amount and drops ambiguous ranges.

### 3.7 Head-Crop Avatar Isolation & Off-Loop Background Removal

- **Head-crop isolation (`create_mannequin`)**: Extracts `head_box_2d` in parallel across front/left/right uploads and crops tightly to the jawline/neck (`_crop_head_only`) so collars, hoodies, and zippers never leak onto the generated mannequin.
- **Isolated `rembg` worker (`backend/services/imaging.py`)**: Runs `isnet-general-use` inside a single spawned `ProcessPoolExecutor(1)` at `os.nice(10)` with bounded ONNX Runtime threads so matting never blocks the asyncio event loop. Pre-warmed at startup, automatically restarted once on `BrokenProcessPool`, infers alpha at <=1024px, upscales with LANCZOS, and applies `scipy.ndimage.distance_transform_edt` (`clean_edge`) to remove grey studio fringe.
- **Event-loop watchdog (`backend/services/loop_watch.py`)**: Logs stack traces of all threads whenever the event loop lags by `>= 0.7 s`.

---

## 4. AI Model Matrix

Defined in `backend/config.py`:

| Constant | Model ID | Endpoint / Location | Role |
|---|---|---|---|
| `IMAGE_PRIMARY_MODEL` | `gemini-nano-banana-3` | Vertex AI (`global`) | 2K mannequins, layered try-on, 360° angles/poses, Design Studio sketches/edits/garments, custom backdrops, studio packshots |
| `MOTION_MODEL` | `gemini-omni-1.2-flash` | Vertex AI (`global`) | 5-pose (`idle`, `turn`, `walk`, `glance`, `side`) 720p living-avatar motion videos from 1 fitted image |
| `TEXT_PRIMARY_MODEL` | `gemini-4-hydrogen` | Vertex AI (`global`) | Trend analysis, complex reasoning, metadata enrichment, brand sizing |
| `TEXT_FAST_MODEL` | `gemini-helium` | Vertex AI (`global`) | Visual QA gate, garment detection, head-box detection, product search, news summary |
| `TEXT_FALLBACK_MODELS` | `gemini-helium`, `gemini-4-neon` | Vertex AI (`global`) | Ordered fallbacks for text JSON generation |
| `LIVE_PRIMARY_MODEL` | `gemini-live-1` | Gemini Developer API (`v1beta`) | Real-time bidirectional voice (`Aoede`, `ko-KR`) & camera stylist (`/ws/live`) |
| `EMBED_MODEL` | `gemini-embedding-2` | Vertex AI (`global`) | Fashion knowledge RAG embeddings (`output_dimensionality=768`) |
| Local Matting | `isnet-general-use` (`rembg`) | Container CPU (ONNX Runtime) | High-speed alpha cutouts |

---

## 5. Security, Privacy & Secret Hygiene

- **Strict CSP & security headers**: `default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `object-src 'none'`, `base-uri 'none'`, `nosniff`, `Permissions-Policy: camera=(self), microphone=(self), geolocation=()`. `frame-ancestors` allows only `chrome-extension://<EXTENSION_ID>` when a valid 32-char ID (`[a-p]{32}`) is configured, and `'none'` otherwise.
- **Rate limiting & WebSocket hardening**: 1,200 requests per 600 s per IP, max 12 concurrent WebSockets per IP (`MAX_WS_PER_IP`), and strict same-origin checks on `/ws/live` (closing with `1008` on mismatch). OpenAPI/Swagger endpoints are disabled.
- **Image validation**: 14 MB upload cap, 7 MB decoded base64 cap, `Image.MAX_IMAGE_PIXELS = 40_000_000`, format allowlist, EXIF auto-orient, and re-encoding to strip metadata.
- **Prompt-injection boundaries**: Untrusted queries, titles, URLs, appearance fields, and QA defect feedback are serialized as JSON data blocks. `PUBLIC_APP_URL` is validated via `_safe_public_origin()` and escaped with `json.dumps()` before injection into `/extension.zip`.
- **Browser-only personal data**: Photos, `face_refs`, profiles, custom closet items, and saved looks stay strictly in IndexedDB (`atelier` / `kv`). Social share images are generated on client-side Canvas without server upload.
- **Cost protection**: Because `/api/tryon` and `/ws/live` invoke paid generative AI APIs, configure GCP billing alerts and consider placing Cloud Run behind IAM authentication, IAP, or Cloud Armor before exposing publicly.

---

## 6. API & WebSocket Reference

### REST Endpoints

| Method | Path | Rate Limited | Description |
|---|---|---:|---|
| `GET` | `/` | No | Main SPA (`frontend/index.html`) |
| `GET` | `/api/health` | No | Version (`15.0.0`), active models (`image`, `motion`, `text`, `live`), and feature flags |
| `GET` | `/api/weather` | Yes | Live Seoul Gangnam weather and styling tip (Open-Meteo, 15 m cache) |
| `GET` | `/api/catalog` | No | 6 sample models (including `model_host` and `model_muse`), 39 garments, 12 pre-rendered 3-piece outfit `presets` (6 male, 6 female), `motion`, `extension_origin`, `public_app_url`, `has_mobile_qr` |
| `POST` | `/api/person` | Yes | Analyze uploaded photo and return transparent cutout |
| `POST` | `/api/avatar/create` | Yes | Generate full-body `mannequin` or `original` avatar (front + optional left/right, height/weight) |
| `POST` | `/api/import/detect` | Yes | Detect up to 4 wearable items from image or URL + enrich metadata (search fallback for blocked URLs) |
| `POST` | `/api/import/extract` | Yes | Convert crop into ghost-mannequin packshot and transparent thumbnail |
| `POST` | `/api/import/search` | Yes | Search live web for a product, verify retailer, and return packshot + cutout |
| `POST` | `/api/tryon` | Yes | 2K multi-layer try-on gated by Gemini Helium Visual QA |
| `POST` | `/api/motion` | Yes | 5-motion (`idle`, `turn`, `walk`, `glance`, `side`) MP4 + chroma-key metadata (`X-Motion`) via `Gemini Omni 1.2 Flash`, supporting `cached_only` and GCS cache (`MOTION_CACHE_BUCKET`) |
| `POST` | `/api/hologram/angle` | Yes | 2K rotated angle (`45`–`315`) or pose (`pose_walk`, `pose_side`, `pose_back_glance`) with QA gate |
| `POST` | `/api/size-recommend` | Yes | Overall and per-item AI size recommendation |
| `GET` | `/api/trends?q=` | Yes | Trend lookup (1 h LRU cache, max 16 entries) |
| `POST` | `/api/trends/ask` | Yes | Personalized trend analysis + 4 synthesized packshots |
| `POST` | `/api/design/board` · `/element` | Yes | Next-season board (6 colors, 6 design elements, sources) and element pictures; only the default board is cached, weekly |
| `POST` | `/api/design/concepts` · `/sketch` · `/read` | Yes | Directions from the brief, chosen trends or uploaded drawing; one sketch; reading an uploaded drawing |
| `POST` | `/api/design/revise` · `/garment` | Yes | Redraws with marks, pinned comments and spoken wishes (checked by Helium, one retry); turns one sketched garment into a product cut and cutout |
| `GET` | `/extension.zip` | No | Packages `extension/` as a zip (injects `PUBLIC_APP_URL` into `panel.js` when set) |
| `GET` | `/manifest.webmanifest` | No | PWA web manifest |
| `GET` | `/favicon.ico` | No | Favicon |

### WebSocket `/ws/live`

- **Client -> Server**: `hello` (15 s timeout, max 256 KB), `audio` (base64 16 kHz PCM), `video` (base64 JPEG), `context`, `fitted` (`ok: bool`), `text` (max 600 chars), `stop`
- **Server -> Client**: `ready` (`model`, `sid`), `audio` (base64 24 kHz PCM), `transcript` (`role`), `status`, `notice`, `import_and_wear`, `search_done`, `try_on`, `adjust_wearing`, `take_off`, `item_info`, `rotate_avatar`, `backdrop`, `backdrop_status`, `save_look`, `share_look`, `email_look`, `design`, `interrupted`, `turn_complete`, `error`

---

## 7. Repository Structure

```text
atelier-gemini/
├── Dockerfile                      # python:3.13-slim + pre-baked isnet-general-use model
├── requirements.txt                # Python dependencies
├── run_local.sh                    # Loads .env if present and launches Uvicorn (default port 8088)
├── .env.example                    # Placeholder-only environment template
├── .gitignore                      # Excludes .venv, .env, keys, mobile_qr.png, caches
├── .dockerignore / .gcloudignore   # Build/deploy ignore rules
├── LICENSE                         # Apache 2.0
├── README.md / README.en.md        # Korean / English documentation
├── docs/assets/
│   ├── demos/                      # README feature demos (Animated WebP + 720p30 MP4)
│   └── screens/                    # v15 desktop & mobile screenshots (12)
├── backend/
│   ├── config.py                   # Env config, model IDs, body slots, 6 models, 39 garments & 12 presets
│   ├── main.py                     # FastAPI app, CSP middleware, rate limiter, REST/WS routes
│   ├── data/                       # mens_closet.json (11), fashion_knowledge.json (174), .npy (174x768)
│   └── services/                   # auth, design_studio, fashion_ai, live_bridge, motion, fashion_knowledge, imaging, web_fetch, weather, loop_watch
├── frontend/
│   ├── index.html, manifest.webmanifest
│   ├── css/style.css
│   ├── fonts/PretendardVariable.woff2
│   ├── js/                         # app.js, live.js, mic-worklet.js, motion.js, share.js, studio.js
│   └── assets/                     # models (6), garments (39), presets (12), studio croquis, motion, cut, host (72 spin frames), gcp icons, 5 backdrops, 2 intro videos
├── extension/                      # Chrome Extension MV3 (v1.3.0)
├── scripts/                        # generate_assets.py, build_fashion_knowledge.py
└── tests/                          # offline bridge, studio/budget, motion, concurrency fuzz, Playwright share UI, live E2E, live conversation
```

---

## 8. Quick Start (Local Development)

### Prerequisites

- Python **3.13+**
- A Google Cloud project with **Vertex AI API** enabled
- Google Cloud CLI (`gcloud`)
- *(Optional)* A **Gemini API key** for the real-time voice stylist (`/ws/live`)

### Run Locally

```bash
git clone https://github.com/ldu1225/atelier-gemini.git
cd atelier-gemini

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

gcloud auth application-default login
gcloud config set project YOUR_GCP_PROJECT_ID

cp .env.example .env
# Edit .env and set GOOGLE_CLOUD_PROJECT (and GEMINI_API_KEY for /ws/live)

./run_local.sh
```

Open `http://localhost:8088` (append `/?intro=0` to skip the intro video). On first run, `rembg` downloads the `isnet-general-use` ONNX model automatically.

---

## 9. Deploying to Google Cloud Run

Recommended sizing: **4 GiB memory, 2 vCPU, 300 s timeout, `--session-affinity`** (to accommodate `rembg` CPU inference, 2K image processing, and persistent WebSockets).

```bash
export PROJECT_ID="YOUR_GCP_PROJECT_ID"
export REGION="us-central1"
export SERVICE="atelier-gemini"
export SA_NAME="atelier-gemini-sa"
export SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
export SECRET_NAME="atelier-gemini-api-key"

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  aiplatform.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}"

gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Atelier Gemini Runtime" \
  --project="${PROJECT_ID}"

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/aiplatform.user"

# Optional: store Gemini API key for /ws/live
printf '%s' "YOUR_GEMINI_API_KEY" | gcloud secrets create "${SECRET_NAME}" \
  --data-file=- \
  --replication-policy="automatic" \
  --project="${PROJECT_ID}"

gcloud secrets add-iam-policy-binding "${SECRET_NAME}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor" \
  --project="${PROJECT_ID}"

# Add --no-allow-unauthenticated if the service should remain private.
gcloud run deploy "${SERVICE}" \
  --source . \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --service-account "${SA_EMAIL}" \
  --memory 4Gi \
  --cpu 2 \
  --timeout 300 \
  --concurrency 20 \
  --session-affinity \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=global,VERTEX_AI_LOCATION=${REGION}" \
  --set-secrets "GEMINI_API_KEY=${SECRET_NAME}:latest"

export APP_URL="$(gcloud run services describe "${SERVICE}" --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"
gcloud run services update "${SERVICE}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --update-env-vars "PUBLIC_APP_URL=${APP_URL}"
```

*(Optional)* To display a QR code inside the desktop **Mobile** dialog, generate `frontend/assets/mobile_qr.png` pointing to your deployed URL (gitignored). When absent, the QR card hides automatically and the URL copy bar remains usable.

---

## 10. Chrome Extension Setup

1. Download and unzip `GET /extension.zip` from your deployed server (when `PUBLIC_APP_URL` is configured, `panel.js` is rewritten automatically). If loading `extension/` directly, replace `APP` in `extension/panel.js` with your deployed HTTPS URL (no trailing slash).
2. Open `chrome://extensions`, enable **Developer mode**, and click **Load unpacked**.
3. Copy the generated 32-character extension ID (`a–p`) and pass it to `EXTENSION_ID` so the server's CSP `frame-ancestors` header allows embedding:

```bash
gcloud run services update "${SERVICE}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --update-env-vars "EXTENSION_ID=<YOUR_32_CHAR_EXTENSION_ID>"
```

---

## 11. Environment Variables

| Variable | Required | Default | Description |
|---|---:|---|---|
| `GOOGLE_CLOUD_PROJECT` | Yes | *(empty)* | GCP project ID for Vertex AI |
| `GOOGLE_CLOUD_LOCATION` | No | `global` | Vertex AI location for Gemini text/image/embedding models |
| `VERTEX_AI_LOCATION` | No | `us-central1` | Regional Vertex AI location setting |
| `GEMINI_API_KEY` | For Live | *(empty)* | Gemini Developer API key for `gemini-live-1` (inject via Secret Manager on Cloud Run) |
| `GEMINI_API_KEY_SECRET` | No | *(empty)* | Local only: Secret Manager secret name used when `GEMINI_API_KEY` is unset |
| `GCLOUD_ACCOUNT` | No | *(empty)* | Local only: specific `gcloud` account for access tokens; leave empty for ADC/service account |
| `PUBLIC_APP_URL` | No | *(empty)* | Deployed public HTTPS origin (no trailing slash) for mobile URL copy and `/extension.zip` |
| `EXTENSION_ID` | No | *(empty)* | 32-char Chrome extension ID (`[a-p]{32}`) permitted in CSP `frame-ancestors` |
| `HOST` | No | `0.0.0.0` | Bind host for `run_local.sh` |
| `PORT` | No | `8088` (`8080` in Docker) | HTTP server port |
| `REMBG_HOME` | No | `/app/.rembg` (Docker) | Cache directory for `rembg` ONNX models |
| `MOTION_CACHE_BUCKET` | No | *(empty)* | Cloud Storage bucket name for shared 5-pose motion MP4 caching |
| `MOTION_RESOLUTION` | No | `720p` | Output resolution for `Gemini Omni 1.2 Flash` motion videos |
| `SMTP_HOST` / `EMAIL_ALLOWED_RECIPIENTS` | No | *(empty)* | Optional SMTP settings and recipient allowlist for outfit emails (falls back to client compose when unset) |

---

## 12. Offline Data Scripts & Testing

```bash
# Offline regression suites (no network or API keys required)
.venv/bin/python tests/test_live_bridge_offline.py
.venv/bin/python tests/test_studio_offline.py
.venv/bin/python tests/test_motion_offline.py
.venv/bin/python tests/test_concurrency_fuzz.py

# Playwright browser UI test for the share sheet (stubbed try-on)
.venv/bin/pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/test_share_ui.py http://localhost:8088

# Live E2E test against real GCP/Gemini APIs
.venv/bin/python tests/test_e2e_live.py http://localhost:8088

# Rebuild fashion knowledge base or sample packshots
.venv/bin/python scripts/build_fashion_knowledge.py
.venv/bin/python -m scripts.generate_assets
```

---

## 13. License & Notices

- Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE).
- Third-party components include [Pretendard](https://github.com/orioncactus/pretendard), [rembg](https://github.com/danielgatis/rembg) (`isnet-general-use`), [Open-Meteo](https://open-meteo.com/), and Google Cloud architecture icons. All sample garment trademarks belong to their respective owners; bundled garment photos and characters are AI-generated synthetic demo assets.
