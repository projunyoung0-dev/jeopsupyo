# 접수표 — AI가 뽑은 자격증 1위, 2027년 접수표로

**GenRank.com AI 추천 순위(측정 2026-W52 · 2026-12-20, 출처: GenRank.com)를 큐넷(Q-net)과 시행기관의 2027년 공식 시험 공고·응시료·응시자격에 연결한 정적 웹앱.**
AI는 자격증 *이름*만 알려 줍니다. "1월 5일(화) 10시에 접수 열립니다 · 응시료 120,700원 · 다음 접수 D-14"까지를 한 장의 수험표처럼 보여 줍니다.

- 개발 부문 출품작 《접수표》 (GenRank.com 개발 트랙, 마감 2027-01-11 23:59)
- 18종목(국가기술자격·국가전문자격·국가자격·국가공인 민간자격) · 22건 공식 자료 원문 확인(2026-12-22 KST)
- 빌드: Python 3.12 + Jinja2 + Pillow (+ fontTools·brotli: OG용 TTF가 없는 CI에서 `static/fonts/*.woff2`를 TTF로 변환) → `dist/` 완전 정적 → GitHub Pages (`--site-url`의 `/저장소` 하위 경로를 모든 내부 링크·자산에 자동 반영)
- **배포: https://projunyoung0-dev.github.io/jeopsupyo/** (저장소: https://github.com/projunyoung0-dev/jeopsupyo, GitHub Actions 소스)
- **지금 상태: 실데이터(`mode: "api"`, 2026-W52 · 2026-12-20 측정)** — `scripts/fetch_genrank.py`가 GenRank.com API v2에서 6문항·6모델·28회 호출로 받아 저장했습니다(2026-12-22 21:48 KST). 저장소 Secret `GENRANK_API_KEY`가 등록되어 매주 월요일 08:00 KST에 자동 갱신됩니다. 레이아웃 확인용 샘플(`sample-2026-52.json`)도 남겨 두었고, 샘플로 빌드할 때만 파란 `샘플` 배지·상단 띠가 붙습니다.

---

## 1초 확인 (스크린샷)

| 모바일 390px 홈 (첫 화면) | 상황 칩 '직장인 자기계발' | 종목 상세(전기기능사) | 데스크톱 1280px 홈 |
|---|---|---|---|
| ![모바일 홈](docs/shots/m390-home.png) | ![직장인 칩](docs/shots/m390-home-worker.png) | ![전기기능사](docs/shots/m390-cert-electrician-top.png) | ![데스크톱 홈](docs/shots/d1280-home.png) |

| 일정표 `/schedule` | 방법론 `/method` | 상태 화면 `?state=error` | 질문별 `/q/learning-best-general-2/` |
|---|---|---|---|
| ![일정표](docs/shots/m390-schedule.png) | ![방법론](docs/shots/m390-method.png) | ![오류 상태](docs/shots/m390-state-error.png) | ![질문별](docs/shots/m390-q-midlife.png) |

전체 25장(360·375·390 모바일, 1280 데스크톱, 전체 스크롤 캡처, 상태 3종, 404)은 [`docs/shots/`](docs/shots/) 에 있고, 캡처별 가로 넘침·콘솔 오류 측정값은 [`docs/shots/report.json`](docs/shots/report.json) 에 있습니다.

스크린샷을 한 번에 다시 만들려면:

```bash
python build.py && python scripts/shots.py     # → docs/shots/*.png, report.json
```

---

## 무엇이 들어 있나

