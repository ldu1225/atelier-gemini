"""Share sheet in a real browser: desktop paste flow, phone share sheet, plain-HTTP fallback, captions.

    .venv/bin/python tests/test_share_ui.py [http://localhost:8088] [screenshot_dir]

The try-on response is stubbed with a bundled model photo, so no model calls are made and nothing is posted.
"""
import base64
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from playwright.sync_api import sync_playwright

B = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8088"
O = Path(sys.argv[2]) if len(sys.argv) > 2 else None
ROOT = Path(__file__).resolve().parent.parent
LOOK = os.environ.get("LOOK_JSON")
bad = []


def ok(c, m):
    print("  PASS" if c else "  FAIL", m, flush=True)
    if not c:
        bad.append(m)


def look_body():
    if LOOK:
        return Path(LOOK).read_text()
    raw = base64.b64encode((ROOT / "frontend/assets/models/model_host.jpg").read_bytes()).decode()
    cut = base64.b64encode((ROOT / "frontend/assets/cut/model_host.webp").read_bytes()).decode()
    return json.dumps({"photo": f"data:image/jpeg;base64,{raw}", "cutout": f"data:image/webp;base64,{cut}", "box": [0.3, 0.08, 0.7, 0.97], "verified": True, "missing_items": [], "hallucinated_items": []})


MOCK_SHARE = """
window.shared = []; window.copied = [];
navigator.canShare = (d) => Boolean(d && d.files && d.files.length);
navigator.share = (d) => { window.shared.push({ active: navigator.userActivation.isActive, text: d.text, name: d.files[0].name, type: d.files[0].type, size: d.files[0].size });
  return window.failShare ? Promise.reject(new DOMException('x', window.failShare)) : Promise.resolve(); };
navigator.clipboard.writeText = (t) => { window.copied.push(t); return Promise.resolve(); };
"""


def start(b, base, w, h, mobile, init=""):
    c = b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile, device_scale_factor=2, accept_downloads=True)
    c.route("**/api/tryon", lambda r: r.fulfill(status=200, content_type="application/json", body=look_body()))
    c.route("**/api/hologram/**", lambda r: r.fulfill(status=422, content_type="application/json", body='{"detail":"stub"}'))
    c.route("**/api/size-recommend", lambda r: r.fulfill(status=422, content_type="application/json", body='{"detail":"stub"}'))
    for host in ("www.instagram.com", "x.com", "www.threads.com"):
        c.route(f"https://{host}/**", lambda r: r.fulfill(status=200, content_type="text/html", body="stub"))
    if init:
        c.add_init_script(init)
    pg = c.new_page()
    er = []
    ignore_err = [False]
    pg.on("pageerror", lambda e: er.append(str(e)))
    pg.on("console", lambda m: er.append(m.text) if m.type == "error" and "422" not in m.text and not ignore_err[0] else None)
    pg.goto(base, wait_until="load")
    pg.wait_for_timeout(1500)
    if pg.locator("#intro").is_visible():
        pg.evaluate("document.querySelector('#intro-skip').click()")
        pg.wait_for_timeout(900)
    ok(not pg.locator("#share").is_visible(), "입기 전에는 공유 버튼 없음")
    if mobile:
        pg.click("#open-closet")
        pg.locator(".cell-main").first.click()
    else:
        pg.locator(".item").first.click()
    pg.wait_for_selector("#share:not([hidden])", state="attached", timeout=20000)
    if mobile and pg.evaluate("document.body.classList.contains('closet-open')"):
        pg.click("#closet-close")
    pg.wait_for_timeout(700)
    return c, pg, er, ignore_err


def shot(pg, name):
    if O:
        O.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(O / f"{name}.png"))


def opened(pg):
    pg.click("#share")
    pg.wait_for_selector("#share-save:not([disabled])", timeout=15000)
    pg.wait_for_timeout(400)


