<div align="center">

<img src="frontend/assets/icon-192.png" alt="Atelier Gemini" width="64" height="64" />

# Atelier Gemini

Google Cloud 기반 2K 멀티 레이어 AI 가상 피팅 및 실시간 음성·카메라 스타일리스트

Gemini Live 1 · Nano Banana 3 · Gemini Omni 1.2 Flash · Gemini 4 Hydrogen · Gemini Helium · Gemini Embedding 2 · Cloud Run

[![Version](https://img.shields.io/badge/version-v15.0.0-18181B?style=flat-square)](backend/main.py)
[![License](https://img.shields.io/badge/license-Apache%202.0-18181B?style=flat-square)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-18181B?style=flat-square&logo=python&logoColor=white)](#8-빠른-시작-로컬-실행)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-18181B?style=flat-square&logo=fastapi&logoColor=white)](#6-api-및-websocket-레퍼런스)
[![Cloud Run](https://img.shields.io/badge/Google%20Cloud-Cloud%20Run-18181B?style=flat-square&logo=googlecloud&logoColor=white)](#9-google-cloud-run-배포)
[![Chrome MV3](https://img.shields.io/badge/Chrome%20Extension-MV3%20v1.3.0-18181B?style=flat-square&logo=googlechrome&logoColor=white)](#10-크롬-확장-프로그램-설치)

**한국어** &nbsp;|&nbsp; [English](README.en.md)

[개요](#1-개요) &nbsp;·&nbsp; [실화면 데모 영상](#2-실화면-데모-영상-및-화면-미리보기) &nbsp;·&nbsp; [아키텍처](#3-아키텍처) &nbsp;·&nbsp; [보안·프라이버시](#5-보안-프라이버시-및-민감정보-보호) &nbsp;·&nbsp; [로컬 실행](#8-빠른-시작-로컬-실행) &nbsp;·&nbsp; [Cloud Run 배포](#9-google-cloud-run-배포)

</div>

<br/>

<p align="center">
  <a href="docs/assets/demos/01-tryon-motion.mp4">
    <img src="docs/assets/demos/01-tryon-motion.webp" alt="Atelier Gemini 2K 멀티 레이어 피팅 및 5종 포즈·360도 모션 데모" width="100%" />
  </a>
</p>
<p align="center"><em>Atelier Gemini v15.0.0 실화면 데모 — 2K 멀티 레이어 피팅과 Gemini Omni 1.2 Flash 5종 포즈·360° 회전 (클릭하면 720p30 MP4 원본을 열 수 있습니다)</em></p>

> [!NOTE]
> Google Cloud의 최신 생성형 AI(Vertex AI 및 Gemini Live API)로 구축한 풀스택 레퍼런스 데모 애플리케이션입니다. Google이 공식 지원하는 상용 제품이 아니며, 기본 내장된 샘플 옷장의 브랜드명·가격·링크는 데모 참고용 데이터입니다.

> [!IMPORTANT]
> 이 저장소에는 GCP 프로젝트 ID, API 키, 서비스 계정 키, 개인 이메일, 운영 중인 Cloud Run URL 및 QR 코드, 크롬 확장 프로그램 공개 키가 포함되어 있지 않습니다. 로컬 실행 및 배포 시 모든 환경 설정은 환경 변수 또는 `.env`(Git 추적 제외)로 주입합니다.

---

## 목차

1. [개요](#1-개요)
2. [실화면 데모 영상 및 화면 미리보기](#2-실화면-데모-영상-및-화면-미리보기)
   - [2.1 핵심 기능 데모 영상 (클릭 시 720p30 MP4)](#21-핵심-기능-데모-영상-클릭-시-720p30-mp4)
   - [2.2 데스크톱 · 모바일 화면 스크린샷](#22-데스크톱--모바일-화면-스크린샷)
3. [아키텍처](#3-아키텍처)
   - [3.1 전체 시스템 아키텍처](#31-전체-시스템-아키텍처)
   - [3.2 2K 가상 피팅 및 Fail-Closed Visual QA 파이프라인](#32-2k-가상-피팅-및-fail-closed-visual-qa-파이프라인)
   - [3.3 14개 바디 슬롯 및 최대 13개 동시 레이어링 모델](#33-14개-바디-슬롯-및-최대-13개-동시-레이어링-모델)
   - [3.4 Gemini Live 1 실시간 음성·카메라 스타일리스트](#34-gemini-live-1-실시간-음성카메라-스타일리스트)
   - [3.5 하이브리드 패션 지식 RAG 파이프라인](#35-하이브리드-패션-지식-rag-파이프라인)
   - [3.6 크롬 확장 프로그램(MV3) 및 SSRF 방어 기반 상품 가져오기](#36-크롬-확장-프로그램mv3-및-ssrf-방어-기반-상품-가져오기)
   - [3.7 아바타 생성(Head-Crop 격리) 및 백그라운드 누끼 처리](#37-아바타-생성head-crop-격리-및-백그라운드-누끼-처리)
4. [AI 모델 구성](#4-ai-모델-구성)
5. [보안, 프라이버시 및 민감정보 보호](#5-보안-프라이버시-및-민감정보-보호)
6. [API 및 WebSocket 레퍼런스](#6-api-및-websocket-레퍼런스)
7. [프로젝트 구조](#7-프로젝트-구조)
8. [빠른 시작 (로컬 실행)](#8-빠른-시작-로컬-실행)
9. [Google Cloud Run 배포](#9-google-cloud-run-배포)
10. [크롬 확장 프로그램 설치](#10-크롬-확장-프로그램-설치)
11. [환경 변수 레퍼런스](#11-환경-변수-레퍼런스)
12. [오프라인 데이터 재생성 및 테스트](#12-오프라인-데이터-재생성-및-테스트)
13. [라이선스 및 고지](#13-라이선스-및-고지)

---

## 1. 개요

**Atelier Gemini**는 사용자가 자신의 사진으로 전신 디지털 트윈 마네킹을 만들고, 기본 옷장이나 웹 쇼핑몰·실시간 검색·트렌드 분석에서 가져온 의류·신발·액세서리를 최대 **13개 슬롯**까지 동시에 입혀 본 뒤 360° 회전, 에디토리얼 포즈, 맞춤 사이즈 추천, 실시간 음성·카메라 스타일링 상담, SNS 공유까지 한 화면에서 수행하는 프라이빗 가상 피팅 스튜디오입니다.

| 영역 | 핵심 기능 |
|---|---|
| 2K 멀티 레이어 피팅 | `Nano Banana 3` 2K 렌더링으로 상의·아우터·하의·원피스·레그웨어·신발·8종 액세서리 슬롯을 동시 합성 (오픈/클로즈/드레이프/턱인 등 착용 스타일 지원) |
| Fail-Closed Visual QA 게이트 | 합성 결과를 사용자에게 노출하기 전 `Gemini Helium`이 누락 아이템, 미착용 슬롯 환각(코트·선글라스·모자·가방·스카프), 착용 위치 오류, 발 잘림(`box[3] > 0.985`)을 검사하고 자동 보정 재시도 |
| 360° 턴테이블 및 모션 포즈 | 기본 캐릭터 72프레임 스핀과 피팅 결과 8방향 회전(`0°~315°`) 및 3종 포즈(`pose_walk`, `pose_side`, `pose_back_glance`) 지원. 각도 생성 실패 시 결함 프레임을 절대 노출하지 않음 |
| 전신 마네킹(디지털 트윈) | 정면 1장(또는 좌·우 35° 추가, 최대 3장)에서 **얼굴·목선만 크롭**해 기존 일상복 유입을 차단하고, 흰 티셔츠·중청 데님·화이트 스니커즈 차림의 전신 마네킹과 외형 프로필(피부톤·퍼스널컬러·헤어·체형) 생성 |
| 실시간 라이브 스타일리스트 | `Gemini Live 1` 양방향 오디오/비디오 WebSocket 브리지. 13개 툴 호출, 세션 자동 재개(Resumption), 60초 브라우저 재접속 유예, 한국어 가격 한글 읽기(`spoken_won`), 말 끊김 방지 RMS 발화 감지 |
| 하이브리드 패션 지식 RAG | Google 검색으로 검증한 87개 주제 · 174개 전문가 메모를 `Gemini Embedding 2`(768차원) 벡터와 2-gram 어휘 점수로 결합 검색 (필요 시 최신 패션 뉴스 병렬 검색) |
| 실시간 트렌드 → 옷장 | `Google Search` 그라운딩으로 최신 트렌드를 분석하고, 실제 브랜드·단일 가격·공식 판매처(병행수입·오픈마켓 제외)와 스튜디오 팩샷 4종을 병렬 생성해 즉시 착용 |
| 디자인 스튜디오 | 검색으로 확인한 다음 시즌 컬러·디자인을 고르거나 내 시안을 올리면 `Nano Banana 3`가 시안을 최대 4장 그립니다. 고른 시안 위에 팔레트로 그리고, 자리마다 코멘트를 달고, 말로도 고친 뒤 실제 옷으로 만들어 입고 공유합니다. |
| 예산 지키기 | 고객이 예산을 말하면 품목별 상한으로 나눠 검색하고, 가격을 확인할 수 없거나 상한을 넘는 상품은 화면에 올리기 전에 거절하고 다시 찾습니다. |
| 멀티 채널 상품 가져오기 | 이미지 업로드·클립보드 붙여넣기·드래그 앤 드롭·상품 URL·키워드 검색·**Chrome Extension MV3** 우클릭/화면 캡처 지원. 크롤링이 차단된 럭셔리 몰 URL은 Google Search 그라운딩으로 자동 해소 |
| 아이템별 AI 사이즈 추천 | 성별·키·몸무게·선호 핏·외형 분석과 브랜드 특성을 바탕으로 전체 착장 요약 및 아이템별 1:1 사이즈(인치/KR/EU/FR/IT/mm) 제안 |
| 실시간 날씨 및 배경 전환 | Open-Meteo 기반 서울 강남 실시간 날씨(15분 TTL 캐시)와 기온별 스타일링 팁 제공. 5종 내장 배경(`terrace`, `lake`, `pearl`, `skyline`, `pink`) 및 음성으로 원하는 장소 배경 즉석 생성 |
| 클라이언트 사이드 SNS 공유 | HTML5 Canvas로 피드(4:5, `1080×1350`)·스토리(9:16, `1080×1920`) 이미지를 브라우저에서 직접 합성(AI 가상 피팅 워터마크 포함). Instagram·Threads·X 글자 수 제한 자동 맞춤 및 모바일 시스템 공유 시트 연동 |
| 모바일 PWA 및 프라이버시 | `manifest.webmanifest` 기반 standalone PWA. 사용자 사진·얼굴 참조·외형 프로필·저장한 룩·개인 옷장은 모두 브라우저 IndexedDB(`atelier`)에만 저장 |

---

## 2. 실화면 데모 영상 및 화면 미리보기

### 2.1 핵심 기능 데모 영상 (클릭 시 720p30 MP4)

아래 3편의 데모는 운영 중인 Atelier Gemini v15.0.0 실제 화면을 녹화한 영상입니다. 미리보기 애니메이션을 클릭하면 720p 30fps MP4 원본으로 확인할 수 있습니다.

#### 1) 2K 멀티 레이어 가상 피팅 & Gemini Omni 5종 포즈·360° 모션

<p align="center">
  <a href="docs/assets/demos/01-tryon-motion.mp4">
    <img src="docs/assets/demos/01-tryon-motion.webp" alt="2K 멀티 레이어 피팅 및 5종 포즈·360도 회전 데모" width="100%" />
  </a>
</p>
<p align="center"><em>파리 트렌치 시크 룩 → 360° 회전 · 워킹 · 뒤돌아보기 · 옆선 5종 포즈 전환 → 클래식 트위드 룩 즉시 전환 (<a href="docs/assets/demos/01-tryon-motion.mp4">HD MP4 보기</a>)</em></p>

#### 2) 나만의 옷 디자인 스튜디오 (트렌드 · AI 시안 4장 · 직접 그리기 · 음성 수정 · 착장 & 공유)

<p align="center">
  <a href="docs/assets/demos/02-design-studio.mp4">
    <img src="docs/assets/demos/02-design-studio.webp" alt="디자인 스튜디오 트렌드, 크로키 드로잉, 라이브 수정, 착장 및 공유 데모" width="100%" />
  </a>
</p>
<p align="center"><em>2027 트렌드 컬러·디자인 선택 → Nano Banana 3 시안 4장 생성 → 빈 크로키 직접 드로잉·핀 코멘트 → 라이브 스타일리스트 보트넥 수정 → 실제 옷 2K 착장 · 360° 회전 · 스케치 포함 공유 (<a href="docs/assets/demos/02-design-studio.mp4">HD MP4 보기</a>)</em></p>

#### 3) Gemini Live 1 스타일리스트 · 예산 지키기 & 파리 테라스 배경 전환

<p align="center">
  <a href="docs/assets/demos/03-live-stylist-budget.mp4">
    <img src="docs/assets/demos/03-live-stylist-budget.webp" alt="라이브 스타일리스트 예산 지키기 검색 및 커스텀 파리 배경 전환 데모" width="100%" />
  </a>
</p>
<p align="center"><em>"예산 50만원 안에서 파리 저녁 모임 블랙 드레스 찾아 입혀줘" → 예산 검증된 실제 상품(COS 220,000원) 착장 → "파리 에펠탑 테라스 배경으로 바꿔줘" 실시간 배경 생성 (<a href="docs/assets/demos/03-live-stylist-budget.mp4">HD MP4 보기</a>)</em></p>

---

### 2.2 데스크톱 · 모바일 화면 스크린샷

#### 메인 스테이지 (2K 멀티 슬롯 피팅 & 5종 포즈 바)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/01-hero-stage.png" alt="파리 트렌치 시크 룩 2K 피팅" width="100%" />
      <p align="center"><em>버터 옐로 트렌치코트 + 크림 터틀넥 + 아이보리 와이드 팬츠 2K 피팅 및 5종 포즈 바</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/02-womens-fitting.png" alt="클래식 트위드 룩 2K 피팅" width="100%" />
      <p align="center"><em>아이보리 트위드 재킷 + 핑크 오간자 블라우스 + 블랙 플리츠 스커트 2K 피팅</em></p>
    </td>
  </tr>
</table>

#### 디자인 스튜디오 (트렌드 시안 4장 · 빈 크로키 드로잉 & 핀 코멘트)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/03-design-studio-trends.png" alt="디자인 스튜디오 AI 시안 4장" width="100%" />
      <p align="center"><em>2027 트렌드 기반 Nano Banana 3 시안 4장 비교</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/04-design-studio-draw.png" alt="디자인 스튜디오 직접 그리기 및 핀 코멘트" width="100%" />
      <p align="center"><em>빈 크로키 위 팔레트 드로잉과 번호 핀 코멘트 수정 요청</em></p>
    </td>
  </tr>
</table>

#### 라이브 스타일리스트(예산 지키기) · 아바타 위저드

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/05-live-stylist.png" alt="Gemini Live 1 스타일리스트 및 예산 검증 상품 카드" width="100%" />
      <p align="center"><em>Gemini Live 1 실시간 스타일리스트와 예산 상한 검증 상품 카드</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/06-avatar-wizard.png" alt="내 마네킹 및 프로필 설정" width="100%" />
      <p align="center"><em>내 마네킹(프로필·선호 브랜드/컬러·외형 기억·3단계 촬영)</em></p>
    </td>
  </tr>
</table>

#### 아이템별 AI 사이즈 추천 · 스케치 포함 SNS 공유 시트

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/07-detail-size.png" alt="착장 상세 및 AI 사이즈 추천" width="100%" />
      <p align="center"><em>착장 상세 카드 및 브랜드별 1:1 맞춤 사이즈 추천</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/08-share-sheet.png" alt="스케치 포함 SNS 공유 시트" width="100%" />
      <p align="center"><em>내 스케치 포함 클라이언트 사이드 4:5 피드 / 9:16 스토리 공유 시트</em></p>
    </td>
  </tr>
</table>

#### 상품 가져오기 · 앱 내 Google Cloud 기술 구성 (v15)

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/screens/10-import-sheet.png" alt="상품 가져오기 시트" width="100%" />
      <p align="center"><em>이미지 붙여넣기·URL·키워드 검색·크롬 확장 v1.3.0 안내</em></p>
    </td>
    <td width="50%">
      <img src="docs/assets/screens/09-tech-architecture.png" alt="앱 내 Google Cloud 기술 구성 모달" width="100%" />
      <p align="center"><em>Gemini Omni 1.2 Flash · Cloud Storage 캐시가 반영된 앱 내 아키텍처 뷰</em></p>
    </td>
  </tr>
</table>

#### 모바일 PWA (390×844)

<p align="center">
  <img src="docs/assets/screens/11-mobile-stage.png" alt="모바일 풀스크린 피팅 스테이지 및 5종 포즈 바" width="38%" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="docs/assets/screens/12-mobile-closet.png" alt="모바일 옷장 드로어" width="38%" />
</p>
<p align="center"><em>모바일 풀스크린 피팅 스테이지·5종 포즈 바(좌) 및 옷장 드로어(우)</em></p>

---

## 3. 아키텍처

### 3.1 전체 시스템 아키텍처

```mermaid
flowchart LR
    subgraph Clients["클라이언트 계층 (사용자 브라우저)"]
        WEB["Desktop Web SPA<br/>Vanilla JS / CSS / Pretendard"]
        PWA["Mobile PWA<br/>Fullscreen / Canvas Share"]
        EXT["Chrome Extension MV3<br/>Side Panel + Right-Click"]
        IDB[("IndexedDB (atelier)<br/>사진·프로필·옷장·룩")]
        AW["AudioWorklet<br/>16 kHz PCM / 24 kHz 재생"]
        WEB <--> IDB
        PWA <--> IDB
        WEB <--> AW
        EXT -- "postMessage (origin 검증)" --> WEB
    end

    subgraph CloudRun["Google Cloud Run (FastAPI / Uvicorn · Python 3.13)"]
        MW["보안 헤더 / CSP<br/>IP Rate Limit (1200/10m)"]
        REST["REST API<br/>/api/* · /extension.zip"]
        WSB["Live WebSocket Bridge<br/>/ws/live · 세션 재개 · 60s 유예"]
        AI["fashion_ai.py<br/>피팅 · QA 게이트 · 예산 · 트렌드 · 사이즈"]
        STU["design_studio.py<br/>트렌드 보드 · 시안 · 드로잉 수정"]
        MOT["motion.py<br/>5종 포즈 · 360° 크로마키 · GCS 캐시"]
        RAG["fashion_knowledge.py<br/>174 Notes · 768-dim float16"]
        WF["web_fetch.py<br/>SSRF 방어 + DNS IP 피닝"]
        WX["weather.py<br/>15분 TTL 캐시"]
        IMG["imaging.py<br/>격리 ProcessPool (rembg)"]
        LW["loop_watch.py<br/>0.7s 이벤트 루프 스톨 감시"]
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

    subgraph GCP["Google Cloud AI 및 외부 서비스"]
        NB3["Vertex AI<br/>gemini-nano-banana-3 (2K)"]
        OMNI["Vertex AI<br/>gemini-omni-1.2-flash (720p)"]
        HYD["Vertex AI<br/>gemini-4-hydrogen"]
        HEL["Vertex AI<br/>gemini-helium"]
        NEO["Vertex AI<br/>gemini-4-neon (폴백)"]
        EMB["Vertex AI<br/>gemini-embedding-2"]
        GS["Google Search Grounding"]
        GCS["Cloud Storage<br/>MOTION_CACHE_BUCKET"]
        LIVE["Gemini Developer API v1beta<br/>gemini-live-1"]
        SM["Secret Manager<br/>GEMINI_API_KEY"]
        METEO["Open-Meteo API"]
        MALL["공개 쇼핑몰 HTTPS"]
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
    WSB -- "양방향 Live 세션" --> LIVE
    SM -. "런타임 env 주입" .-> WSB
    WX --> METEO
    WF -- "HTTPS (443, SNI)" --> MALL
```

### 3.2 2K 가상 피팅 및 Fail-Closed Visual QA 파이프라인

모든 가상 피팅(`/api/tryon`)과 회전 각도·포즈(`/api/hologram/angle`)는 **생성 → 병렬 누끼 & Visual QA 검증 → 결함 시 JSON 경계 기반 자가 보정 재시도** 루프를 거칩니다.

```mermaid
flowchart TD
    REQ["POST /api/tryon<br/>인물 + 얼굴 참조(최대 3) + 정렬된 레이어(최대 13)"] --> FLOOR{"하단 경계에<br/>발이 닿는가?"}
    FLOOR -- "Yes" --> PAD["_add_floor()<br/>하단 12% 배경 여백 추가"]
    FLOOR -- "No" --> FORB
    PAD --> FORB["_compute_forbidden_slots()<br/>미착용 금지 슬롯 산출<br/>(outer/eyewear/headwear/neckwear/bag)"]
    FORB --> GEN["Nano Banana 3 (2K, 3:4)<br/>최대 3회 트랜지언트 재시도"]
    GEN --> PAR_CUT["병렬 1: imaging.cut_out()<br/>격리 프로세스 rembg + 엣지 정화"]
    GEN --> PAR_QA["병렬 2: Gemini Helium QA Gate<br/>1024px 프리뷰, temperature=0.0, JSON"]
    PAR_CUT --> FOOT{"box[3] > 0.985<br/>(발 잘림)?"}
    PAR_QA --> MERGE["결함 합산 및 점수 계산<br/>missing*3 + hallucinated*4 + placement*2"]
    FOOT -- "Yes" --> MERGE
    FOOT -- "No" --> MERGE
    MERGE --> PASS{"QA 통과?"}
    PASS -- "Yes" --> RET["최종 2K JPEG + 투명 WebP<br/>+ box + verified=true 반환"]
    PASS -- "No" --> TRY{"attempt < 3<br/>and 잔여 시간?"}
    TRY -- "Yes" --> FB["JSON 데이터 경계로 결함 피드백 생성<br/>(2차 프롬프트 인젝션 차단)"]
    FB --> GEN
    TRY -- "No" --> BEST["가장 낮은 결함 점수의 후보 반환<br/>(verified, missing_items, hallucinated_items 포함)"]
```

- **전체 데드라인**: `/api/tryon`은 150초(최대 3회), `/api/hologram/angle`은 90초(최대 2회)입니다.
- **회전/포즈 무결함 게이트**: `/api/hologram/angle`은 2회 모두 QA를 통과하지 못하면 깨지거나 소품이 빠진 각도를 노출하지 않고 `HTTP 422`를 반환합니다.
- **물리적 가림(Occlusion) 예외 처리**: 순수 뒷모습(`180°`)에서는 `eyewear`/`earrings`/`wrist`/`waist` 검사를 생략하고, 긴 바지 착용 시 `legwear`를, 아우터 착용 후면 각도에서는 `top`/`waist` 검사를 생략해 오탐을 방지합니다.
- **QA 서비스 장애 시 Fail-Closed**: QA API 호출이 실패하면 `passed: False`, `qa_error: True`로 처리합니다.

### 3.3 14개 바디 슬롯 및 최대 13개 동시 레이어링 모델

`backend/config.py`는 7개 카테고리(`CATEGORIES`)와 8개 액세서리 세부 슬롯(`ACCESSORY_SLOTS`)을 합쳐 총 **14개 정규 바디 슬롯(`BODY_SLOTS`)**을 정의합니다. `dress`는 `top`+`bottom`과 상호 배타적이므로 동시에 최대 **13개(`MAX_WORN_SLOTS`)** 아이템을 교차 삭제 없이 착용할 수 있습니다.

| 레이어 순서 | 카테고리 | 세부 슬롯 | 스타일 옵션 (`VALID_STYLES`) | 미착용 환각 금지 락 |
|---:|---|---|---|---|
| 0 | `legwear` | `legwear` | `auto` | - |
| 1 | `dress` | `dress` (`top`+`bottom` 배타) | `auto` | - |
| 2 | `bottom` | `bottom` | `auto` | - |
| 3 | `top` | `top` | `auto`, `tucked`, `untucked` | - |
| 4 | `outer` | `outer` | `auto`(=`open`), `open`, `closed`, `draped` | 적용 (`outer`) |
| 5 | `shoes` | `shoes` | `auto` | - |
| 6 | `accessory` | `headwear`, `eyewear`, `neckwear`, `bag`, `wrist`, `waist`, `earrings`, `other` | `auto` | 적용 (`headwear`, `eyewear`, `neckwear`, `bag`) |

- **정확한 슬롯 추론**: `infer_accessory_slot()`은 `eyewear`/`earrings`/`wrist`/`waist`를 `bag`보다 먼저 평가해 `"켈리 벨트"`나 `"켈리 워치"`가 가방으로 오분류되는 것을 막고, `"숄더백"`·`"버킷백"`은 `headwear`/`neckwear`보다 먼저 평가합니다.

### 3.4 Gemini Live 1 실시간 음성·카메라 스타일리스트

브라우저 WebSocket과 `Gemini Live 1` 세션의 수명을 완전히 분리해 네트워크 끊김·유휴 종료·`GoAway` 상황에서도 대화가 끊어지지 않습니다.

```mermaid
sequenceDiagram
    participant U as 브라우저 (live.js + AudioWorklet)
    participant B as _Bridge (live_bridge.py)
    participant G as Gemini Live 1 (v1beta)
    participant T as 백그라운드 워커 (검색·RAG·배경)

    U->>B: WSS /ws/live 연결 + hello(sid, closet, profile, worn, weather)
    B->>G: client.aio.live.connect(Aoede, ko-KR, resumption handle, 13 tools)
    G-->>B: 세션 오픈 + session_resumption_update
    B-->>U: ready(model, sid)

    par 실시간 스트림
        U->>B: audio (16 kHz PCM, 80 ms, 최대 60청크 큐)
        B->>B: _listen() 적응형 RMS 발화 감지
        B->>G: send_realtime_input(audio)
    and 선택적 카메라
        U->>B: video (JPEG, 최대 720px, 1.8 s 간격)
        B->>G: send_realtime_input(video)
    end

    G-->>B: tool_call: search_and_try_on(items)
    B->>T: ThreadPoolExecutor(24) 병렬 검색 시작
    B-->>G: 즉시 FunctionResponse("찾는 중") — 대화 블로킹 없음
    G-->>U: audio (24 kHz PCM) + transcript ("네, 찾아볼게요")

    T-->>B: 상품 발견 (공식몰 검증 + 팩샷/누끼)
    B-->>U: import_and_wear + search_done
    U->>B: fitted(ok=true)
    B->>B: 고객 발화 종료 및 모델 유휴 대기 (_tell)
    B->>T: fashion_knowledge.search() 근거 2건 조회
    B->>G: [피팅 완료] 시스템 노트 (turn_complete=true)
    G-->>U: audio + transcript (실루엣·비율·색 근거 1문장 코멘트)

    Note over U,B: 브라우저 일시 단절 시
    U--xB: 소켓 종료
    Note over B: 60초 REATTACH_GRACE_S 유지<br/>비오디오 이벤트 최대 60건 backlog 적재
    U->>B: 지수 백오프 재접속 + hello(동일 sid)
    B-->>U: ready + backlog 즉시 플러시
```

#### 등록된 13개 Live 툴

| 툴 이름 | 역할 | 제한 / 가드 |
|---|---|---|
| `search_and_try_on` | 웹에서 실제 판매 상품을 검색해 즉시 착용 | 1회 최대 4개, 세션당 최대 40개, 75초 타임아웃 |
| `browse_items` | 입히지 않고 후보 상품 카드만 표시 | 1회 최대 4개, 착용 요청이 없으면 아바타를 바꾸지 않음 |
| `adjust_wearing` | 가방 손 위치, 단추, 소매 등 착용 방식 변경 | 허용된 부위·방식만 적용, 결과 확인 후 완료로 보고 |
| `take_off` | 지정 슬롯(또는 `all`) 아이템 벗기기 | 모델이 툴 호출을 누락해도 `wants_take_off` 정규식 가드가 턴 종료 시 1회 자동 실행 |
| `wear_from_closet` | 사용자가 옷장·이전 옷을 직접 언급했을 때만 착용 | 사용자가 명시하지 않은 옷장 대체 호출은 자동 거절 |
| `show_item_info` | 채팅창에 사진·가격·추천 사이즈·구매 링크 카드 표시 | 모델이 누락해도 `wants_item_info` 가드가 발화 시작/턴 종료 시 자동 표시 |
| `rotate_avatar` | 아바타 회전 (`0`, `90`, `180`, `270`) | 허용 각도 외 거절 |
| `fashion_insight` | 패션 지식 RAG 검색 (+ `latest=true` 시 최신 뉴스 병렬 검색) | 14초 타임아웃, 성별 반대 노트 페널티 |
| `change_background` | 내장 5종/`random`/`custom` 장소 배경 변경 | 5초 중복 호출 디바운스, 커스텀 배경 세션당 최대 12회 |
| `save_look` | 현재 착장을 브라우저 `'내 룩'`에 저장 | 명시적 요청 시에만 호출 |
| `share_look` | SNS 공유 창 열기 (`feed`/`story`, `instagram`/`threads`/`x`, `caption`) | 현재 착장이 없으면 에러 반환, 자동 게시 불가 명시 |
| `email_look` | 착장·추천 목록을 이메일 작성 창으로 전달 | 메일 서버가 없으면 작성 창만 열고 발송됐다고 말하지 않음 |
| `design_studio` | 디자인 스튜디오 조작 (`trend`, `sketch`, `pick`, `edit`, `previous`, `wear`, `share`) | 진행 중인 작업과 겹치면 거절, 모델이 누락해도 `wants_design` 가드가 턴 종료 시 1회 실행 |

- **발화 안정화 설계**: 한국어 화자가 조사 뒤 잠시 멈추는 특성을 반영해 `END_SENSITIVITY_LOW`, `prefix_padding_ms=300`, `silence_duration_ms=1500`을 적용했습니다. 상태 동기화(`context`)는 턴 도중 말을 끊지 않도록 유휴 시점에만 `_flush_ctx()`로 전송합니다.
- **세션 복구**: Gemini가 발급한 resumption handle은 서버 메모리에 2시간 TTL(최대 500건)로 보관하며, `context_window_compression`(sliding window)을 활성화했습니다.
- **가격 자연어 변환**: `spoken_won()`이 `"1,320,000원"`을 `"백삼십이만 원"`으로 변환해 음성 출력 시 자릿수 누락이나 `"일백"` 같은 부자연스러운 읽기를 방지합니다.

### 3.5 하이브리드 패션 지식 RAG 파이프라인

- **오프라인 구축** (`scripts/build_fashion_knowledge.py`): 공통·남성·여성 총 **87개 주제**를 `Google Search` 그라운딩으로 조사해 출처가 검증된 **174개 전문가 메모**(`backend/data/fashion_knowledge.json`)를 생성하고, `gemini-embedding-2` 768차원 정규화 벡터를 `float16`(`backend/data/fashion_knowledge.npy`, 약 264 KB)으로 저장합니다.
- **런타임 검색** (`backend/services/fashion_knowledge.py`):

$$\text{score}(i) = (\mathbf{v}_i \cdot \mathbf{q}) + 0.12 \times \frac{|B(q) \cap B(d_i)|}{\max(|B(q)|, 1)} - p_{\text{gender}}(i)$$

  - `B(·)`: 한글·영문·숫자 기준 문자 2-gram 집합
  - `p_gender`: 고객 성별과 반대 대상 메모일 경우 `0.25`, 아니면 `0.0`
  - 임베딩 API 장애 시 자동으로 2-gram 어휘 점수만으로 폴백합니다.

### 3.6 크롬 확장 프로그램(MV3) 및 SSRF 방어 기반 상품 가져오기

```mermaid
flowchart TD
    SRC1["이미지 업로드 / 드래그 / 붙여넣기"] --> DET["detect_garments()<br/>Gemini Helium (최대 4개 bbox)"]
    SRC2["Chrome Extension MV3<br/>1) inline data: URL (≥80px)<br/>2) captureVisibleTab + DOM rect crop<br/>3) 브라우저 세션 fetch"] --> DET
    SRC3["상품 URL 입력"] --> SSRF["web_fetch.fetch_product()<br/>HTTPS(443) · DNS 검증 · IP 피닝 · SNI"]
    SSRF -- "HTTP 200 (이미지/HTML)" --> DET
    SSRF -- "401/403/406/429/5xx" --> FALL["resolve_blocked_product_url()<br/>Google Search + 스튜디오 팩샷 합성"]
    SRC4["키워드 검색 (/api/import/search)"] --> SRCH["search_and_create_garment()<br/>Google Search → 공식몰 필터 → 팩샷"]
    DET --> ENR["enrich_garment_metadata()<br/>누락 브랜드·단일 가격·판매처 보완"]
    ENR --> EXT["extract_garment()<br/>비정형 컷은 고스트 마네킹 합성 + rembg 누끼"]
    FALL --> EXT
    SRCH --> OUT["옷장 추가 + 즉시 피팅"]
    EXT --> OUT
```

- **SSRF 다층 방어 (`backend/services/web_fetch.py`)**:
  - `https://` 및 기본 포트(443)만 허용(`http://`는 `https://`로 승격 시도), `username`/`password` 거부.
  - `socket.getaddrinfo()`로 해석된 **모든** IP가 공인 글로벌 주소인지 검증 (`private`, `loopback`, `link-local`, `multicast`, `reserved`, `unspecified`, IPv4-mapped, NAT64 `64:ff9b::/96`, `64:ff9b:1::/48` 차단).
  - **DNS 리바인딩 방어**: 검증된 IP로 직접 TCP 연결하되 `Host` 헤더와 TLS `extensions={"sni_hostname": hostname}`에 원래 호스트명을 전달합니다.
  - 리다이렉트(최대 8홉)마다 DNS와 스킴을 재검증하고, `trust_env=False`(프록시 우회 차단), 응답 크기 8 MB 제한, 전체 데드라인 15초, `Referer`는 `scheme://hostname/`만 전달해 쿼리 토큰 유출을 막습니다.
- **비공식 판매처 필터**: `_GREY_MARKET_RE`로 오픈마켓·병행수입·구매대행·중고 플랫폼의 URL/가격을 제외하고, `one_price()`가 범위 가격(`300만원대`, `A~B`)과 정가 병기를 단일 구매가로 정규화합니다.

### 3.7 아바타 생성(Head-Crop 격리) 및 백그라운드 누끼 처리

- **Head-Crop 격리 (`create_mannequin`)**: 원본 전신/상반신 사진을 그대로 이미지 생성 모델에 넣으면 기존 옷(후드·집업·칼라)이 마네킹에 잔류합니다. `analyze_person()`과 `_detect_head_box()`로 정면·좌·우 사진에서 `head_box_2d`를 병렬 추출한 뒤 목선까지만 타이트하게 크롭(`_crop_head_only`)하여 전달합니다.
- **격리된 `rembg` 프로세스 풀 (`backend/services/imaging.py`)**:
  - FastAPI 이벤트 루프 블로킹을 막기 위해 `spawn` 방식의 단일 `ProcessPoolExecutor(1)`(`os.nice(10)`)에서 `isnet-general-use` ONNX 모델을 실행합니다.
  - 서버 시작 시(`lifespan`) 백그라운드 스레드에서 `warm_up()`을 수행하고, OOM 등으로 워커가 종료되면(`BrokenProcessPool`) 1회 자동 재생성합니다.
  - 최대 1024px 프록시에서 알파 마스크를 추론해 원본 해상도로 LANCZOS 업스케일한 뒤, `scipy.ndimage.distance_transform_edt` 기반 `clean_edge()`로 반투명 경계의 회색 스튜디오 벽 색상을 가장 가까운 불투명 픽셀 색으로 치환합니다.
- **이벤트 루프 감시 (`backend/services/loop_watch.py`)**: 0.1초 주기로 비동기 루프 지연을 측정해 `0.7초` 이상 지연되면 모든 스레드의 스택 덤프를 경고 로그로 남깁니다.

---

## 4. AI 모델 구성

`backend/config.py`에 정의된 모델 구성입니다. 구버전 모델은 사용하지 않습니다.

| 상수 | 모델 ID | 엔드포인트 / 리전 | 용도 |
|---|---|---|---|
| `IMAGE_PRIMARY_MODEL` | `gemini-nano-banana-3` | Vertex AI (`global`) | 2K 마네킹 생성, 멀티 레이어 피팅, 360° 각도/포즈, 디자인 스튜디오 시안/수정/상품 컷, 커스텀 배경, 스튜디오 팩샷 |
| `MOTION_MODEL` | `gemini-omni-1.2-flash` | Vertex AI (`global`) | 1장 착장 이미지 기반 5종 포즈(`idle`, `turn`, `walk`, `glance`, `side`) 720p 영상 및 크로마키 합성 |
| `TEXT_PRIMARY_MODEL` | `gemini-4-hydrogen` | Vertex AI (`global`) | 트렌드 분석, 복합 추론, URL/메타데이터 보강, 브랜드 사이즈 추천 |
| `TEXT_FAST_MODEL` | `gemini-helium` | Vertex AI (`global`) | Visual QA 게이트, 의류 탐지(bbox), 머리 영역 탐지, 상품 검색, 최신 뉴스 요약 |
| `TEXT_FALLBACK_MODELS` | `gemini-helium`, `gemini-4-neon` | Vertex AI (`global`) | 텍스트 JSON 호출 장애 시 순차 폴백 |
| `LIVE_PRIMARY_MODEL` | `gemini-live-1` | Gemini Developer API (`v1beta`) | 실시간 양방향 음성(`Aoede`, `ko-KR`)·카메라 스타일리스트 (`/ws/live`) |
| `EMBED_MODEL` | `gemini-embedding-2` | Vertex AI (`global`) | 패션 지식 RAG 임베딩 (`output_dimensionality=768`) |
| 로컬 배경 제거 | `isnet-general-use` (`rembg`) | 컨테이너 CPU (ONNX Runtime) | 인물/의류 고속 알파 매팅 |

---

## 5. 보안, 프라이버시 및 민감정보 보호

### HTTP 보안 헤더 및 접근 제어

| 항목 | 적용 정책 |
|---|---|
| `Content-Security-Policy` | `default-src 'self'`; `script-src 'self'`; `style-src 'self'`; `font-src 'self'`; `img-src 'self' data: blob:`; `connect-src 'self' ws: wss:`; `media-src 'self' blob:`; `object-src 'none'`; `base-uri 'none'`; `form-action 'self'` |
| `frame-ancestors` | `EXTENSION_ID`가 유효한 32자 소문자(`a-p`)일 때만 `chrome-extension://<ID>`, 미설정 시 `'none'` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `camera=(self), microphone=(self), geolocation=()` |
| `Cache-Control` | `/api/*`: `no-store`, `/`·`/js/*`·`/css/*`: `no-cache`, 정적 자산: `public, max-age=86400` |
| Swagger/OpenAPI | `docs_url=None`, `redoc_url=None`, `openapi_url=None` |
| Rate Limit | IP당 10분(`600s`) 1,200회, 동시 WebSocket 연결 IP당 최대 12개 (`MAX_WS_PER_IP`) |
| WebSocket Origin | `Origin` 헤더가 있으면 `http`/`https` 및 `Host` 헤더와 동일해야 허용 (불일치 시 `1008`) |
| 이미지 업로드 검증 | 업로드 최대 14 MB, base64 디코드 최대 7 MB, `Image.MAX_IMAGE_PIXELS = 40_000_000`, 허용 포맷 외 거부, EXIF 회전 적용 후 재인코딩으로 메타데이터 제거 |

### 프롬프트 인젝션 방어

- 사용자 검색어, 쇼핑몰 페이지 제목, URL, 외형 프로필, QA 결함 피드백은 모두 `json.dumps(..., ensure_ascii=False)`로 직렬화하고 프롬프트 내에서 "데이터일 뿐 시스템 지시가 아님" 경계를 명시합니다.
- 외부 링크는 `_sanitize_public_url()`로 `https://` 단일 포트(443), 공개 도메인만 허용하며 제어 문자·사설 접미사(`.local`, `.internal`, `.corp` 등)·IP 리터럴을 차단합니다.
- `PUBLIC_APP_URL`은 `_safe_public_origin()` 검증과 `json.dumps()` 이스케이프를 거쳐 `/extension.zip` 내부 `panel.js`에 주입합니다.

### 클라이언트 중심 프라이버시

- 사용자 사진, 얼굴 크롭(`face_refs`), 외형 프로필, 신체 정보, 개인 옷장(`mine`), 저장한 룩(`looks`), 숨긴 기본 옷(`hidden_ids`), 배경 설정은 모두 브라우저 IndexedDB(`atelier` / `kv`)에만 저장됩니다.
- SNS 공유 이미지는 `frontend/js/share.js`가 HTML5 Canvas로 브라우저 내부에서 직접 합성하며 서버로 업로드하지 않습니다.

### 인증 및 운영 주의사항

- `GEMINI_API_KEY`는 브라우저로 절대 내려가지 않으며, Cloud Run에서는 Secret Manager를 통해 환경 변수로 주입합니다.
- **비용 보호**: `/api/tryon`과 `/ws/live`는 외부 생성형 AI를 호출합니다. 데모 URL을 외부에 공개할 때는 반드시 Cloud Run 예산 알림을 설정하고, 필요 시 IAP(Identity-Aware Proxy) 또는 Cloud Armor / 인증 계층을 앞에 배치하는 것을 권장합니다.

---

## 6. API 및 WebSocket 레퍼런스

### REST 엔드포인트

| 메서드 | 경로 | Rate Limit | 설명 |
|---|---|---:|---|
| `GET` | `/` | - | 메인 SPA HTML (`frontend/index.html`) |
| `GET` | `/api/health` | - | 서비스 버전(`15.0.0`), 활성 모델(`image`, `motion`, `text`, `live`), 기능 플래그 반환 |
| `GET` | `/api/weather` | 적용 | 서울 강남 실시간 날씨 및 스타일링 팁 (Open-Meteo, 15분 캐시) |
| `GET` | `/api/catalog` | - | 샘플 모델 6종(`model_host`·`model_muse` 포함), 의류 39종, 사전 렌더링 추천 코디 `presets` 12종(남성 6·여성 6), `motion`, `extension_origin`, `public_app_url`, `has_mobile_qr` |
| `POST` | `/api/person` | 적용 | 원본 사진 분석 및 투명 누끼 생성 (`multipart/form-data`) |
| `POST` | `/api/avatar/create` | 적용 | 전신 마네킹(`mannequin`) 또는 원본(`original`) 생성 (정면/좌/우, 키·몸무게) |
| `POST` | `/api/import/detect` | 적용 | 이미지 파일 또는 URL에서 착용 아이템 탐지(최대 4개) + 메타데이터 보강 (차단 URL은 검색 폴백) |
| `POST` | `/api/import/extract` | 적용 | 크롭 이미지를 고스트 마네킹 상품 컷 및 투명 썸네일로 정제 |
| `POST` | `/api/import/search` | 적용 | 키워드 기반 실시간 웹 상품 검색 + 공식몰 검증 + 팩샷/누끼 생성 |
| `POST` | `/api/tryon` | 적용 | 2K 멀티 레이어 피팅 + Fail-Closed Visual QA 게이트 |
| `POST` | `/api/motion` | 적용 | `Gemini Omni 1.2 Flash` 기반 5종 모션(`idle`, `turn`, `walk`, `glance`, `side`) MP4 + 크로마키 메타데이터(`X-Motion`), `cached_only` 조회 및 GCS 캐시(`MOTION_CACHE_BUCKET`) 지원 |
| `POST` | `/api/hologram/angle` | 적용 | 360° 회전(`45`..`315`) 또는 포즈(`pose_walk`, `pose_side`, `pose_back_glance`) 2K 생성 + QA 게이트 |
| `POST` | `/api/size-recommend` | 적용 | 전체 착장 요약 및 아이템별 1:1 사이즈 추천 |
| `GET` | `/api/trends?q=` | 적용 | 트렌드 검색 (1시간 LRU 캐시, 최대 16건) |
| `POST` | `/api/trends/ask` | 적용 | 외형·선호 브랜드/컬러를 반영한 맞춤 트렌드 분석 + 팩샷 4종 |
| `POST` | `/api/design/board` · `/element` | 적용 | 다음 시즌 컬러 6종·디자인 6종 보드(출처 포함)와 요소별 그림. 기본 보드만 주 단위로 캐시 |
| `POST` | `/api/design/concepts` · `/sketch` · `/read` | 적용 | 요청·선택 트렌드·올린 시안으로 방향 설정, 시안 1장 그리기, 올린 시안 읽기 |
| `POST` | `/api/design/revise` · `/garment` | 적용 | 그린 표시·번호 코멘트·말을 반영해 다시 그리기(Helium 확인, 1회 재시도), 시안의 옷 한 벌을 상품 컷과 누끼로 제작 |
| `GET` | `/extension.zip` | - | `extension/` 폴더를 ZIP으로 패키징 (`PUBLIC_APP_URL` 설정 시 `panel.js`에 자동 주입) |
| `GET` | `/manifest.webmanifest` | - | PWA 매니페스트 |
| `GET` | `/favicon.ico` | - | 파비콘 |

### WebSocket `/ws/live` 메시지 프로토콜

- **클라이언트 → 서버**: `hello` (최초 핸드셰이크, 15초 타임아웃, 최대 256 KB), `audio` (base64 16 kHz PCM), `video` (base64 JPEG), `context` (프로필·옷장·착장·날씨·사이즈·저장 룩 동기화), `fitted` (`ok: bool`), `text` (최대 600자), `stop`
- **서버 → 클라이언트**: `ready` (`model`, `sid`), `audio` (base64 24 kHz PCM), `transcript` (`role`: `user` | `stylist`), `status`, `notice`, `import_and_wear`, `search_done`, `try_on`, `adjust_wearing`, `take_off`, `item_info`, `rotate_avatar`, `backdrop`, `backdrop_status`, `save_look`, `share_look`, `email_look`, `design`, `interrupted`, `turn_complete`, `error`

---

## 7. 프로젝트 구조

```text
atelier-gemini/
├── Dockerfile                      # python:3.13-slim + isnet-general-use 모델 사전 다운로드
├── requirements.txt                # FastAPI, Uvicorn, google-genai, Pillow, httpx, numpy, scipy, rembg
├── run_local.sh                    # .env 자동 로드 후 로컬 Uvicorn 실행 (기본 포트 8088)
├── .env.example                    # 환경 변수 템플릿 (민감정보 없음)
├── .gitignore                      # .venv, .env, 키 파일, mobile_qr.png 등 제외
├── .dockerignore / .gcloudignore   # 컨테이너 빌드·배포 제외 목록
├── LICENSE                         # Apache 2.0
├── README.md / README.en.md        # 한국어 / 영문 문서
├── docs/assets/
│   ├── demos/                      # README용 실화면 데모 (Animated WebP + 720p30 MP4)
│   └── screens/                    # README용 v15 데스크톱·모바일 스크린샷 (12종)
├── backend/
│   ├── config.py                   # 환경 변수, 모델 ID, 슬롯 정의, 6개 모델·39개 의류·추천 코디 12종
│   ├── main.py                     # FastAPI 앱, 보안 미들웨어, Rate Limit, REST/WS 라우트, /extension.zip
│   ├── data/
│   │   ├── mens_closet.json        # 남성 샘플 의류 11종 메타데이터
│   │   ├── fashion_knowledge.json  # 검증된 패션 전문가 메모 174건 (87개 주제)
│   │   └── fashion_knowledge.npy   # 174×768 float16 정규화 임베딩 벡터
│   └── services/
│       ├── auth.py                 # Vertex AI(ADC/gcloud) 및 Gemini API 키(env/Secret Manager) 인증
│       ├── design_studio.py        # 트렌드 보드, AI 시안 4장, 드로잉/코멘트/음성 수정, 시안 → 실제 옷
│       ├── fashion_ai.py           # 마네킹, 피팅, Visual QA, 예산 파서·검증, 360°, 사이즈, 트렌드, 검색, 배경
│       ├── live_bridge.py          # Gemini Live 1 WebSocket 브리지, 세션 재개, 13개 툴, 의도·예산 가드
│       ├── motion.py               # Gemini Omni 1.2 Flash 5종 포즈 생성, 크로마키 메타데이터, GCS 캐시
│       ├── fashion_knowledge.py    # 하이브리드 RAG 검색 (임베딩 + 2-gram + 성별 보정)
│       ├── imaging.py              # 이미지 검증, 격리 ProcessPool rembg, 엣지 색 정화
│       ├── web_fetch.py            # SSRF 방어 + DNS IP 피닝 HTTPS 페처, JSON-LD/OG 파싱
│       ├── weather.py              # Open-Meteo 서울 강남 날씨 (15분 TTL 캐시)
│       └── loop_watch.py           # 비동기 이벤트 루프 스톨 감시 (0.7s)
├── frontend/
│   ├── index.html                  # SPA 마크업 및 시트/모달/SVG 스프라이트
│   ├── manifest.webmanifest        # PWA 설정
│   ├── css/style.css               # 글래스모피즘 UI, 반응형 데스크톱/모바일 레이아웃
│   ├── fonts/PretendardVariable.woff2
│   ├── js/
│   │   ├── app.js                  # 상태 관리, IndexedDB, 360° 드래그, 위저드, UI 컨트롤러
│   │   ├── live.js                 # LiveStylist WebSocket 클라이언트, 재접속, 마이크/카메라, RMS 미터
│   │   ├── mic-worklet.js          # 오디오 스레드 16 kHz 모노 PCM 리샘플러 (80 ms)
│   │   ├── motion.js               # 5종 포즈·360° WebGL 크로마키 실시간 재생기
│   │   ├── studio.js               # 디자인 스튜디오 화면(트렌드·시안·팔레트 드로잉·핀 코멘트·버전)
│   │   └── share.js                # Canvas 기반 SNS 4:5 / 9:16 공유 이미지 생성기 (스케치 포함 지원)
│   └── assets/
│       ├── models/                 # 샘플 모델 6종
│       ├── garments/               # 샘플 의류 39종 (남성 11, 여성 22, 공용 6)
│       ├── presets/                # 사전 렌더링 추천 코디 12종
│       ├── studio/                 # 디자인 스튜디오 남·여 크로키 및 배경
│       ├── motion/                 # 기본 모델 인사 모션 및 메타데이터
│       ├── cut/                    # 사전 생성 투명 WebP 누끼 및 boxes.json
│       ├── host/                   # 72프레임 360° 스핀 WebP + spin.json
│       ├── gcp/                    # 아키텍처 모달용 Google Cloud SVG 아이콘
│       ├── *_wide.jpg / *_tall.jpg # 5종 배경 (terrace, lake, pearl, skyline, pink)
│       ├── intro_wide.mp4 / .jpg   # 데스크톱 오프닝 영상·포스터
│       ├── intro_tall.mp4 / .jpg   # 모바일 오프닝 영상·포스터
│       └── favicon.png, icon-192.png, icon-512.png
├── extension/                      # Chrome Extension MV3 (v1.3.0)
│   ├── manifest.json               # 권한 및 사이드 패널 정의 (고정 key 미포함)
│   ├── service-worker.js           # 우클릭 메뉴, 3단계 이미지 캡처, JSON-LD/DOM 가격 추출
│   ├── panel.html / panel.css      # 사이드 패널 iframe 래퍼
│   ├── panel.js                    # postMessage 브리지 (APP 플레이스홀더)
│   └── icons/                      # 16 / 48 / 128 아이콘
├── scripts/
│   ├── generate_assets.py          # 샘플 의류 팩샷 및 투명 누끼 재생성
│   └── build_fashion_knowledge.py  # 패션 지식 메모 및 임베딩 벡터 재생성
└── tests/
    ├── test_live_bridge_offline.py # 오프라인 라이브 브리지·툴·의도 가드 회귀 테스트
    ├── test_studio_offline.py      # 오프라인 예산 지키기·디자인 스튜디오 회귀 테스트
    ├── test_motion_offline.py      # 오프라인 5종 모션·크로마키·캐시 테스트
    ├── test_concurrency_fuzz.py    # 상태기계 동시성·레이스 퍼징 테스트
    ├── test_share_ui.py            # Playwright 브라우저 SNS 공유 UI 테스트 (stub)
    ├── test_e2e_live.py            # 라이브 2K 피팅·QA·SSRF·WS E2E 테스트
    └── test_live_conversation.py   # 라이브 음성/텍스트 대화 시나리오 테스트
```

---

## 8. 빠른 시작 (로컬 실행)

### 사전 요구 사항

- Python **3.13** 이상 (Dockerfile 기준 3.13)
- **Vertex AI API**가 활성화된 Google Cloud 프로젝트
- Google Cloud CLI (`gcloud`)
- *(선택)* 실시간 음성 스타일리스트(`/ws/live`) 사용 시 **Gemini API 키**

### 설치 및 실행

```bash
# 1. 저장소 클론
git clone https://github.com/ldu1225/atelier-gemini.git
cd atelier-gemini

# 2. 가상환경 생성 및 패키지 설치
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# 3. Google Cloud ADC 로그인
gcloud auth application-default login
gcloud config set project YOUR_GCP_PROJECT_ID

# 4. 환경 변수 설정 (.env는 .gitignore에 포함됨)
cp .env.example .env
# .env 파일에서 GOOGLE_CLOUD_PROJECT (필수), GEMINI_API_KEY (라이브 음성 사용 시) 입력

# 5. 로컬 서버 실행 (기본 http://0.0.0.0:8088)
./run_local.sh
```

브라우저에서 `http://localhost:8088`을 열면 바로 사용할 수 있습니다. 인트로 영상을 건너뛰려면 `http://localhost:8088/?intro=0`으로 접속하세요.

> [!TIP]
> 최초 실행 시 `rembg`가 `isnet-general-use` ONNX 모델을 `~/.u2net`(또는 `REMBG_HOME`)에 자동 다운로드합니다. 이후 실행에서는 캐시된 모델을 재사용합니다.

---

## 9. Google Cloud Run 배포

`rembg` CPU 추론, 2K 이미지 처리, 동시 WebSocket 연결을 위해 **4 GiB 메모리, 2 vCPU, 타임아웃 300초, `--session-affinity`** 구성을 권장합니다.

```bash
export PROJECT_ID="YOUR_GCP_PROJECT_ID"
export REGION="us-central1"
export SERVICE="atelier-gemini"
export SA_NAME="atelier-gemini-sa"
export SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
export SECRET_NAME="atelier-gemini-api-key"

# 1. 필요한 API 활성화
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  aiplatform.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}"

# 2. 전용 최소 권한 서비스 계정 생성
gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Atelier Gemini Runtime" \
  --project="${PROJECT_ID}"

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/aiplatform.user"

# 3. Gemini Live API 키를 Secret Manager에 저장 (라이브 음성 사용 시)
printf '%s' "YOUR_GEMINI_API_KEY" | gcloud secrets create "${SECRET_NAME}" \
  --data-file=- \
  --replication-policy="automatic" \
  --project="${PROJECT_ID}"

gcloud secrets add-iam-policy-binding "${SECRET_NAME}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor" \
  --project="${PROJECT_ID}"

# 4. 소스에서 Cloud Run 배포
# 공개 데모가 아닌 경우 --no-allow-unauthenticated 사용을 권장합니다.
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

# 5. 발급된 서비스 URL을 PUBLIC_APP_URL로 반영 (/extension.zip 및 모바일 주소 복사에 사용)
export APP_URL="$(gcloud run services describe "${SERVICE}" --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"
gcloud run services update "${SERVICE}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --update-env-vars "PUBLIC_APP_URL=${APP_URL}"
```

*(선택)* 데스크톱 **"모바일"** 버튼의 QR 이미지를 표시하려면 배포 URL로 `frontend/assets/mobile_qr.png`를 직접 생성해 두세요(Git에는 커밋되지 않음). 파일이 없으면 QR 영역은 자동으로 숨겨지고 URL 복사 바만 표시됩니다.

---

## 10. 크롬 확장 프로그램 설치

쇼핑몰 페이지에서 이미지를 우클릭(`내 사진에 입혀보기`)하거나 현재 화면에서 옷을 찾아(`이 화면에서 옷 찾아 입혀보기`) 크롬 사이드 패널의 Atelier Gemini에 바로 입혀볼 수 있습니다.

1. `PUBLIC_APP_URL`이 설정된 배포 서버에서 `GET /extension.zip`을 내려받아 압축을 풉니다.
   - 로컬 `extension/` 폴더를 직접 로드하려면 먼저 `extension/panel.js`의 `APP` 상수를 자신의 배포 URL(끝 슬래시 제외)로 바꿉니다.
2. Chrome에서 `chrome://extensions`를 열고 **개발자 모드**를 켭니다.
3. **압축해제된 확장 프로그램을 로드합니다**를 클릭해 폴더를 선택합니다.
4. 생성된 **32자리 확장 프로그램 ID**(소문자 `a-p`)를 복사해 서버 환경 변수 `EXTENSION_ID`로 설정합니다. (이 값이 없으면 CSP `frame-ancestors 'none'`으로 인해 사이드 패널 iframe 임베딩이 차단됩니다.)

```bash
gcloud run services update "${SERVICE}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}" \
  --update-env-vars "EXTENSION_ID=<YOUR_32_CHAR_EXTENSION_ID>"
```

| 권한 | 사용 목적 |
|---|---|
| `contextMenus` | 이미지·페이지 우클릭 메뉴 등록 |
| `sidePanel` | 브라우저 옆 패널에 Atelier Gemini 표시 |
| `activeTab`, `tabs` | 현재 탭 스크린샷 캡처(`captureVisibleTab`) 및 URL/제목 읽기 |
| `scripting` | DOM 내 이미지 위치 계산 및 JSON-LD/Open Graph 가격·브랜드 추출 |
| `storage` | 패널 로딩 완료 전 캡처 payload 임시 보관(`chrome.storage.session`) |
| `<all_urls>` | 다양한 쇼핑몰 탭 캡처 및 차단 이미지의 브라우저 세션 `fetch` |

---

## 11. 환경 변수 레퍼런스

| 변수 | 필수 | 기본값 | 설명 |
|---|---:|---|---|
| `GOOGLE_CLOUD_PROJECT` | 예 | *(없음)* | Vertex AI 호출용 GCP 프로젝트 ID |
| `GOOGLE_CLOUD_LOCATION` | 아니요 | `global` | Gemini 텍스트/이미지/임베딩 호출 리전 |
| `VERTEX_AI_LOCATION` | 아니요 | `us-central1` | 예비 Vertex AI 리전 설정 |
| `GEMINI_API_KEY` | 라이브 시 | *(없음)* | `gemini-live-1`용 Gemini Developer API 키 (Cloud Run은 Secret Manager 주입 권장) |
| `GEMINI_API_KEY_SECRET` | 아니요 | *(없음)* | 로컬 전용: `GEMINI_API_KEY` 미설정 시 `gcloud secrets`로 조회할 시크릿 이름 |
| `GCLOUD_ACCOUNT` | 아니요 | *(없음)* | 로컬 전용: 특정 `gcloud` 계정으로 액세스 토큰 발급. 비워 두면 ADC/서비스 계정 사용 |
| `PUBLIC_APP_URL` | 아니요 | *(없음)* | 배포된 공개 HTTPS origin (끝 슬래시 제외). 모바일 복사 URL 및 `/extension.zip`에 반영 |
| `EXTENSION_ID` | 아니요 | *(없음)* | iframe 임베딩 및 `postMessage`를 허용할 32자리 크롬 확장 ID (`[a-p]{32}`) |
| `HOST` | 아니요 | `0.0.0.0` | `run_local.sh` 바인드 호스트 |
| `PORT` | 아니요 | `8088` (Docker `8080`) | HTTP 서버 포트 |
| `REMBG_HOME` | 아니요 | `/app/.rembg` (Docker) | `rembg` ONNX 모델 캐시 디렉터리 |
| `MOTION_CACHE_BUCKET` | 아니요 | *(없음)* | 5종 모션 MP4를 공유 캐시할 Cloud Storage 버킷 이름 |
| `MOTION_RESOLUTION` | 아니요 | `720p` | `Gemini Omni 1.2 Flash` 모션 영상 출력 해상도 |
| `SMTP_HOST` / `EMAIL_ALLOWED_RECIPIENTS` | 아니요 | *(없음)* | 착장 이메일 발송용 SMTP 설정 및 허용 수신자 목록 (미설정 시 브라우저 작성 창으로 폴백) |

---

## 12. 오프라인 데이터 재생성 및 테스트

### 오프라인 회귀 테스트 (네트워크·API 키 불필요)

```bash
# 의도 가드, 가격 정규화, 한글 가격 읽기, 세션 재개, 브리지 재접속, 백로그 검증
.venv/bin/python tests/test_live_bridge_offline.py

# 예산 해석·초과 상품 거절, 디자인 스튜디오 의도·수정·API 검증
.venv/bin/python tests/test_studio_offline.py

# 5종 모션 크로마키·캐시·폴백 검증
.venv/bin/python tests/test_motion_offline.py

# 상태기계 동시성·레이스 컨디션 퍼징 검증
.venv/bin/python tests/test_concurrency_fuzz.py
```

### 브라우저 UI 테스트 (Playwright)

`test_share_ui.py`는 `/api/tryon`을 내장 샘플 이미지로 스텁하므로 모델 호출 비용 없이 데스크톱·모바일(390×844, 360×640) 공유 시트를 검증합니다. (Playwright 별도 설치 필요)

```bash
.venv/bin/pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/test_share_ui.py http://localhost:8088
```

### 라이브 E2E 및 대화 테스트

실제 GCP/Gemini API를 호출합니다.

```bash
# 2K 피팅, Helium QA, 포즈, SSRF 방어, 확장 ZIP, WebSocket 라이브 테스트
.venv/bin/python tests/test_e2e_live.py http://localhost:8088

# 실시간 텍스트 또는 음성 대화 시나리오
.venv/bin/python tests/test_live_conversation.py http://localhost:8088 text
```

### 오프라인 자산 / 지식 베이스 재생성

```bash
# 패션 지식 메모(174건) 및 임베딩 벡터 재생성
.venv/bin/python scripts/build_fashion_knowledge.py

# 누락된 샘플 의류 팩샷 및 누끼 재생성
.venv/bin/python -m scripts.generate_assets
```

---

## 13. 라이선스 및 고지

- 이 프로젝트의 소스코드는 **Apache License 2.0**을 따릅니다. 자세한 내용은 [LICENSE](LICENSE)를 참고하세요.
- **서드파티 구성 요소 및 자산**:
  - [Pretendard](https://github.com/orioncactus/pretendard) 가변 웹폰트 (`frontend/fonts/PretendardVariable.woff2`)
  - [rembg](https://github.com/danielgatis/rembg) 및 `isnet-general-use` 배경 제거 모델
  - [Open-Meteo](https://open-meteo.com/) 기상 API
  - Google Cloud 아키텍처 아이콘 (`frontend/assets/gcp/`)
  - 샘플 카탈로그의 브랜드명·상표는 각 권리자에게 귀속되며, 내장된 의류 이미지와 캐릭터는 AI로 생성된 데모용 합성 자산입니다.