| 주소 | 내용 |
|---|---|
| `/` | **2027 접수표 한 장** — 상황 칩(40~50대 재취업 ↔ 직장인 자기계발), 예산(4·6·10만 이하), '학위·교육 선행 없음', 'Q-net 국가기술자격만', '1월에 접수 시작', 정렬(순위·마감 임박·응시료 낮은순), '추천 밖 8종목 더 보기'. 다음 원서접수 D-day 배너. **AI가 말해 주지 않은 것**(응답 원문 낱말 검사 0/12 · 0/12 등), 공식 자료 비교 사실 3개, 다음 원서접수 타임라인, **내 접수표**(localStorage: 담기·합계·`.ics`·PNG 카드). |
| `/cert/{slug}/` (18개) | 종목별 접수표: AI 추천 순위(질문별 순위·언급 AI 수·원문 링크), 2027 회차별 원서접수·필기·발표·실기 일정, 응시료(합계·구성·비교), 응시자격, 이 자격증을 언급한 AI 응답 발췌와 '말한 것/말하지 않은 것', 원문 출처, .ics, 내 접수표 담기, 공유 이미지. |
| `/q/{slug}/` (6개) | GenRank.com 질문별 AI 순위 표(공식 2027 접수표로 연결), 이 질문 답변의 낱말 검사, 모델별 응답 원문, 최근 9주 주별 1위. |
| `/c/{key}/` (2개) | GenRank.com 카테고리 순위(학습 및 스킬 개발 / 공무원 및 자격증 학원)와 연결된 질문·접수표. |
| `/schedule/` | 2027년 월별 접수·시험·발표 달력. 전체 및 그룹(Q-net 정기/상시/그 외) `.ics` 다운로드. |
| `/method/` | 방법론·데이터 투명성: 측정 주, API v2 경로, 패널 6곳, 낱말 규칙 원문, 공식 자료 22건, 확인 못 한 것, 재현 명령, 한계. |
| `/?state=empty` `slow` `error` | 빈 결과 · 느린 응답 · API 오류 때의 화면 (정상 화면 위에 안내 패널·닫기·다시 불러오기). |
| `/404.html`, `/robots.txt`, `/sitemap.xml` | 정적 호스팅용. |

### 모든 수치의 표기 규칙

- GenRank.com에서 온 값(순위·점수·언급 수·답변 발췌·주별 1위) 옆에는 항상 **`출처: GenRank.com`** 과 측정 주차 **`2026-W52` (2026-12-20 측정)** 를 붙였습니다. 샘플(`sample-2026-52.json`)로 빌드할 때만 파란 `샘플` 배지가 붙습니다.
- 공식 값(일정·응시료·응시자격) 옆에는 **확인일 2026-12-22** 와 시행기관 원문 링크를 붙였습니다.
- 소스 코드·HTML·JSON 어디에도 API 키를 넣지 않았습니다. `scripts/check_site.py --static`이 `grk_…` 패턴을 전체 검사합니다.

---

## 빠르게 실행

```bash
cd projects/jeopsupyo
pip install -r requirements.txt

# 1) 빌드 (dist/)
python build.py --site-url https://<계정>.github.io/<저장소> --today 2026-12-22

# 2) 로컬에서 보기
python -m http.server 8000 --directory dist
#   http://127.0.0.1:8000/?state=error  등으로 상태 화면도 확인

# 3) 점검
python scripts/check_site.py --static     # 링크·메타·출처 문구·ICS·OG·sitemap·키 유출(의존성 없음)
python scripts/check_site.py --browser    # Playwright 필요: 200·가로 넘침 0·상태 3종·필터·내 접수표·명암비

# 4) 스크린샷 다시 캡처 (Playwright)
python scripts/shots.py
```

- `--today YYYY-MM-DD` 를 주지 않으면 **오늘(KST)** 기준으로 D-day를 계산합니다(브라우저에서도 JS가 KST 기준으로 다시 계산).
- `--site-url` 기본값은 `SITE_URL` 환경변수, 그다음 `https://jeopsupyo.github.io`.
- 로컬 Playwright가 없다면 `pip install playwright` 후 브라우저가 있어야 `--browser`·`shots.py`가 동작합니다. CI 워크플로우는 의존성을 줄이려고 `--static`만 돌립니다.

### 환경변수