def saved_size(d):
    return Image.open(d.path()).size


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome") if os.path.exists("/usr/bin/google-chrome") else p.chromium.launch()

    print("데스크톱")
    c, pg, er, ignore_err = start(b, B, 1440, 900, False)
    c.grant_permissions(["clipboard-read", "clipboard-write"])
    shot(pg, "d_card")
    opened(pg)
    shot(pg, "d_feed")
    cap = pg.input_value("#share-caption")
    ok(pg.evaluate("performance.getEntriesByType('resource').some(r=>r.name.endsWith('_tall.jpg'))"), "현재 배경으로 이미지 구성")
    ok(cap.startswith("오늘의 룩\n\n") and "#OOTD" in cap and len(cap.split("\n")) >= 5, f"기본 문구 {cap!r}")
    ok(not pg.locator("#share-more").is_visible(), "데스크톱에는 '다른 앱' 없음")
    for net, host in (("x", "x.com"), ("threads", "www.threads.com")):
        pg.evaluate("navigator.clipboard.writeText('old')")
        with c.expect_page() as w:
            pg.click(f"[data-network={net}]")
        u = urlsplit(w.value.url)
        w.value.close()
        pg.bring_to_front()
        ok(u.netloc == host and u.path == "/intent/post" and parse_qs(u.query)["text"][0] == cap, f"{net} 작성 창에 문구 전달")
        png = pg.evaluate("async()=>{const i=(await navigator.clipboard.read())[0];if(!i.types.includes('image/png'))return null;const m=await createImageBitmap(await i.getType('image/png'));return [m.width,m.height]}")
        ok(png == [1080, 1350], f"{net} 클립보드 이미지 {png}")
        ok("붙여넣으세요" in pg.inner_text("#share-status"), f"{net} 안내")
    shot(pg, "d_status")
    with pg.expect_download() as d, c.expect_page() as w:
        pg.click("[data-network=instagram]")
    ok(w.value.url.startswith("https://www.instagram.com/") and saved_size(d.value) == (1080, 1350), "Instagram 열기와 이미지 저장")
    w.value.close()
    pg.bring_to_front()
    ok(pg.evaluate("navigator.clipboard.readText()") == cap, "Instagram 문구 복사")
    pg.click("[data-format=story]")
    pg.wait_for_selector("#share-save:not([disabled])")
    pg.wait_for_timeout(300)
    shot(pg, "d_story")
    with pg.expect_download() as d:
        pg.click("#share-save")
    ok(saved_size(d.value) == (1080, 1920), "스토리 1080x1920")
    with pg.expect_download() as d, c.expect_page() as w:
        pg.click("[data-network=instagram]")
    w.value.close()
    pg.bring_to_front()
    ok("모바일 앱" in pg.inner_text("#share-status") and saved_size(d.value) == (1080, 1920), "데스크톱 인스타 스토리 안내")
    # empty caption does not copy
    pg.fill("#share-caption", "   ")
    pg.click("#share-copy")
    ok(pg.inner_text("#share-status") == "복사할 문구가 없습니다.", "빈 문구 복사 방지")
    pg.fill("#share-caption", cap)
    if O:
        d.value.save_as(str(O / "out_story.jpg"))
        pg.click("[data-format=feed]")
        pg.wait_for_selector("#share-save:not([disabled])")
        with pg.expect_download() as d:
            pg.click("#share-save")
        d.value.save_as(str(O / "out_feed.jpg"))
    # popup blocked -> a link remains
    pg.evaluate("window.open = () => null")
    pg.click("[data-network=x]")
    pg.wait_for_selector("#share-status a")
    ok(pg.get_attribute("#share-status a", "href").startswith("https://x.com/intent/post"), "팝업 차단 시 링크 제공")
    # rapid format switching ends on the last choice
    pg.evaluate("()=>{for(const f of ['story','feed','story','feed','story'])document.querySelector(`[data-format=${f}]`).click()}")
    pg.wait_for_selector("#share-save:not([disabled])")
    pg.wait_for_timeout(600)
    ok(pg.evaluate("()=>{const i=document.querySelector('#share-image');return [i.naturalWidth,i.naturalHeight]}") == [1080, 1920], "빠른 비율 전환")
    r = pg.evaluate("""()=>{const S=window.AtelierShare;const body='가나다라 '.repeat(200)+'\\n\\n#OOTD #AI피팅';
      const x=S.fitCaption(body,'x'),t=S.fitCaption(body,'threads');
      return {x:S.cost(x,'x'),xe:x.endsWith('#OOTD #AI피팅'),t:S.cost(t,'threads'),te:t.endsWith('#OOTD #AI피팅'),ig:S.fitCaption(body,'instagram')===body,
        tags:S.cost(S.fitCaption('\\n#'+'가'.repeat(900),'x'),'x'),emoji:S.cost(S.fitCaption('😀'.repeat(300),'x'),'x'),empty:S.fitCaption('','x')}}""")
    ok(r["x"] <= 280 and r["xe"] and r["t"] <= 500 and r["te"] and r["ig"] and r["tags"] <= 280 and r["emoji"] <= 280 and r["empty"] == "", f"글자 수 제한 {r}")
    # missing room asset falls back to studio photo instead of failing
    ignore_err[0] = True
    pg.evaluate("([photo]) => AtelierShare.open({ photo, cutout: photo, box: [0.3, 0.08, 0.7, 0.97], room: '/assets/nonexistent_tall.jpg', items: [{ brand: 'Toteme', name: '매우 긴 이름의 캐시미어 더블 브레스티드 오버사이즈 롱 코트' }, { name: '셔츠' }, { name: '팬츠' }] })", [json.loads(look_body())["photo"]])
    pg.wait_for_selector("#share-save:not([disabled])", timeout=15000)
    ignore_err[0] = False
    ok(pg.evaluate("()=>{const i=document.querySelector('#share-image');return [i.naturalWidth,i.naturalHeight]}") == [1080, 1350], "배경 누락 시 원본 사진 대체")
    pg.click("#share-sheet [data-close]")
    # narrow desktop with live panel open keeps #share inside card
    pg.set_viewport_size({"width": 1080, "height": 800})
    pg.evaluate("document.body.classList.add('talking')")
    pg.wait_for_timeout(150)
    ok(pg.evaluate("()=>{const c=document.querySelector('#card').getBoundingClientRect(), s=document.querySelector('#share').getBoundingClientRect(); return s.right<=c.right+1 && s.left>=c.left-1}"), "라이브 패널 열림 시 공유 버튼 카드 내 배치")
    pg.evaluate("document.body.classList.remove('talking')")
    pg.set_viewport_size({"width": 1440, "height": 900})
    # voice stylist options: opens directly in story format with network hint and custom caption
    pg.evaluate("([photo]) => AtelierShare.open({ photo, items: [] }, { format: 'story', network: 'instagram', caption: '가을 산책\\n\\n#OOTD' })", [json.loads(look_body())["photo"]])
    pg.wait_for_selector("#share-save:not([disabled])", timeout=15000)
    ok(pg.get_attribute("[data-format=story]", "aria-pressed") == "true" and pg.input_value("#share-caption") == "가을 산책\n\n#OOTD" and "Instagram 버튼" in pg.inner_text("#share-status"), "라이브 스타일리스트 옵션으로 공유 창 열기")
    pg.click("#share-sheet [data-close]")
    # saved look
    pg.click("#save")
    pg.click("#open-looks")
    pg.wait_for_timeout(500)
    shot(pg, "d_looks")
    pg.locator(".look-btns button", has_text="공유").first.click()
    pg.wait_for_selector("#share-save:not([disabled])")
    ok(pg.input_value("#share-caption") == cap, "내 룩에서 공유")
    pg.keyboard.press("Escape")
    ok(pg.evaluate("document.querySelector('#looks-sheet').open && !document.querySelector('#share-sheet').open"), "Esc는 공유만 닫음")
    ok(not er, f"콘솔 오류 {er[:3]}")
    c.close()

    for w, h in ((390, 844), (360, 640)):
        print(f"휴대폰 {w}x{h}")
        c, pg, er, _ = start(b, B, w, h, True, MOCK_SHARE)
        shot(pg, f"m{w}_card")
        opened(pg)
        shot(pg, f"m{w}_feed")
        ok(pg.evaluate("()=>{const s=document.querySelector('#share-sheet');return s.scrollWidth<=s.clientWidth}"), "가로 넘침 없음")
        cap = pg.input_value("#share-caption")
        for net in ("instagram", "threads", "x"):
            pg.evaluate("()=>{window.shared=[];window.copied=[]}")
            pg.click(f"[data-network={net}]")
            pg.wait_for_timeout(150)
            s = pg.evaluate("({s:window.shared,c:window.copied})")
            ok(len(s["s"]) == 1 and s["s"][0]["active"] and s["s"][0]["type"] == "image/jpeg" and s["s"][0].get("text") == (None if net == "instagram" else cap) and s["c"] == [cap], f"{net} 공유 창 {s['s']}")
        shot(pg, f"m{w}_status")
        pg.evaluate("window.failShare='AbortError'")
        pg.click("#share-more")
        pg.wait_for_timeout(100)
        ok("못했습니다" not in pg.inner_text("#share-status"), "취소는 오류로 표시하지 않음")
        pg.evaluate("window.failShare='NotAllowedError'")
        pg.click("[data-network=instagram]")
        pg.wait_for_timeout(200)
        ok("못했습니다" in pg.inner_text("#share-status"), "공유 실패 안내")
        pg.evaluate("window.failShare=null")
        pg.fill("#share-caption", "")
        pg.evaluate("()=>{window.shared=[];window.copied=[]}")
        pg.click("[data-network=instagram]")
        pg.wait_for_timeout(150)
        ok(pg.evaluate("window.copied") == [] and "복사했습니다" not in pg.inner_text("#share-status"), "빈 문구일 때 클립보드 덮어쓰지 않음")
        pg.fill("#share-caption", cap)
        pg.click("[data-format=story]")
        pg.wait_for_selector("#share-save:not([disabled])")
        pg.wait_for_timeout(300)
        shot(pg, f"m{w}_story")
        pg.click("#share-sheet [data-close]")
        pg.click("#save")
        pg.wait_for_timeout(200)
        pg.click("#open-looks")
        pg.wait_for_timeout(500)
        shot(pg, f"m{w}_looks")
        ok(not er, f"콘솔 오류 {er[:3]}")
        c.close()

    print("보안 연결이 아닌 주소")
    c, pg, er, _ = start(b, B, 1440, 900, False, "Object.defineProperty(navigator,'clipboard',{get:()=>undefined});window.copies=[];document.addEventListener('copy',()=>copies.push(document.activeElement.value))")
    opened(pg)
    cap = pg.input_value("#share-caption")
    pg.click("#share-copy")
    ok(pg.evaluate("copies") == [cap] and pg.inner_text("#share-status") == "문구를 복사했습니다.", "문구 복사 대체 경로")
    with pg.expect_download() as d, c.expect_page() as w:
        pg.click("[data-network=x]")
    ok("첨부하세요" in pg.inner_text("#share-status") and saved_size(d.value) == (1080, 1350), "이미지 복사 불가 시 저장")
    ok(not er, f"콘솔 오류 {er[:3]}")
    c.close()
    b.close()

print("RESULT", "ALL PASS" if not bad else bad)
sys.exit(1 if bad else 0)
