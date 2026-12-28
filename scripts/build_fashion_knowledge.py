"""Build the stylist's library: each topic is researched with Google Search, written up, checked, and embedded."""
import json, sys, re, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.services import fashion_ai
from backend.services.fashion_knowledge import DATA, embed

COMMON = """체형과 비율: 상체와 하체 1대2 비율, 크롭과 하이웨이스트로 다리 길어 보이기
어깨선과 봉제선: 재킷과 코트 어깨가 맞는지 보는 법, 드롭 숄더와의 차이
소매 길이와 바지 기장: 셔츠 커프스 노출, 브레이크 없음·하프·풀 브레이크
오버사이즈를 제대로 입는 법과 흔한 실패
키가 작은 사람의 코트 길이와 세로선 만들기
키가 크고 마른 체형의 볼륨 만들기
상체가 발달한 체형의 넥라인과 라펠 선택
배와 허리를 자연스럽게 가리는 핏과 소재
퍼스널 컬러 웜톤과 쿨톤: 얼굴 가까이 두는 색 고르기
톤온톤과 톤인톤 배색
네이비·그레이·카멜·블랙 기본색 조합과 블랙을 부드럽게 입는 법
포인트 컬러 비율 60 30 10
버건디·초콜릿 브라운·올리브 같은 깊은 색 활용
화이트와 아이보리의 차이, 올 화이트 룩
패턴 섞기: 스트라이프, 체크, 헤링본, 하운드투스의 크기 규칙
캐시미어: 게이지, 플라이(합사), 보풀, 좋은 캐시미어 고르는 법
울 등급과 수퍼 넘버(Super 100s 등)의 의미
코트 소재: 더블페이스, 멜턴, 캐시미어 혼방, 알파카의 무게와 보온
실크와 새틴, 실크 울의 광택과 계절감
리넨과 시어서커, 여름 소재 고르기
데님: 온스, 셀비지, 워싱에 따른 격식 차이
가죽과 스웨이드: 카프, 램스킨, 토고, 엡송의 차이
트위드 재킷의 역사와 현대적으로 입는 법
트렌치코트의 기원과 디테일, 고르는 기준
퀼팅·다운을 도시적으로 입는 법
폴로 코트, 체스터필드, 발마칸, 피코트의 차이
영하 날씨 레이어링: 공기층을 만드는 3겹 원칙
간절기 일교차 10도 이상일 때 레이어링
비와 눈 오는 날 신발과 소재
드레스 코드: 화이트 타이, 블랙 타이, 칵테일, 스마트 캐주얼의 차이
미술관 갈라 만찬 복장
이사회와 임원 미팅 복장
비행기 출장과 여행용 옷차림, 구김 적은 소재
상견례·결혼식 하객 복장
골프와 리조트 룩의 격식
주말 레스토랑 데이트 룩
스카프 90 카레를 매는 방법과 얼굴형
머플러 길이와 매는 법
벨트와 구두, 가방 금속 장식 색 맞추기
시계: 드레스 워치와 스포츠 워치, 옷차림별 선택
안경과 선글라스: 얼굴형과 브리지
주얼리 레이어링과 금속 색 섞기
스니커즈를 테일러링과 매치하는 법
로퍼의 종류: 페니, 홀스빗, 태슬, 벨지언
앵클부츠와 첼시부츠, 바지 밑단 맞추기
콰이어트 럭셔리와 올드머니 룩의 특징과 다음 흐름
캡슐 워드로브: 12벌로 한 계절 입기
원 포인트 투자: 어디에 돈을 쓰고 어디서 아낄지
빈티지와 명품 중고 살 때 확인할 점
옷 관리: 니트 세탁과 보관, 코트 솔질, 보풀 제거
수선: 바지통, 소매, 어깨 중 고칠 수 있는 것과 없는 것
옷감 혼용률 라벨 읽는 법
로로피아나의 역사와 대표 소재(베이비 캐시미어, 비쿠냐)
브루넬로 쿠치넬리의 스타일과 대표 품목
에르메스: 켈리와 버킨의 차이, 카레의 역사
샤넬: 2.55와 클래식 플랩의 차이, 트위드
디올: 뉴 룩과 바 재킷
막스마라 101801 코트의 역사
프라다와 미우미우의 현재 스타일
셀린느와 더로우, 르메르의 미니멀리즘 차이
보테가 베네타 인트레치아토
버버리 트렌치와 체크의 역사
제냐와 이탈리아 남성복
한국 디자이너 브랜드 흐름(우영미, 렉토, 르917, 포스트아카이브팩션 등)
스위스·이탈리아·영국·일본의 테일러링과 원단 특징""".splitlines()
MEN = """남성 수트 피팅 체크 포인트: 어깨, 가슴, 단추, 기장
남성 블레이저와 데님·치노 매치
남성 셔츠 칼라 종류와 얼굴형
남성 니트: 크루넥, 터틀넥, 폴로 니트의 격식
남성 바지: 플리츠, 와이드, 테이퍼드 선택
남성 코트 길이와 키의 관계
남성 구두: 옥스퍼드, 더비, 몽크, 로퍼의 격식 순서
남성 비즈니스 캐주얼 한 주 구성""".splitlines()
WOMEN = """여성 원피스 실루엣: A라인, 랩, 시스, 엠파이어와 체형
여성 스커트 길이: 미니, 미디, 맥시와 신발 매치
여성 팬츠 수트와 테일러링
여성 블라우스 넥라인과 목 길이, 얼굴형
여성 이브닝 가운과 케이프, 갈라 주얼리
여성 힐 높이와 굽 모양: 키튼, 블록, 스틸레토, 슬링백
여성 가방 크기와 체구 비율
50대 이후 여성의 세련된 옷차림: 소재, 넥라인, 색
여성 겨울 코트와 드레스 길이 맞추기
여성 니트와 새틴 스커트 조합""".splitlines()
PROMPT = """당신은 30년 경력의 패션 에디터이자 퍼스널 스타일리스트입니다. Google 검색으로 확인한 사실에 근거해 아래 주제를 전문가 메모로 쓰세요.
주제: {t}
대상: {who}
- 반드시 Google 검색을 먼저 실행하고, 검색 결과로 확인한 내용만 쓰세요.
- 서로 다른 내용의 메모 2개. 각 메모는 한국어 3~5문장, 180~320자.
- 구체적인 기준(길이, 비율, 소재, 온도, 연도, 기법 이름)과 이유, 바로 쓸 수 있는 조언을 담습니다.
- 뻔한 말("자신감이 중요"), 과장, 가격, 광고 문구, 확인되지 않은 수치는 쓰지 않습니다.
JSON만: {{"notes":[{{"title":"20자 안팎","text":"..."}}]}}"""