| 이름 | 쓰는 곳 | 설명 |
|---|---|---|
| `GENRANK_API_KEY` | `scripts/fetch_genrank.py` | GenRank.com API v2 키(`grk_…`). **저장소 Secret / 로컬 환경변수로만.** 없으면 fetch는 아무것도 바꾸지 않고 종료(코드 0)해서 저장된 데이터로 빌드합니다. |
| `SITE_URL` | `build.py` | 절대 URL(canonical·og:url·sitemap·ics URL). GitHub Actions에서는 `actions/configure-pages`의 `origin + base_path`를 넣습니다. |
| `GENRANK_API_BASE` | `scripts/fetch_genrank.py` | 기본 `https://www.genrank.com/api/v2` (테스트용 목 서버 주소로 바꿀 수 있음). |

`.gitignore`가 `.env`, `dist/`, `__pycache__/`를 제외합니다. `.env.example`조차 키를 담지 말고 빈 값만 두세요.

---

## 데이터

### A. GenRank.com API v2 (AI 추천)

- 측정 주: **2026-W52 · 2026-12-20 측정** (다음 측정 2026-12-27, 월요일 08:00 KST 갱신) · 방법론 `v7.2`
- 현재 저장본: [`data/genrank/latest.json`](data/genrank/latest.json) = [`2026-12-20.json`](data/genrank/2026-12-20.json) — **`mode: "api"`** (2026-12-22 21:48 KST 수집, 28회 API 호출, 질문 6개 · 모델 6개 · 응답 36건 · 카테고리 3개).
  - 순위·언급 수·답변 원문·인용은 GenRank.com API v2 실측값입니다. 모든 수치 옆에 `출처: GenRank.com` 과 측정 주차 `2026-W52`(2026-12-20 측정)를 붙였습니다.
  - 레이아웃 확인용 [`sample-2026-52.json`](data/genrank/sample-2026-52.json)은 남겨 두었고, 이 파일로 빌드할 때만 파란 `샘플` 배지와 상단 띠가 붙습니다.
  - 공식 일정·응시료·응시자격은 **실제 원문 확인값**입니다.
- 수집 경로(전부 빌드 타임 서버 호출, CORS가 없어 브라우저 직접 호출 없음):
  `/runs?language=ko&weeks=6` → 최신 `completed` 주 · `/categories?language=ko&q=…` → `/categories/{key}/questions` → `/questions/{slug}/results?language=ko&week=…` (모델별 응답 원문·언급 엔티티·인용) + `/questions/{slug}/history?language=ko&weeks=9` (주별 교차모델 순위 → 순위·9주 1위) · `/categories/{key}` · `/categories/{key}/rankings` · `/models` · `/methodology`.
- 질문 설정은 [`data/questions.json`](data/questions.json): 상황 2개(중장년 재취업 → `learning-best-general-2`, 직장인 → `learning-best-general`) + 공부 질문 3개(학원·인강 `education-best-general-3`, 기출 앱 `education-study-best-general-3`, 9급 공무원 학원 `education-certification-best-general`) + 보충 1개(`education-certification-best-general-2`, 경찰·소방 공무원 학원, `study:extra`). 실제 API에서는 고정 slug가 없으면 `match_keywords`로 후보 질문을 고르고, 카테고리 검색어(`자격증`, `자격증 학원`, `자격증 기출문제`, `자격증 인강`)와 질문 낱말(`자격증`, `재취업`, `직장인`, `공무원`)로 찾은 질문을 씁니다.
- **실제 API 수집·빌드 완료(2026-12-22)**: `fetch_genrank.py` 28회 호출 → `mode: "api"` 데이터셋 → `build.py` → `check_site.py` 오류 0. 샘플 띠·배지 없음, 질문 페이지 6개(`/q/`), 'AI가 말해 주지 않은 것' 실측 계산값 표시. (목 서버로 5문항·26회 호출·401 처리 경로도 검증됨.)

### B. 공식 자료 (2026-12-22 KST 원문 확인, [`data/official/certs.json`](data/official/certs.json))

| 자격증 | 종류 | 주관 | 2027 응시료 합계 | 다음 원서접수(2026-12-22 기준) | slug |
|---|---|---|---|---|---|
| 전기기능사 | 국가기술자격 · 기능사 | 한국산업인력공단 | 120,700원 | 1.5(화)~1.8(금) | `electrician-craftsman` |
| 요양보호사 | 국가자격 | 보건복지부 · 한국보건의료인국가시험원 | 35,000원 | 1.4(월)~1.11(월) | `care-worker` |
| 지게차운전기능사 | 국가기술자격 · 기능사 | 한국산업인력공단 | 39,700원 | 1.5(화)~1.6(수) | `forklift-craftsman` |
| 에너지관리기능사 | 국가기술자격 · 기능사 | 한국산업인력공단 | 71,200원 | 1.5(화)~1.8(금) | `energy-management-craftsman` |
| 공조냉동기계기능사 | 국가기술자격 · 기능사 | 한국산업인력공단 | 91,600원 | 1.5(화)~1.8(금) | `hvac-craftsman` |
| 사회복지사 2급 | 국가자격 · 2급 | 보건복지부 · 한국사회복지사협회 | 없음(발급 50,000원) | — (국가시험 없음) | `social-worker-2` |
| 주택관리사(보) | 국가전문자격 | 국토교통부 · 한국산업인력공단 | 35,000원 | 5.10(월)~5.14(금) | `housing-manager` |
| 직업상담사 2급 | 국가기술자격 · 서비스분야 | 한국산업인력공단 | 40,200원 | 1.18(월)~1.21(목) | `vocational-counselor-2` |
| SQLD (SQL 개발자) | 국가공인 민간자격 | 한국데이터산업진흥원 | 50,000원 | 2.1(월)~2.5(금) | `sqld` |
| 컴퓨터활용능력 1급 | 국가기술자격 · 1급 | 대한상공회의소 | 45,500원 | 1.4(월) 시작(시험 1.8) | `computer-literacy-1` |
| 컴퓨터활용능력 2급 | 국가기술자격 · 2급 | 대한상공회의소 | 45,500원 | 1.4(월) 시작(시험 1.8) | `computer-literacy-2` |
| ADsP (데이터분석 준전문가) | 국가공인 민간자격 | 한국데이터산업진흥원 | 50,000원 | 1.25(월)~1.29(금) | `adsp` |
| 산업안전기사 | 국가기술자격 · 기사 | 한국산업인력공단 | 54,000원 | 1.18(월)~1.21(목) | `industrial-safety-engineer` |
| 재경관리사 | 국가공인 민간자격 | 삼일회계법인 | 70,000원 | 1.5(화)~1.12(화) | `certified-accounting-manager` |
| 정보처리기사 | 국가기술자격 · 기사 | 한국산업인력공단 | 42,000원 | 1.18(월)~1.21(목) | `information-processing-engineer` |
| 전산회계 1급 | 국가공인 민간자격 · 1급 | 한국세무사회 | 30,000원 | 1.1(금)~1.8(금) | `computerized-accounting-1` |
| 전산회계 2급 | 국가공인 민간자격 · 2급 | 한국세무사회 | 30,000원 | 1.1(금)~1.8(금) | `computerized-accounting-2` |
| 한식조리기능사 | 국가기술자격 · 기능사 | 한국산업인력공단 | 41,400원 | 1.5(화)~1.6(수) | `korean-cuisine-craftsman` |