def write(job):
    topic, who = job
    for attempt in range(7):
        try:
            data, r, _ = fashion_ai._ask_json(PROMPT.format(t=topic, who=who or "남녀 공통"), use_search=True, fast=True)
            meta = r.candidates[0].grounding_metadata
            src = sorted({c.web.title for c in (meta.grounding_chunks or []) if c.web and c.web.title})[:5] if meta else []
            out = [{"title": n["title"].strip()[:40], "text": re.sub(r"\s*\[[\d., ]+\]", "", n["text"]).strip(), "topic": topic, "for": who, "sources": src} for n in data["notes"][:2]]
            assert src, "written without search evidence"
            assert all(120 <= len(n["text"]) <= 480 for n in out), "length"
            return out
        except Exception as exc:
            print("retry", topic[:24], str(exc)[:90], flush=True)
            time.sleep(1 + attempt)
    return []


if __name__ == "__main__":
    jobs = [(t, "") for t in COMMON] + [(t, "남성") for t in MEN] + [(t, "여성") for t in WOMEN]
    with ThreadPoolExecutor(12) as ex:
        notes = []
        for i, group in enumerate(ex.map(write, jobs), 1):
            notes += group
            if i % 10 == 0:
                print(i, "/", len(jobs), len(notes), flush=True)
        vecs = np.concatenate(list(ex.map(lambda n: embed([f"{n['title']}. {n['text']}"], False), notes)))
    DATA.mkdir(exist_ok=True)
    (DATA / "fashion_knowledge.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    np.save(DATA / "fashion_knowledge.npy", vecs.astype(np.float16))
    print(len(jobs), "topics ->", len(notes), "notes,", sum(bool(n["sources"]) for n in notes), "with sources,", vecs.shape)