- 수수료: Q-net은 **종목별 수수료조회**(`rcv011.do … jmCd=`)에서 직접 확인한 필기·실기 금액(예: 전기기능사 14,500 + 106,200 = 120,700 / 지게차 14,500 + 25,200 = 39,700 / 직업상담사2급 19,400 + 20,800 = 40,200 / 산업안전기사 19,400 + 34,600 = 54,000). 민간자격은 각 주관처 공시 금액(수험료 20,500+25,000 컴활, 30,000 전산회계, 50,000 SQLD·ADsP, 70,000 재경관리사).
- 일정: 큐넷 **2027년도 국가기술자격검정 시행공고(공고 제2026-195호, 2026-11-27, 최종수정 11-30)** 의 기능사 4회·기사/서비스 3회·종목별 시행회, **상시검정 시행계획(공고 제2026-229호, 2026-12-22)** 의 상시 14종목(지게차·한식조리 등) 필기 36회·실기 20회, **국가전문자격 사전공고(공고 제2026-192호)** 의 주택관리사 제30회, 국시원 **요양보호사 제2026-127호**, 데이터자격검정·대한상공회의소·한국세무사회·삼일회계법인의 2027 일정.
- 응시자격: 기능사(전기·지게차·에너지관리·공조냉동·한식조리)는 **제한 없음**; 기사(산업안전·정보처리)는 관련학과 대학 졸업(예정)·전문대+실무·기능사 후 3년 등 10개 호; 직업상담사 2급·주택관리사(보)·SQLD·ADsP·컴활·전산회계·재경관리사는 제한 없음; **요양보호사는 240시간 교육 선행(이론 80·실기 80·현장실습 80)**, **사회복지사 2급은 국가시험 없이 학위+17과목(51학점, 현장실습 160시간 포함)**.

**확인하지 못했거나 비워 둔 것** (화면에도 같은 목록이 표시됩니다):

- 2027년 **청년 응시료 지원**(만 34세 이하 50%, 연 3회) — 2027년 공지 미확인, 수치 미표시(2026년 기준 제도).
- 요양보호사 3~12월 **월별 세부 시험일정**(센터·시험일 배정) — 시행계획의 월별 기간만 반영, 세부 일정표는 시험 2개월 전 공개.
- 컴퓨터활용능력 **지역 상공회의소별 시험 개설 일정**(날짜·좌석) — 접수 화면에서 확인 필요.
- **시험장·시험 시간·빈자리접수** — 원서접수 화면에서 확인.
- 사회복지사 2급 발급 수수료 50,000원 — 협회 안내 기준(협회 회원증·연회비 포함).
- 2027년 시험일정은 시행기관 사정으로 바뀔 수 있음 — 접수 전 원문 재확인 안내를 화면·푸터·README에 명시.

원문 22건 전체 목록은 [`/method/`](templates/method.html) 화면과 `data/official/certs.json`의 `sources`에 있습니다.

---

## 매주 자동 갱신 (`.github/workflows/sync-genrank.yml`)

- 트리거: `cron: "0 23 * * 0"` (월요일 08:00 KST) · `workflow_dispatch`(수동) · `main` push(`data/genrank/**`, `docs/**`, `README.md`, `dist/**` 제외).
- 권한: `contents: write`(데이터 커밋), `pages: write`, `id-token: write`(Pages 배포).
- 순서: checkout → setup-python 3.12 → `pip install -r requirements.txt` → `actions/configure-pages@v5` → **Secret `GENRANK_API_KEY` 있으면 `python scripts/fetch_genrank.py`**(없으면 경고만 남기고 저장본 유지) → `SITE_URL=origin+base_path python build.py` → `python scripts/check_site.py --static` → `data/genrank` 변경 시 자동 커밋 → `upload-pages-artifact` → `deploy-pages`.
- `data/genrank/**`가 `push` 트리거에서 빠져 있어 자동 커밋이 워크플로우를 다시 부르지 않습니다(무한 루프 방지).

### GitHub에 올리고 배포하는 절차

1. 저장소 만들기(예: `jeopsupyo`) 후 이 폴더(`projects/jeopsupyo/`)를 루트로 push. `.github/workflows/sync-genrank.yml` 이 함께 올라갑니다.
2. GitHub 저장소 → **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Settings → Secrets and variables → Actions → New repository secret**: 이름 `GENRANK_API_KEY`, 값 GenRank.com API 키(`grk_…`). — **등록 완료(2026-12-22)**. 키가 없어도 배포는 되며 샘플 데이터로 빌드됩니다 — 이 경우 상단에 샘플 띠가 보입니다.
4. **Actions → sync-genrank → Run workflow** 로 한 번 수동 실행. `configure-pages` 가 `https://<계정>.github.io/<저장소>` 를 `SITE_URL` 로 넣습니다. — **`main` push 로 자동 실행 완료.**
5. 배포 후 확인: 홈·`/schedule/`·`/method/`·`/cert/electrician-craftsman/`·`/?state=error`, `robots.txt`, `sitemap.xml`, `og/home.png`. — **https://projunyoung0-dev.github.io/jeopsupyo/ HTTP 200 확인.**
6. 이후부터는 일요일 측정이 끝난 뒤 월요일 08:00 KST에 자동으로 새 주 데이터가 반영됩니다. 새 응답 원문에 낯선 한글 음절이 있어도 본문 글꼴(Noto Sans KR 서브셋)은 한글 전체를 포함하므로 깨지지 않습니다.

### GenRank.com 개발 부문 출품 체크리스트 (다음 단계)

- [x] `GENRANK_API_KEY` 발급(Google 로그인 + 전화 인증) 후 Secret 등록, `fetch_genrank.py` 실측 수집 확인 — **완료(2026-12-22)**
- [x] GitHub 저장소 생성·push, Pages 배포, 배포 URL 확인 — **완료: https://projunyoung0-dev.github.io/jeopsupyo/**
- [ ] 출품 폼: 배포 URL, GitHub 커밋 URL, 공개 시연 영상 URL, 이름·한 줄 설명 제출 (마감 2027-01-11 23:59)
- [ ] 시연 영상 공개(예: YouTube·Drive 링크) — 아래 구성안 참고

**시연 영상 구성안 (약 75초, 세로 9:16 권장)**

1. 0:00–0:08 "AI가 추천한 자격증 1위, 접수는 언제·얼마일까?" → 모바일 홈 첫 화면, D-day 도장 클로즈업.
2. 0:08–0:20 상황 칩을 '직장인 자기계발'로 바꾸면 순위·응시료·다음 접수가 통째로 바뀌는 화면. 예산 '6만 이하' + '선행 없음' 필터.
3. 0:20–0:35 전기기능사 상세: AI 순위 → 2027 4회차 일정표 → 응시료 120,700원과 "지게차 실기의 4.2배" 비교 → 응시자격.
4. 0:35–0:45 '내 접수표에 담기' → 홈 '내 접수표'의 합계·D-day → `.ics` 저장·PNG 카드 저장.
5. 0:45–0:58 방법론: "AI가 말해 주지 않은 것" 낱말 규칙과 0/12, 공식 자료 22건 확인일, `?state=error` 오류 화면.
6. 0:58–1:15 GitHub Actions가 월요일 08:00 KST에 새 측정 주를 받아 커밋·배포하는 화면과 `GENRANK_API_KEY` Secret(값은 가림), 마무리 아이콘.

---

## 품질 점검 결과 (2026-12-22, 실데이터 `mode: "api"` · `--today 2026-12-22` 빌드)

```
$ python scripts/check_site.py
[static] html pages checked: 31, sitemap urls: 30, ics: 21, og: 20
[static] errors: 0
[browser] checked 31 pages @390 + 5 pages @360/375/1280 + 3 states + filters + my list
[browser] min contrast: 4.63 (.stamp)
[browser] errors: 0
[check] OK
```

- **가로 넘침 0**: 360·375·390·1280px 모두 `scrollWidth == innerWidth`. 360~390px 첫 화면에 제호·핵심 문장·상황 칩·다음 원서접수 D-day 배너·접수표 머리와 필터까지 들어오고, 표 첫 줄은 바로 아래에 이어집니다.
- **콘솔 오류 0 · 실패 요청 0**: 모든 페이지에서 폰트(`/static/fonts/*.woff2`)·CSS·JS 로컬 로드, 외부 요청 없음(GenRank 링크는 클릭 전까지).
- **명암비**: 점검한 모든 텍스트 요소 ≥ 4.63:1 (본문 16px 4.5 기준 통과). 도장 빨강 `#c8322b` on 종이 `#f4efe2` 4.63.
- **상태 화면 3종**: `?state=empty` → "조건에 맞는 자격증이 없습니다", `?state=slow` → 2.6초 뒤 안내 문구 갱신, `?state=error` → "GenRank 데이터를 불러오지 못했습니다" + 마지막 저장본 안내. 닫기 시 URL 파라미터 제거.
- **동작 검증**: 칩 전환 시 첫 행 `전기기능사 → SQLD`, 예산 6만+선행 없음 → 4종목, '추천 밖 더 보기' 시 증가, 자격증 상세에서 '담기' → `localStorage` 저장 → 홈 '내 접수표' 1건·합계 표시.
- **ICS**: 21개 파일(전체 1 + 그룹 3 + 종목 17; 사회복지사 2급은 국가시험 없음이라 미생성) — VCALENDAR/VEVENT/DTSTART/CRLF 확인. 전기기능사 4회차 28개 이벤트(접수·필기·발표·실기접수·실기시험·최종발표).
- **OG 이미지 20장**: 1200×630 PNG(홈·기본·종목 18), 종이+먹+도장 디자인. 모든 페이지 `og:image`·`og:title`·`og:description`·`canonical`·`lang=ko`·`h1` 1개.
- **키 유출 0**: `dist/`·`data/`·`scripts/`·`templates/`·`static/`·`.github/` 전체에서 `grk_[A-Za-z0-9]{8,}` 0건.
- **실데이터 경로 검증(목 서버)**: `fetch_genrank.py` → `mode: "api"` 데이터셋 → `build.py` → `check_site.py --static` 0 오류. 샘플 띠 없음, 칩 2개, 'AI가 말해 주지 않은 것' 실계산값 표시.

---

## 프로젝트 구조

```
projects/jeopsupyo/
├─ build.py                     정적 사이트 빌더 (Jinja2 + Pillow; OG PNG·ICS·sitemap 생성)
├─ requirements.txt / .gitignore
├─ README.md
├─ data/
│  ├─ official/certs.json       공식 자료 18종목 + 원문 22건 (수동 검증값, 확인일 2026-12-22)
│  ├─ genrank/latest.json       현재 빌드에 쓰는 GenRank 데이터 (2026-12-20.json 과 동일, mode: api · sample-2026-52.json 은 레이아웃용 샘플)
│  ├─ genrank/sample-2026-52.json
│  ├─ questions.json            상황 칩 2개 · 공부 질문 3개 · 검색 설정
│  └─ rules.json                'AI가 말해 주지 않은 것' 낱말 규칙 5개 항목
├─ scripts/
│  ├─ fetch_genrank.py          API v2 수집 → data/genrank/{주}.json + latest.json (mode: api)
│  ├─ check_site.py             --static / --browser 점검
│  └─ shots.py                  Playwright 스크린샷 → docs/shots/
├─ templates/                   base, home, cert, question, category, schedule, method, 404, macros, partials/state_panel
├─ static/
│  ├─ css/main.css              수험표/접수증 편집 타이포그래피 (종이·먹·네이비·도장 빨강·형광펜)
│  ├─ js/app.js                 D-day(KST), 필터·정렬, 내 접수표(localStorage), .ics, PNG 카드, 상태 패널
│  ├─ fonts/                    Noto Sans/Serif KR (한글 전체 서브셋 woff2) · Noto Sans Mono KR(숫자)
│  └─ img/                      favicon.svg · paper-grain.png
├─ docs/shots/                  스크린샷 25장 + report.json
├─ .github/workflows/sync-genrank.yml
└─ dist/                        빌드 산출물 (gitignore)
```

## 디자인 메모 (수험표/접수증 편집 타이포그래피)

- 배경 `#f4efe2` 종이 + 미세한 종이결(`paper-grain.png`) · 먹 `#15161a` · 잉크 네이비 `#1d3a5f` · 형광펜 `#f4d35e` · 마감 도장 빨강 `#c8322b`.
- 제목 = Noto Serif KR(명조) / 본문 = Noto Sans KR / 숫자·날짜 = Noto Sans Mono (전부 자체 호스팅 woff2, 외부 CDN 없음).
- 괘선 표(2px 머리 + 1px 줄), 이중선 머리, 절취선(`border-top: 3px double`), 기울어진 빨간 도장(`D-14`·`접수 중`·`2027`), 형광펜 밑줄 링크.
- **금지 요소 없음**: 보라/파랑 그라데이션 ✗ · 이모지 아이콘 ✗(문자 기호 `▸ · ↗`만) · 색 띠 카드 ✗ · 카드 격자 ✗ · 유리 상자(blur) ✗ · 빈 수식어("AI 기반·한눈에·인사이트·스마트한") ✗.
- 터치 대상 최소 44px(버튼·칩·nav·요약), `:focus-visible` 2px 네이비 윤곽, `prefers-reduced-motion`, 표 캡션·`aria-label`·`aria-pressed`·`aria-live` 상태 안내, 404 `noindex`.

## 한계

- **AI 추천 데이터는 GenRank.com API v2 실측값(2026-W52 · 2026-12-20 측정)** 입니다. 다만 점수(`score`)는 `/questions/{slug}/results` 응답에 없어 질문 페이지에서 `—` 로 두고, 순위는 `/questions/{slug}/history`의 최신 주 교차모델 포인트에서 가져옵니다(동점 순위 다수). 공식 일정·응시료·응시자격은 실제 값입니다.
- GenRank.com 실측 순위에는 동점자(같은 순위)가 여러 종목 있습니다. 표 정렬은 순위 → 응시료 순입니다.
- 'AI가 말해 주지 않은 것'은 낱말 검색입니다. 다른 자격증을 두고 한 말일 수 있고, 낱말이 없다고 AI가 모른다는 뜻이 아닙니다 — 화면에 같은 한계를 적어 두었습니다.
- 자격증 이름이 GenRank 엔티티와 정확히 일치하지 않으면(예: 별칭) 접수표 연결이 빠지고 "2027 접수표에 없는 이름"으로 표시됩니다. `data/official/certs.json`의 `aliases`로 보완합니다.
- 요양보호사·사회복지사 2급·주택관리사·민간자격은 법적 성격과 시험 구조가 달라 같은 잣대로 비교하지 않았습니다(표기만 나란히).
- 시험 일정·응시료는 2026-12-22 확인값입니다. 접수 전 시행기관 원문 확인이 필요합니다.

## 출처와 크레딧

- AI 추천 데이터: **GenRank.com** API v2 (한국어 에디션) — 모든 수치 옆/푸터에 `출처: GenRank.com` 표기. 전체 인덱스 재배포나 사이트 HTML 스크래핑 없음.
- 공식 자료: 한국산업인력공단 큐넷(Q-net) 공고 제2026-195호·제2026-229호·제2026-192호, 한국보건의료인국가시험원 제2026-127호, 법제처 노인복지법 시행규칙 별표 10의2, 국가평생교육진흥원·한국사회복지사협회, 한국데이터산업진흥원(데이터자격검정), 대한상공회의소, 한국세무사회, 삼일회계법인 — 22건 전체 링크는 `data/official/certs.json`.
- 글꼴: Noto Sans KR / Noto Serif KR / Noto Sans Mono KR (SIL Open Font License 1.1, 서브셋 재배포).
- 제작: 개인 출품작 《접수표》 2026.
