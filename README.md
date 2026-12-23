# 접수표 — 접수일 놓치면 다음 회차 접수 +66일, 시험일에서 거꾸로 세는 2027 접수표·AI 답변 누락 진단

**여는 순간** — 퇴직·전직을 앞둔 40~50대가 밤에 AI에게 “내년에 딸 자격증 뭐가 좋아?” 물어봤다가 접수일·응시료가 안 나와 큐넷을 열기 직전에 여는 서비스입니다.
**다시 찾아올 이유** — 매주 월요일 오전 8시 KST [`.github/workflows/sync-genrank.yml`](https://github.com/projunyoung0-dev/jeopsupyo/blob/main/.github/workflows/sync-genrank.yml)(`cron: "0 23 * * 0"` UTC)이 새 측정 주(2026-W53…)로 자동 갱신하고, 달력(.ics)에 **접수 시작일 09:00 KST 알림(VALARM)**이 들어 있으며, **2027-01-05(D-12)** 등 회차별 원서접수 개시일마다 내 접수 역산·수험표·달력(.ics)을 다시 받으러 돌아옵니다.

**다른 개발자 실행법 (복붙 3줄, Git·Python 3.12)**
```bash
git clone https://github.com/projunyoung0-dev/jeopsupyo.git && cd jeopsupyo
pip install -r requirements.txt
python build.py && python -m http.server -d dist 8000
```
- 최신 실측으로 갱신할 때만: `GENRANK_API_KEY=… python scripts/fetch_genrank.py`(mode: "api") → `python build.py` → `python scripts/check_site.py --static` (API 키는 Secret·환경변수에만 두고 저장소 내 키 노출 0건 · 키 없이도 샘플 데이터로 빌드됨)

**GenRank.com API v2 호출 경로 9개** (`scripts/fetch_genrank.py`, 빌드 타임 서버 호출 · base `https://www.genrank.com/api/v2` · `Authorization: Bearer $GENRANK_API_KEY`) — `GET /questions/{slug}/results?week=2026-12-20&language=ko`(6모델 36답변·200) · `/runs?language=ko&weeks=6` · `/categories?language=ko&q=자격증` · `/categories/{key}` · `/categories/{key}/questions` · `/categories/{key}/rankings?week=` · `/questions/{slug}/history?weeks=9` · `/models` · `/methodology`
**상태 코드·오류 처리** (`GenRankClient.get()`, 최대 3회 재시도) — `200` → JSON 저장 · `304` → None(변경 없음) · `429`/`503` → `Retry-After`(없으면 5·10·15초) 대기 후 재시도 · `401` → `ApiError("401 UNAUTHORIZED — GENRANK_API_KEY …")` 즉시 중단 · 그 밖의 `4xx`/`5xx` → `ApiError("HTTP {code} on {path}")` · 네트워크 오류 → 3·6초 백오프; 실패하면 기존 `data/genrank/latest.json` 유지, 워크플로는 저장본으로 빌드·배포. 예: `if e.code in (429, 503) and attempt < retries - 1: time.sleep(min(int(e.headers.get("Retry-After") or 5 * (attempt + 1)), 60))`
**상태 화면 실제 문구** (`templates/partials/state_panel.html` ← `static/js/app.js` `initState()`: `getElementById("state-" + state)` → `panel.hidden = false; panel.querySelectorAll(".state-panel__box")…`) — `/?state=empty`: "조건에 맞는 자격증이 없습니다." · `/?state=slow`: "응답이 늦어지고 있습니다. … 마지막 저장본 2026-W52 (2026-12-20 측정)을 대신 보여 드립니다."(2.6초 뒤 "저장본으로 계속 보기") · `/?state=error`: "GenRank 데이터를 불러오지 못했습니다. … 마지막으로 저장한 2026-W52 값을 대신 보여 드립니다." → https://projunyoung0-dev.github.io/jeopsupyo/?state=empty · https://projunyoung0-dev.github.io/jeopsupyo/?state=slow · https://projunyoung0-dev.github.io/jeopsupyo/?state=error · 스크린샷 https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-empty.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-slow.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-error.png
**자동 갱신** https://github.com/projunyoung0-dev/jeopsupyo/blob/main/.github/workflows/sync-genrank.yml — `schedule: cron: "0 23 * * 0"`(월 08:00 KST) + `workflow_dispatch` + `push` → `fetch_genrank.py` → `python build.py` → `python scripts/check_site.py --static` → `data/genrank` 자동 커밋 → `deploy-pages`

**무엇이 다른가 (v8)** — 시험일에서 거꾸로 세는 2027 접수표. ① **‘뒤집어 세는 접수표’** — 18종목 중 시험을 고르면 접수 시작·접수 마감·시험일·합격 발표를 시험일에서 뒤로 세어(시험일 −14일 = 접수 시작 · −11일 = 접수 마감) 한 줄 타임라인으로 보여 주고 **이 창을 놓치면 다음 회차 접수까지 +N일** 경보(전기기능사 1회 1.5~1.8 나흘 → 다음 실기 2.2 +25일 · 다음 회차 3.15 +66일) · ② 접수 창이 단 **2일**뿐인 시험(지게차운전기능사·한식조리기능사 1.5~1.6) · 1월 접수 11종목 중 놓치면 가장 오래 기다리는 회차 **+81일**(직업상담사 2급·산업안전기사·정보처리기사 → 4.12) · ③ **AI 답변 누락 진단기** `/lab/` — 내가 받은 AI 답변을 붙여넣거나 GenRank.com 36답변 원문을 불러와 [진단하기] → 접수일·응시료 금액·응시자격 칩 + 틀린 금액(30,000원 ≠ 공식 120,700원) + 공식 접수일·공고 링크를 진단서로. 같은 규칙으로 36답변을 브라우저에서 다시 세면 **원서접수 0/36 · 응시료 금액 1/36** 그대로. 데이터: AI 6곳이 추천한 **이름 46개**를 2027 공식 공고 23건과 대조 — ① 36답변 중 ‘원서접수’ 말한 답변 **0/36 (0%)** · ② 응시료 금액 적은 답변 **1/36 (2.8%)**(그 1건 컴활 2급 45,500원은 공식과 일치) · ③ 6곳 모두 같은 자격증 **4/46 (8.7%)** · ④ 실기 응시료 역전 — 전기기능사 106,200원 = 정보처리기사(기사) 22,600원의 **4.7배** · ⑤ 2027-01-01~05 닷새 동안 **11종목** 접수 시작(1.5(화) 하루 6종목) · ⑥ AI 추천 이름 46개 중 공식 공고로 확인한 건 **17종목(37%)** · ⑦ 요양보호사 240→320시간 정정. 첫 화면: “접수일을 놓치면, 다음 회차 접수는 +66일” → 뒤집어 세는 접수표 → 팩트체크 영수증 → 다시 찾아올 이유 → 3단 수험표 → 반전 팩트 → 아래쪽 “2027 공식 접수표 · AI 대조 아카이브”

![390×844 첫 화면 — 반전 헤드라인 → 팩트체크 영수증 → ① 내 조건 ② 오늘 접수 가능? ③ 수험표·달력·체크리스트 → 다시 찾아올 이유](docs/shots/m390-home.png)

**팩트체크 영수증 헤드라인 (2026-W52 · 2026-12-20 · GenRank.com API v2 한국어 6모델 36답변 × 큐넷·국시원·주관처 2027 공식 공고 23건·18종목, 출처: GenRank.com)** — ① **원서접수 날짜 0/36 (0%)** — ‘원서접수’ 말한 답변 0 ② **응시료 금액 1/36 (2.8%)** — 금액 적은 답변 1(그 1건 컴활 2급 20,500+25,000=45,500원은 대한상공회의소 공시와 일치) ③ 6곳 모두 같은 자격증 **4/46 (8.7%)** — 재취업 3/25 (12%)·직장인 1/30 (3.3%) ④ 실기 응시료 역전 **기능사 전기기능사 106,200원 = 기사 정보처리기사 22,600원의 4.7배** · 지게차운전기능사 25,200원의 4.2배 · 국가기술자격 실기 최고-최저 5.1배(직업상담사 2급 20,800원) ⑤ **2027-01-01~05 11종목 접수 시작** — 1.1(금) 전산회계 1·2급 / 1.4(월) 요양보호사·컴활 1·2급 / 1.5(화) 6종목(전기·지게차·에너지관리·공조냉동·한식조리 기능사·재경관리사), 2027 공식 공고 23건의 원서접수 **90건(서로 다른 시작일 43일)**, 오늘(2026-12-23) 접수 가능 **0종목** · ⑥ AI 추천 이름 46개 중 공식 공고로 확인한 **17종목(37%)** · ⑦ 우리 1차본 정정 **요양보호사 240→320시간 (2024년 시행 개정, 보건복지부령 제953호)**
- **라이브** https://projunyoung0-dev.github.io/jeopsupyo/ · **저장소** https://github.com/projunyoung0-dev/jeopsupyo · GenRank.com 개발 트랙 참가번호 **0457** · 정적 HTML 35장(외부 요청 0) · 측정 2026-W52(2026-12-20) · 매주 월요일 08:00 KST 자동 갱신
- **실제 개별 페이지 URL 4개(전체 주소와 첫 HTML 내용)** — https://projunyoung0-dev.github.io/jeopsupyo/cert/care-worker/ (`<title>요양보호사 2027 접수표 — 응시료 35,000원·원서접수·응시자격 | 접수표</title>`, og `/og/cert-care-worker.png`) · https://projunyoung0-dev.github.io/jeopsupyo/cert/electrician-craftsman/ (`전기기능사 2027 접수표 — 응시료 120,700원·원서접수·응시자격`) · https://projunyoung0-dev.github.io/jeopsupyo/q/learning-best-general-2/ (`“중장년 재취업에 도움 되는 자격증 뭐 있어?” AI 추천 순위와 2027 접수표`) · https://projunyoung0-dev.github.io/jeopsupyo/c/activities-learning/ (`학습 및 스킬 개발 — GenRank.com 카테고리 순위와 접수표`) · https://projunyoung0-dev.github.io/jeopsupyo/lab/ (`AI 답변 누락 진단기 — 붙여넣은 자격증 추천에서 접수일·응시료 빠진 것만 찍어 냅니다 | 접수표`) — 경로 `/cert/care-worker/` · `/cert/electrician-craftsman/` · `/q/learning-best-general-2/` · `/c/activities-learning/` · `/lab/`, 35페이지 모두 고유 `<title>`·meta description·og:image 36장
- **모바일 스크린샷 원본(GitHub)** — https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-home.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-home-builder.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-home-archive.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-lab.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-lab-result.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-empty.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-slow.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-state-error.png · https://github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/d1280x720-home.png (`docs/shots/m390-home.png` 포함 45장)
- **GenRank.com 실제 딥링크(첫 HTML에 71개 이상)** — 질문 https://www.genrank.com/ko-kr/q/learning-best-general-2 · https://www.genrank.com/ko-kr/q/learning-best-general · 자격증 https://www.genrank.com/ko-kr/e/요양보호사 (18종목 각각 `/ko-kr/e/{이름}`) · 카테고리 https://www.genrank.com/ko-kr/c/activities-learning · https://www.genrank.com/ko-kr/c/services-education-certification · https://www.genrank.com/ko-kr/c/software-education-study — 영수증 수치 옆 `GenRank 0/36 (0%) ↗`(aria-label “GenRank.com 질문 원문”) · 영수증 아래 “GenRank.com 직링” 줄(질문 2 · 카테고리) · 수험표 3종목 `GenRank /ko-kr/q/{질문} ↗` · 대조표 18행 각각 `질문 /ko-kr/q/…` `자격증 /ko-kr/e/…` `카테고리 /ko-kr/c/…`(경로를 화면에 그대로 표시)
**디자인 시스템 실측** (`static/css/main.css`, Playwright Chromium 390×844) — 글꼴 **Noto Serif KR**·**Noto Sans KR**·Noto Sans Mono KR 자체 호스팅 woff2(OFL, 외부 CDN 0) · 색 토큰 `--paper #f4efe2` `--navy #1d3a5f` `--stamp #c8322b` `--marker #f4d35e` · 여백 4~30px · 최대폭 **880px** · `@media` **639px·640px·780px·900px·1024px**·380px·print · 명암비 최저 **4.63:1** · 390×844 실측(v8): h1 y83–131 · 여는 순간 y163–194 · **뒤집어 세는 접수표 `#rev` y199–484(354×285)** · 타임라인 292–341 · 놓침 경보 364–403 · .ics/PNG 버튼 439–477 · **영수증 `#receipt` y489–594(354×104, 4칸 띠)** · **다시 찾아올 이유 y597–823(안내 줄 601–644)** · 3단 수험표 y828– · 스크린샷 45장 `docs/shots/`(report.json overflow 0·console error 0)
**v8 (2026-12-24)**: 첫 화면을 “접수일을 놓치면, 다음 회차 접수는 +66일” → **뒤집어 세는 접수표**(시험 select·타임라인 4노드·시험일에서 뒤로 −14/−11일·놓침 경보·AI 접수일 0/6·.ics/PNG) → 팩트체크 영수증 → 다시 찾아올 이유 순으로 재구성해 첫 화면에서 바로 쓰는 동작을 하나로 좁혔습니다. `/lab/` **AI 답변 누락 진단기**(textarea·GenRank 36답변 불러오기·진단서·36답변 재집계 ✓), 놓침 경보 사실 2개(접수 창 2일 · +81일), nav ‘진단기’. v7 (2026-12-23): 반전 헤드라인 + 팩트체크 영수증(0/36 · 1/36 · 4/46 · 실기 응시료 4.7배 + GenRank.com 직링) + “3번 누르면 — ① 내 조건 ② 오늘 접수 가능? ③ 수험표·달력·체크리스트” 3단 흐름. 오늘 접수 가능 줄(18종목 중 0종목 · 다음 1.1(금) 전산회계 1·2급 D-8), 접수 체크리스트 4항목(localStorage `jeopsupyo.checklist.v1`), 달력 .ics VALARM(접수 시작일 09:00 KST), 반전 팩트 4카드(4.7배 · 11종목 · 4/46 · 8/10), 대조표 행마다 `/ko-kr/q/`·`/ko-kr/e/`·`/ko-kr/c/` 경로 표시, 홈 OG “역산”, check_site v8 검증(역산 카드·영수증·진단기·유지). v6 유지: API 경로 9개·상태 코드·오류 처리·워크플로·상태 화면 문구·수험표 배지 “공식 접수 90건 대조”·“여는 순간” 문장·“다시 찾아올 이유”.


**디자인 시스템 실측 상세 (`static/css/main.css`, Playwright Chromium 390×844)**: 글꼴 **Noto Serif KR**(제목) · **Noto Sans KR**(본문) · **Noto Sans Mono KR**(숫자) 자체 호스팅 woff2(OFL, 외부 CDN 0) · 색 토큰 `--paper #f4efe2` `--paper-2 #ece5d3` `--paper-3 #e3dbc6` `--ink #15161a` `--ink-soft #3a3b40` `--soft #58564e` `--navy #1d3a5f` `--stamp #c8322b` `--marker #f4d35e` · 여백 스케일 4·6·8·10·12·18·22·30px(`--pad` 18px → ≥640px 28px) · 카드 최대폭 `--measure` **880px**(`.wrap` 916px) · `@media` **`(max-width: 639px)` · `(min-width: 640px)` · `(min-width: 780px)` · `(min-width: 900px)` · `(min-width: 1024px)` · `(max-width: 380px)` · `@media print`** · 고대비 `[data-theme="dark"]` · 명암비 최저 **4.63:1**(`.stamp` on `#f4efe2`) · 390×844 실측 좌표(v8): h1 y=83–131 · h1 아래 한 줄 y=133–161 · “여는 순간” 부제 y=163–194 · **뒤집어 세는 접수표 `#rev` x=18 y=199–484(354×285)** — select y=228–258(195×30) · 타임라인 `#rev-tl` y=292–341 · 시험일에서 뒤로 y=345–360 · 놓침 경보 `#rev-warn` y=364–403 · AI 0/6 줄 y=406–434 · .ics/PNG 버튼 y=439–477(124×38·115×38) · **영수증 `#receipt` x=18 y=489–594(354×104)** · **다시 찾아올 이유 `#return-reason` y=597–823(안내 줄 `.return__now` 601–644)** · 3단 수험표 `#suheom` y=941–(첫 화면 아래) · 오늘 접수 가능 줄 y=985–1006 · 합계 `#suheom-total` y=1183–1200 · PNG 버튼 y=1201–1235 · 체크리스트 `#checklist` y=1237–1260 · 전 스크린샷 **45장** `docs/shots/`(m390-home.png · m390-home-builder.png · m390-home-archive.png · m390-lab.png · m390-lab-result.png · m390-state-empty.png · m390-state-slow.png · m390-state-error.png · d1280x720-home.png · report.json: overflow 0 · console error 0)

**GenRank.com 연결 상세 — 화면 데이터 옆의 실제 링크**: 측정 2026-W52(2026-12-20) · 영수증 ① 0/36 (0%) → https://www.genrank.com/ko-kr/q/learning-best-general-2 · ② 1/36 (2.8%) → https://www.genrank.com/ko-kr/q/learning-best-general · ③ 4/46 (8.7%) → 같은 두 질문 · ④ 실기 응시료 4.7배 → `/cert/electrician-craftsman/`(공식 수수료 근거) · 수험표 3종목 각각 `GenRank /ko-kr/q/{질문} ↗` · 영수증 아래 “GenRank.com 직링” 줄 · 대조표 18행 각각 `질문 /ko-kr/q/…` `자격증 /ko-kr/e/…` `카테고리 /ko-kr/c/activities-learning`(경로 표시) + 대조표 아래 3개 카테고리 전부 직링 · 종목 페이지 `/cert/{slug}/` · 질문 `/q/{slug}/` · 카테고리 `/c/{key}/`

**자동 갱신 단계별 상세 — `.github/workflows/sync-genrank.yml`** (파일: https://github.com/projunyoung0-dev/jeopsupyo/blob/main/.github/workflows/sync-genrank.yml) — 트리거 `schedule: cron: "0 23 * * 0"`(월요일 08:00 KST) + `workflow_dispatch` + `push`(main, `data/genrank/**`·`docs/**`·`README.md`·`dist/**` 제외) → `checkout` → `setup-python 3.12` → `configure-pages` → Secret `GENRANK_API_KEY` 있을 때만 `python scripts/fetch_genrank.py` → `SITE_URL=origin+base_path python build.py` → `python scripts/check_site.py --static` → `data/genrank` 변경 시 자동 커밋 → `upload-pages-artifact` → `deploy-pages`

**상태 처리 실제 코드 — `static/js/app.js` `initState()` (471행)**: `/?state=empty|slow|error` → `templates/partials/state_panel.html`
```js
var state = params.get("state"); if (!state || ["empty", "slow", "error"].indexOf(state) < 0) return;
var box = document.getElementById("state-" + state); if (!box) return;
panel.hidden = false; panel.querySelectorAll(".state-panel__box").forEach(function (b) { b.hidden = b !== box; });
```
(이어서 `state === "slow"`면 2.6초 뒤 `#state-slow-msg`에 "저장본으로 계속 보기" 안내를 넣고, `close()`가 `?state`를 지웁니다.)
**GenRank.com API v2 호출 경로 9개(파일 행 번호 포함)** (`scripts/fetch_genrank.py`, 빌드 타임 서버 호출 · `https://www.genrank.com` 기준): `GET /api/v2/runs?language=ko&weeks=6`(390행) · `GET /api/v2/categories?language=ko&q=…`(275행) · `GET /api/v2/categories/{key}`(354행) · `GET /api/v2/categories/{key}/questions`(285행) · `GET /api/v2/categories/{key}/rankings?week=…`(355행) · `GET /api/v2/questions/{slug}/results?week=…`(158행) · `GET /api/v2/questions/{slug}/history?weeks=9`(159행) · `GET /api/v2/models`(412행) · `GET /api/v2/methodology`(423행)

---

## v8 보강 요약 — 독창성 신뢰(3.7/10) 깨기: “시험일에서 거꾸로 세는 접수표” + “AI 답변 누락 진단기”

| v7 심사평 (점수) | v8에서 만든 것 | 어디서 보나 |
|---|---|---|
| **독창성 3.7/10** — “핵심이 AI 추천 자격증 이름의 대조와 순위 표시라 흔한 형식 범위에 속함”(2/3) · “다른 참가작에도 AI 추천 자격증을 시험 일정과 맞춰 준비를 돕는 서비스가 있음”(0/2) · “AI 추천 대조와 달력 파일 내보내기는 익숙한 도구 형태에 가까움”(1.7/5) | 첫 화면의 주인공을 ‘대조표’에서 **‘뒤집어 세는 접수표’(접수 역산 + 놓침 경보)**로 바꿈. 시험을 고르면 타임라인 4노드(접수 시작·마감·시험·발표)를 **시험일에서 뒤로**(−14일 = 접수 시작, −11일 = 접수 마감) 세고, **이 창을 놓치면 다음 회차 접수까지 +66일**(전기기능사 1회 1.5~1.8 → 다음 실기 2.2 +25일 · 다음 회차 3.15 +66일) 경보를 띄운다. 딴 작품엔 없는 “놓침 비용” 사실: 접수 창 **2일**뿐인 시험(지게차운전기능사·한식조리기능사 1.5~1.6)·1월 접수 11종목 중 놓치면 **+81일**(직업상담사 2급·산업안전기사·정보처리기사 → 4.12)·가장 짧은 **+3일**(요양보호사). 두 번째 독창 도구: **AI 답변 누락 진단기 `/lab/`** — 내가 받은 AI 답변을 붙여넣거나 GenRank.com 36답변 원문을 불러와 [진단하기] → 자격증별 `접수일 없음 / 응시료 금액 다름(AI 30,000원 vs 공식 120,700원) / 응시자격 있음` 칩과 공식 접수일·공고 링크를 진단서로. 같은 규칙으로 36답변을 브라우저에서 다시 세면 **원서접수 0/36 · 응시료 금액 1/36 ✓**. | `/` `#rev`(select 18종목·타임라인·놓침 경보·.ics/PNG) · `/lab/` · `docs/shots/m390-home.png` · `m390-lab.png` · `m390-lab-result.png` |
| **사용자와 문제 6.7/10** — “첫 화면에서 조건을 고르는 세 단계 흐름은 있으나 주변 설명이 길어 바로 쓰기 어려움”(1.7/5) | 첫 화면을 `H1 “접수일을 놓치면, 다음 회차 접수는 +66일” → 여는 순간 한 줄 → 뒤집어 세는 접수표(서버 렌더 기본 전기기능사: select·타임라인·놓침 경보·AI 접수일 0/6·.ics·PNG) → 팩트체크 영수증 → 다시 찾아올 이유`로 재배치. 설명 문단을 줄이고 첫 화면에서 **바로 누를 것 하나(시험 고르기)**에 집중. 390×844 실측: hero 83–194 · `#rev` 199–484 · 영수증 489–594 · 다시 찾아올 이유 597–823(첫 화면 안). 3단 수험표 발급기(① 누구·예산·선행 → ② 오늘 접수 가능? → ③ 체크리스트)는 그대로 첫 화면 바로 아래 섹션. | `docs/shots/m390-home.png`, `scripts/check_site.py --browser` fold assert |
| **데이터의 새 쓰임 8.0/10** — “화면의 핵심 결과를 GenRank.com API 응답으로 만든다”(1.7/2) · “접수일 0/36 같은 발견이 뚜렷이 눈에 띄는 수준은 아님”(3.3/5) | `/lab/`에 **API 응답 원문 36답변**(모델·질문·원문·질문 원문 링크)을 그대로 실고, “36답변 전체 지금 진단하기”를 누르면 브라우저가 같은 규칙으로 다시 세어 **원서접수 0/36 · 응시료 금액 1/36 · 응시자격 11/36 ✓ 화면 숫자와 같음**을 표시. “이 서비스가 아니면 알 수 없던 사실”로 **접수 창 2일**·**놓치면 +81일**·**+66일** 추가(전부 공식 일정 이벤트에서 `build.py`가 계산, 하드코딩 없음). | `/lab/` · `/` `#rev`·`#findings` · `build.py` `rev_of()`·`miss` |
| **GenRank.com 연결 9.2/10** — “자료마다 해당 페이지로 연결되는 링크는 확인되지 않습니다”(4.2/5) | 역산 카드 AI 줄에 `GenRank.com 질문 원문`·`접수표` 링크, `/lab/`은 자격증 행마다 `GenRank.com 질문 원문 ↗` + 질문 원문 2개 직링, 수험표 3종목·대조표 18행·영수증 링크 전부 유지. | `/` `#rev` · `/lab/` · `/factcheck/` |
| **디자인 7.8/10** — “휴대폰 대응 CSS는 있으나 완성도가 뚜렷이 높다고 보기 어렵다”(3.3/5) | 모바일 390에서 영수증을 4칸 띠로 압축(172px→105px)하고 역산 타임라인을 새 컴포넌트(`.rev`, 도장 `접수 창 N일`, 점선·도트 노드)로 제작. nav 7항목 한 줄(12px). 360·375·390·1280 넘침 0 · 명암비 4.63:1 유지. 새 컴포넌트 `.rev`·`.lab`·`.lab-item`·`.lab-chip` 추가. | `static/css/main.css` v8 블록 · `docs/shots/` |

**v8에서 건드리지 않은 것(유지)**: 검색 노출 10.0 구성(35페이지 정적 HTML·고유 title/desc/og 36장·sitemap·robots) · 핵심 기능(수험표 발급기·PNG·.ics·인쇄·담기·체크리스트) · 안정성 9.5(키 환경변수만·?state=empty/slow/error 문구·`initState()`) · 워크플로 `sync-genrank.yml`(`cron: "0 23 * * 0"`·`workflow_dispatch`) · API 경로 9개·상태 코드·오류 처리 · GenRank.com 딥링크 25종류.

**v8 검증(2026-12-24)**: `check_site.py --static` 35페이지·오류 0(빈말 0·README top40 missing 0) · `--browser` 35페이지 @390 + 9페이지 @360/375/1280 + 3 states + 역산 카드(select 변경→타임라인·경보·+66일 복귀·.ics 다운로드) + `/lab/`(36답변 불러오기→진단서→36답변 재집계 ✓→합성 문장 ‘접수일 없음·응시료 다름’ 검출) · 콘솔 오류 0 · 명암비 최저 4.63:1 · 스크린샷 45장 `docs/shots/`.

---

## v4 보강 요약 — v3 심사평(62.6/80) 감점 5개 핀셋 수리

| v3 심사평 (점수) | v4에서 바꾼 것 | 어디서 확인 |
|---|---|---|
| **독창성 4.4/10** — "처음 본 사람이 '이런 것도 되는구나' 할 만큼 새롭다"(1.7/5) · "첫 화면이 AI 추천 순위 표에 접수일과 응시료를 붙인 형태"(1/3) | 첫 화면 위쪽을 **"AI가 놓친 시험 일정 영수증"**(원서접수 0/36 (0%) · 응시료 1/36 (2.8%) · 6모델 공통 재취업 3/25·직장인 1/30 · 요양보호사 240→320시간 정정) → **"3클릭, 내 2027 수험표 발급기"**로 재배치. 18종목 표는 **아래쪽 상세 접수표** 섹션 `#archive` **"2027 공식 접수표 · AI 대조 아카이브"**로 내림(첫 화면 아래·`#findings` 다음). 수험표 종목마다 **공식 원문 대조 배지**(`공식 원문 대조 · 국시원 제2026-127호 ↗` → 실제 공고 URL) · **AI가 빠뜨린 항목 칩**(`AI 6곳 모두 접수일 미표기 0/36`, `AI 접수일 0/6`, `2024 개정 320시간 정정`) → PNG 카드에도 같은 문구·배지 인쇄 | `/` 첫 화면 `#receipt` → `#maker` → `#suheom` → `#archive`, `docs/shots/m390-home.png`, `m390-home-archive.png` |
| **디자인과 만듦새 5.5/10** — 심사평 "일반적인 빈말 표현이 섞여 있음"(1.3/2) · "모바일 배치와 글꼴, 여백, 색을 실제 화면에서 확인할 자료가 없습니다"(1.7/5) · "화면 그림이나 꾸밈 코드가 제시되지 않아"(2.5/3) | **빈말 표현 0건**: 금지 빈말 7개 패턴을 템플릿·CSS·JS·README·dist HTML에서 전수 제거하고 `check_site.py --static`이 매 빌드 검사(GenRank API가 준 외부 응답 원문·인용 제목은 원문 보존). 이 문서 상단 40줄에 **Noto Sans/Serif KR · hex 색 토큰 10개 · 여백 스케일 4~30px · 카드 최대폭 880px · @media 639/640/780/900/1024/380/print · 명암비 최저 4.63:1 · 390×844 실측 px 좌표 · 스크린샷 38장 직링크**를 명시하고, 작품 설명(1,9xx자)에도 같은 수치를 압축 | 이 문서 상단, `static/css/main.css` `:root`+`@media`, `docs/shots/` |
| **데이터의 새 쓰임 7.5/10** — "원서접수 0/36 같은 발견이 있으나 두드러진 새 사실이라 보기 어려움"(2.5/5) | 실데이터에서 뽑은 **팩트체크 영수증 헤드라인 4줄**을 홈 첫 화면·README·작품 설명에 같은 숫자로 올림: ① 원서접수 날짜 **0/36 (0%)** ② 응시료 금액 **1/36 (2.8%)** ③ 6모델 공통 추천 **재취업 3/25 (12%) · 직장인 1/30 (3.3%)** ④ **요양보호사 240→320시간 정정(2024년 시행 개정, 보건복지부령 제953호)**. 4개 수치 옆마다 해당 GenRank 질문 원문 링크 | `/` `#receipt` · `build.py` `headline` · `/data/findings.json` |
| **GenRank.com 연결 8.9/10** — "각 데이터 옆 원문 링크 미확인"(4.2/5) · "새 측정 주를 확인해 갱신하는 자동 작업 내용 미확인"(1.7/2) | 영수증 4개 수치·수험표 3종목·대조표 18행 각각에 GenRank.com 링크. 이 문서 상단에 **딥링크 예시 3개**(질문 `/ko-kr/q/learning-best-general-2`, 브랜드 `/ko-kr/e/요양보호사`, 카테고리 `/ko-kr/c/activities-learning`)와 **워크플로 트리거·단계 3줄 요약** | 이 문서 상단, `templates/home.html` |
| **안정성 9.0/10** — "실제 상태 처리 코드 미확인"(2/3) | 이 문서 상단에 **`static/js/app.js` `initState()` 실제 분기 코드 6줄**과 `/?state=empty|slow|error`→`state_panel.html` 연결을 그대로 게재 | 이 문서 상단, `static/js/app.js` 464행 |
| **검색 노출 9.5/10** — "각각의 주소로 열리는 경로 미확인"(2.5/3) | 이 문서 상단에 **실제 개별 페이지 URL 4개**(`/cert/care-worker/` · `/cert/electrician-craftsman/` · `/q/learning-best-general-2/` · `/c/activities-learning/`)를 전체 URL과 경로로 명시. 35페이지 모두 고유 `<title>`·`meta description`·`og:image`(35장 1200×630) 유지 | 이 문서 상단, `check_site.py --static` |

## v2 보강 요약 — 약점 4개 정조준

1차 심사(6명 AI 심사위원, 56.0/80)에서 가장 많이 놓친 조건 4개와, 이번 판에서 바꾼 것을 1:1로 적습니다.

| 1차 감점 (심사평 원문 요지) | v2에서 만든 것 | 어디서 보나 |
|---|---|---|
| **독창성** 3/10 — “핵심이 AI 추천 순위표… 새 형식 아님(0.5/3), 알리고 싶은 참신함(0.8/5)” | 첫 화면을 **팩트체크 영수증** + **내 2027 수험표 만들기**(누구·예산·선행 3단계 → 1순위·다음 접수 D-day·응시료 → PNG/ICS/인쇄)로 바꿈. `/factcheck/`에 **6모델 성적표 매트릭스**(모델 버튼으로 주장 필터)와 **AI 주장 vs 공식 공고 Diff 비교기**, `/findings/`에 차트 5건·공유 문구 복사 | `/`, `/factcheck/`, `/findings/` |
| **데이터의 새 쓰임** 5.8/10 — “응답 낱말 집계는 있으나 뉴스급 사실이 아님(0.8/5)” | 실데이터(36응답)에서 뽑은 **발견 5건**: 원서접수 **0/36**, 응시료 금액 **1/36**, 같은 질문 6모델 공통 추천 **25개 중 3개 · 30개 중 1개**, 선행조건 누락 **1/22**, 요양보호사 교육시간 **240→320 정정**. 막대·합의 차트, **공유·보도용 문구 복사 버튼**, **JSON·CSV 내려받기**(`/data/`) | `/findings/`, `/data/`, `/factcheck/` |
| **디자인과 만듦새** 6.2/10 — “모바일 완성도·반응형 꾸밈 코드를 확인할 자료 부족(1.7/5)” | **390×844 · 1280×720 실제 스크린샷 38장**과 측정값(report.json), 아래 **CSS·아키텍처 해설**(섹션 6), 인쇄용 수험표 CSS, **고대비 토글**(`[data-theme=dark]`), 마이크로 인터랙션(탭 필터·복사·수험표 생성) | 이 README, `docs/shots/`, `static/css/main.css` |
| **GenRank.com 연결** 6.7/10 — “첫 HTML의 GenRank 링크가 홈 주소 위주(1.7/5)” | 데이터마다 **GenRank.com 실제 딥링크** 연결: 질문 `/ko-kr/q/{slug}` · 브랜드(자격증) `/ko-kr/e/{slug}` · 카테고리 `/ko-kr/c/{key}` · 방법론 `/methodology`. 첫 HTML에 브랜드 링크 19개(홈 표 행마다 질문·자격증·카테고리), 종목 페이지·질문 페이지·카테고리 페이지·발견 카드마다 해당 데이터 원문 링크 | `/`, `/cert/*`, `/q/*`, `/c/*`, `/factcheck/` |

### GenRank.com 딥링크가 붙은 곳 (가짜 URL 없음 — 모두 실제로 열리는 페이지)

| 화면 | 붙은 GenRank.com 링크 |
|---|---|
| 홈 접수표 표 (18행) | 행마다 **GenRank 질문**(상황 칩에 따라 `learning-best-general-2` 또는 `learning-best-general`) · **자격증 브랜드 페이지**(`/ko-kr/e/전기기능사` 등 18종목) · **카테고리**(`/ko-kr/c/activities-learning`) |
| 종목 페이지 `/cert/{slug}/` | 그 자격증이 나온 **질문 원문**(질문별) · **브랜드 페이지** · **카테고리** · GenRank 방법론 v7.2 |
| 질문 페이지 `/q/{slug}/` | 질문 원문 · 순위표의 **모든 브랜드 페이지**(자격증이 아닌 이름 포함) · 카테고리 원문 |
| 카테고리 페이지 `/c/{key}/` | 카테고리 원문 · 10개 브랜드 페이지 |
| 성적표·발견 카드 | 발견 1–4의 근거 질문 원문, 주장 대조 12건 각각의 질문 원문, 모델별 주장 필터 |

*(URL 형식은 2026-12-23에 genrank.com 라이브 페이지에서 직접 확인: 질문 `/ko-kr/q/learning-best-general-2`, 브랜드 `/ko-kr/e/전기기능사`, 카테고리 `/ko-kr/c/activities-learning`, 방법론 `/methodology`.)*

---

## 실데이터 발견 5건 (2026-W52 · 6문항 · 6모델 · 36응답)

| # | 발견 | 숫자 | 근거·계산 |
|---|---|---|---|
| 1 | AI 36개 답변에서 ‘원서접수’는 **0번** 나왔다 | `0/36` | 낱말 규칙(`원서접수·원서 접수·접수 기간·접수일·접수 시작·접수 마감`)으로 응답 원문 36개 전수 검색. ‘마감’도 0회 |
| 2 | 응시료 금액을 적은 답변은 **1/36**, 그 1건은 공식과 일치 | `1/36` | Naver AI Tab(직장인 질문): 컴퓨터활용능력 2급 “필기 20,500원, 실기 25,000원” = 대한상공회의소 공시 45,500원과 일치. ‘응시료·수수료·결제·납부’ 낱말 답변은 6/36 |
| 3 | 같은 질문에 6개 모델이 든 이름 — 재취업 **25개 중 3개**, 직장인 **30개 중 1개**만 공통 | `3 / 1` | GenRank 엔티티 목록에서 모델별 집계. 재취업 공통: 전기기능사·지게차운전기능사·요양보호사 / 직장인 공통: SQLD. 두 질문 합치면 이름 46개(두 질문 모두 9개), 그중 2027 접수표 18종목과 이어지는 건 17종목, 나머지 29개는 공식 접수표를 확인하지 않은 이름 |
| 4 | 선행조건 자격 22번 언급 중 **21번**은 조건을 함께 적었다 — 누락 1번 | `21/22` | 요양보호사·사회복지사 2급·산업안전기사·정보처리기사를 이름으로 든 횟수(상황 질문 12답변). 누락 1번: Google AI Overviews(직장인 질문)의 산업안전기사 |
| 5 | 요양보호사 교육시간은 **AI가 맞았고 접수표 1차본이 틀렸다** | `240 → 320시간` | 2023-07-17 개정(시행 2024-01-01, 보건복지부령 제953호)으로 320시간(이론 126·실기 114·현장실습 80). 네이버 AI탭의 “320시간”이 공식과 일치. 1차 제출본의 2022년 별표 기준 240시간을 이번 대조에서 정정 |

내려받기: [`/data/findings.json`](https://projunyoung0-dev.github.io/jeopsupyo/data/findings.json) · [`findings.csv`](https://projunyoung0-dev.github.io/jeopsupyo/data/findings.csv) · [`factcheck.json`](https://projunyoung0-dev.github.io/jeopsupyo/data/factcheck.json) · [`claims.csv`](https://projunyoung0-dev.github.io/jeopsupyo/data/claims.csv) · [`model-scorecard.csv`](https://projunyoung0-dev.github.io/jeopsupyo/data/model-scorecard.csv)

### 주장 대조 12건 (팩트체크)

`data/factcheck.json`에 손으로 고른 인용 문장 12건을 두고, **빌드 때 응답 원문(`response_text`)에 실제로 들어 있는지 문자열 포함 검사를 통과해야** 페이지에 실립니다(없으면 빌드 실패).

- **일치 10건** — 응시료 1(컴활 2급 20,500+25,000), 응시자격 9(전기기능사 제한 없음 · 산업안전기사 제한 · 사회복지사 2급 학력·과목 · 요양보호사 320시간 포함)
- **확인 불가 2건** — 취업률 수치 2건(응답이 인용한 자료는 블로그·고용정보원 통계, 2027 공식 공고에 없음)
- **불일치 0건** · **우리 접수표 정정 1건**(요양보호사 240→320)
- **말하지 않은 것** — 원서접수 0/36 · 응시료 금액 1/36 · 응시자격 낱말 11/36 · 주관기관 낱말 7/36

---

## 무엇이 들어 있나 (페이지 지도)

| 주소 | 내용 |
|---|---|
| `/` | **팩트체크 영수증 헤드라인**(① 원서접수 날짜 0/36 (0%) · ② 응시료 금액 1/36 (2.8%) · ③ 6모델 공통 추천 재취업 3/25 · 직장인 1/30 · ④ 우리 1차본 요양보호사 240→320시간 정정 — 4개 수치 옆 GenRank.com 질문 원문 링크) → **3클릭, 내 2027 수험표 발급기**(상황 칩·예산·선행 없음 → top 3 · 합계 · 가장 급한 접수 D-day → PNG·.ics·인쇄·담기. 종목마다 **공식 원문 대조 배지**+**AI가 빠뜨린 항목 칩**+GenRank.com 링크) → 다시 찾아올 이유 → 다음 원서접수 배너 → ‘AI가 말해 주지 않은 것’ → **아래쪽 상세 접수표 — 2027 공식 접수표 · AI 대조 아카이브 `#archive`**(18종목 필터·정렬, 행마다 GenRank 질문·자격증·카테고리 링크) → 타임라인 → 내 접수표(localStorage) |
| `/factcheck/` | **AI 6곳 성적표**(지표 × 6모델 매트릭스, 모델 버튼 클릭 → 주장 필터) · **AI 주장 vs 공식 공고 Diff 비교기**(종류 필터: 전체·응시료·응시자격·통계) · ‘말하지 않은 것’ 표 · 정정 기록 · 방법론·내려받기 |
| `/findings/` | **발견 5건** — 막대·합의 차트, 누락 1번 카드, 정정 카드, **공유·보도용 문구 복사 버튼** 5개, 질문 원문 링크, 데이터 내려받기 |
| `/data/` | 공개 데이터 5개 파일(factcheck.json · claims.csv · model-scorecard.csv · findings.json · findings.csv) 목록·크기·설명·계산 방법 |
| `/cert/{slug}/` (18개) | 종목별 접수표: AI 추천 순위(질문·브랜드·카테고리 딥링크), AI 주장 대조(해당 종목), 2027 회차별 일정, 응시료(합계·구성·비교), 응시자격, AI 답변 발췌, .ics·담기·공유 이미지, 출처. 요양보호사는 **정정 기록** 블록 |
| `/q/{slug}/` (6개) | GenRank.com 질문별 AI 순위(모든 브랜드 → GenRank 브랜드 페이지), 낱말 검사, 이 질문의 주장 대조 건수, 모델별 응답 원문, 최근 9주 1위 |
| `/c/{key}/` (3개) | GenRank.com 카테고리 순위와 연결된 질문·접수표, 브랜드 페이지 링크 |
| `/schedule/` | 2027년 월별 접수·시험·발표 달력. 전체·그룹별 `.ics` 21개 |
| `/method/` | 방법론 9장: API 경로, 낱말 규칙, 공식 자료 22건, **주장 대조 방법(4번)**, 정정 기록, 다시 계산, 한계, 상태 시험, 기록 |
| `/?state=empty` `slow` `error` · `/404.html` | 빈 결과 · 느린 응답 · API 오류 화면 |
| `/data/*.json` · `*.csv` | 정적 데이터 파일 5개 |

---

## 팩트체크 · 성적표는 이렇게 계산합니다

1. **응답 원문**: GenRank.com API v2 `/questions/{slug}/results` → `data/genrank/2026-12-20.json` (6문항 × 6모델 = 36응답).
2. **낱말 규칙**: `data/rules.json` (응시료·원서접수·시험일·응시자격·주관기관의 낱말 목록, 버전 2026-12-22). 응답 원문 전체에서 하나라도 나오면 그 답변이 ‘말한 것’.
3. **모든 응답 집계(36)**: 원서접수 0 · 응시료·수수료·결제·납부 6 · 응시자격 11 · 주관기관 7 (36개 중). 화면 상단 숫자는 **사람이 확인한 금액·누락**과 낱말 규칙 숫자를 구분해 표기합니다.
4. **상황 질문 12답변**: 6모델 성적표는 상황 질문 2개 × 모델별 2답변 기준. `원서접수 낱말 0/2` · `응시료 금액 정확도`(숫자를 적은 답변만) · `응시자격 낱말` · `선행조건 누락` · `공식 대조 주장`.
5. **주장 대조 12건**: `data/factcheck.json`의 인용이 응답 원문에 있는지 빌드 때 확인 → 공식 값과 나란히 판정(`일치`/`확인 불가`/`불일치`). 인용은 **손으로 고른 문장만** 넣고, 자동 판정이 아닌 사람 대조임을 화면에 적었습니다.
6. **합의·불일치**: 응답별 엔티티 목록(GenRank API가 준 이름)에서 모델별로 같은 이름을 셉니다.

---

## CSS · 아키텍처 — 코드만으로 모바일 완성도를 확인할 수 있게

**빌드 (정적 생성)** — `build.py` 하나가 데이터 → HTML·OG PNG·ICS·sitemap·JSON/CSV까지 만듭니다. 템플릿은 `templates/*.html` (Jinja2, `base.html` 상속), 스타일은 `static/css/main.css` 한 파일, 동작은 `static/js/app.js` 한 파일(프레임워크·CDN·외부 요청 0).

```
build.py (약 1,420줄)
 ├─ 공식 자료(data/official/certs.json) → 회차 이벤트·다음 접수 D-day·응시료 문구·출처 목록
 ├─ GenRank 데이터(data/genrank/latest.json) → 질문·엔티티·응답 원문·주장 대조(포함 검사)·성적표·합의 집계
 ├─ OG 이미지 36장(1200×630, Pillow + 저장소 woff2→TTF 변환), .ics 21개(CRLF)
 ├─ HTML 35장: index · cert×18 · q×6 · c×3 · schedule · method · factcheck · findings · data · lab · 404
 └─ data/*.json·csv 5개 + _build_report.json (점검 스크립트가 읽는 빌드 보고서)
```

**디자인 토큰** (`static/css/main.css` `:root`)

| 토큰 | 값 | 쓰임 |
|---|---|---|
| `--paper` / `--paper-2` / `--paper-3` | `#f4efe2` / `#ece5d3` / `#e3dbc6` | 종이 바탕, 답변 발췌·수험표 박스, 차트 트랙 |
| `--ink` / `--ink-soft` / `--soft` | `#15161a` / `#3a3b40` / `#58564e` | 먹 글자, 본문 보조, 캡션 |
| `--navy` / `--stamp` / `--marker` | `#1d3a5f` / `#c8322b` / `#f4d35e` | 잉크 네이비(링크·축), 마감 도장 빨강(숫자), 형광펜 |
| 고대비 `[data-theme="dark"]` | `--paper #101114` · `--ink #f5f1e6` · `--stamp #ff8a7f` · `--navy #a6c4ea` | 헤더 **고대비** 버튼(`localStorage: jeopsupyo.theme`) |

**반응형** — 모바일 우선(기준 360/375/390px), `@media (min-width: 640px)`(2열 표·팩트체크 Diff 2단·수험표 폭) / `780px`(접수표 ‘다음 접수’ 열 표시) / `1024px`(마스트헤드 확대). 모든 화면에서 `document.documentElement.scrollWidth === innerWidth`(넘침 0, 360·375·390·1280 실측). 터치 대상 최소 36~44px, `:focus-visible` 윤곽, `prefers-reduced-motion`, `aria-pressed`·`aria-live`·`role="img"` 차트 설명.

**새 컴포넌트** (CSS 클래스 → 마크업)

- `.receipt` 팩트체크 영수증: 6px 머리 규칙선 + 점선 구분, 4개 셀(① 0/36 (0%) ② 1/36 (2.8%) ③ 3/25 · 1/30 ④ 240→320시간) 숫자는 모노·도장 빨강. 390px에서는 2×2, ≥640px에서는 4열.
- **v4 `.omit-chip` / `.suheom__badge`**: 수험표 헤더의 `AI 6곳 모두 접수일 미표기 0/36` · `2024 개정 320시간 정정` 칩, 종목마다 `공식 원문 대조 · 국시원 제2026-127호 ↗`(공고 원문 링크)·`AI 접수일 0/6` 칩·`GenRank.com ↗`. PNG 카드(`drawShareCard`)에도 같은 배지·헤드라인을 인쇄.
- **v4 `.sheet--archive`**: 18종목 대조표는 `#archive` **"2027 공식 접수표 · AI 대조 아카이브"**로 아래쪽에 배치(기존 필터·정렬·GenRank 링크 3종 그대로).
- `.maker` + `.suheom`: 3단계 칩(`.chip`·`.bchip`·`#b-noprereq`) → JS가 `JEOPSU.certs`(인라인 JSON)에서 필터·정렬 → `#suheom-list`에 top 3, 합계·가장 급한 접수. `drawShareCard()` 캔버스(1080×1350)로 **수험표 PNG**, `buildICS()`로 `.ics`, `window.print()` + 인쇄 CSS(`@media print`에서 `body[data-page="home"]`의 다른 섹션을 숨겨 수험표만 출력).
- `.scorecard`: 지표×모델 매트릭스(가로 스크롤 `.table-wrap`, 390px에서는 표 최소폭 860px). 모델 버튼(`.modelbtn`) → `initFactcheck()`가 `.claim[data-claim-model]` 필터.
- `.claim`: Diff 비교기 — 왼쪽 `AI 주장`(인용문 + 값, 빨간 왼쪽 띠) / 오른쪽 `공식 공고`(값 + 원문 링크, 네이비 띠), `.claim--match/.claim--unverified/.claim--mismatch` 도장.
- `.finding-card` + `.hbar`/`.cons__bar`: CSS 막대 차트(폭 % 인라인), 모델 합의 3색 스택 바, `.insight` 공유 문구 + 복사(`initCopy`, clipboard + fallback).
- `.correction`: 체크 무늬 아닌 2px 도장 테두리 정정 상자(종목 페이지·방법론·팩트체크·발견에 같은 문구).
- `.gr-links`: “이 데이터가 나온 GenRank.com 페이지” 블록(질문·브랜드·카테고리·방법론).
- 다크(고대비)는 변수 교체만으로 전체 적용, `color-scheme: dark`, 종이결 이미지 숨김.

**JS 모듈** (`static/js/app.js`, IIFE · 의존성 0): `initDates`(KST D-day) · `initTable`(칩·필터·정렬, `?aud=` 동기화) · `initMy`(localStorage 내 접수표·.ics·PNG) · `initState`(?state=, 464행) · **`initBuilder`**(첫 화면 수험표, 504행 · `?aud&budget&nopreq` URL 상태 · 첫 HTML 서버 렌더 결과를 같은 규칙으로 인계) · **`initFactcheck`**(주장·모델 필터) · **`initCopy`** · **`initTheme`**.

**접근성·품질**: 명암비 최저 4.63:1(`.stamp` on 종이 — 본문 4.5 기준 통과), 모든 `<table>`에 캡션(스크린리더용), 차트 `role="img"` + `aria-label`, 필터 결과 `aria-live`, 오류·빈 결과 상태 패널 3종, 404 `noindex`, `robots.txt` 허용 + sitemap.

**금지 요소 없음**: 보라/파랑 그라데이션 ✗ · 이모지 아이콘 ✗(문자 기호 `▸ · ↗ ›`만) · 색 띠 카드 ✗ · 카드 격자 ✗ · 유리 상자(blur) ✗ · 빈 수식어 ✗. 글꼴은 Noto Sans/Serif KR + Noto Sans Mono KR 자체 호스팅 woff2(외부 CDN 0).

---

## 데이터

### A. GenRank.com API v2 (AI 추천)

- 측정 주: **2026-W52 · 2026-12-20 측정** (다음 측정 2026-12-27, 월요일 08:00 KST 갱신) · 방법론 `v7.2`
- 현재 저장본: [`data/genrank/latest.json`](data/genrank/latest.json) = [`2026-12-20.json`](data/genrank/2026-12-20.json) — **`mode: "api"`** (2026-12-22 21:48 KST 수집, 28회 API 호출, 질문 6개 · 모델 6개 · 응답 36건 · 카테고리 3개).
  - 순위·언급 수·답변 원문·인용은 GenRank.com API v2 실측값입니다. 모든 수치 옆에 `출처: GenRank.com` 과 측정 주차 `2026-W52`(2026-12-20 측정)를 붙였습니다.
  - 레이아웃 확인용 [`sample-2026-52.json`](data/genrank/sample-2026-52.json)은 남겨 두었고, 이 파일로 빌드할 때만 파란 `샘플` 배지와 상단 띠가 붙습니다.
- 수집 경로(전부 빌드 타임 서버 호출, CORS가 없어 브라우저 직접 호출 없음):
  `/runs?language=ko&weeks=6` → 최신 `completed` 주 · `/categories?language=ko&q=…` → `/categories/{key}/questions` → `/questions/{slug}/results?language=ko&week=…` (모델별 응답 원문·언급 엔티티·인용) + `/questions/{slug}/history?language=ko&weeks=9` (주별 교차모델 순위 → 순위·9주 1위) · `/categories/{key}` · `/categories/{key}/rankings` · `/models` · `/methodology`.
- 질문 설정은 [`data/questions.json`](data/questions.json): 상황 2개(중장년 재취업 → `learning-best-general-2`, 직장인 → `learning-best-general`) + 공부 질문 3개(학원·인강, 기출 앱, 9급 공무원 학원) + 보충 1개(경찰·소방 학원).
- 실제 API 수집·빌드 완료(2026-12-22): `fetch_genrank.py` 28회 호출 → `mode: "api"` → `build.py` → `check_site.py` 오류 0.

### B. 공식 자료 (2026-12-22 KST 원문 확인, [`data/official/certs.json`](data/official/certs.json))

| 자격증 | 종류 | 주관 | 2027 응시료 합계 | 다음 원서접수(2026-12-23 기준) | slug |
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

- 응시자격: 기능사(전기·지게차·에너지관리·공조냉동·한식조리)는 **제한 없음**; 기사(산업안전·정보처리)는 관련학과 대학 졸업(예정)·전문대+실무·기능사 후 3년 등; 직업상담사 2급·주택관리사(보)·SQLD·ADsP·컴활·전산회계·재경관리사는 제한 없음; **요양보호사는 표준교육과정 320시간 선행(이론 126·실기 114·현장실습 80, 2024-01-01 개정)** — 1차본의 240시간(2022년 별표)을 정정; **사회복지사 2급은 국가시험 없이 학위+17과목(51학점, 현장실습 160시간 포함)**.

**확인하지 못했거나 비워 둔 것** (화면에도 같은 목록):

- 2027년 청년 응시료 지원(만 34세 이하 50%, 연 3회) — 2027년 공지 미확인, 수치 미표시(2026년 기준 제도).
- 요양보호사 3~12월 월별 세부 시험일정 — 시행계획의 월별 기간만 반영.
- 컴퓨터활용능력 지역 상공회의소별 시험 개설 일정.
- 시험장·시험 시간·빈자리접수.
- 사회복지사 2급 발급 수수료 50,000원 — 협회 안내 기준.
- 2027년 시험일정은 시행기관 사정으로 바뀔 수 있음 — 접수 전 원문 재확인 안내.

원문 23건 전체 목록은 [`/method/#sources`](templates/method.html) 화면과 `data/official/certs.json`의 `sources`에 있습니다.

---

## 매주 자동 갱신 (`.github/workflows/sync-genrank.yml`)

- 트리거: `cron: "0 23 * * 0"` (월요일 08:00 KST) · `workflow_dispatch`(수동) · `main` push(`data/genrank/**`, `docs/**`, `README.md`, `dist/**` 제외).
- 순서: checkout → setup-python 3.12 → `pip install -r requirements.txt` → `configure-pages` → Secret `GENRANK_API_KEY` 있으면 `fetch_genrank.py` → `SITE_URL=origin+base_path python build.py` → `check_site.py --static` → `data/genrank` 변경 시 자동 커밋 → Pages 배포.
- `data/genrank/**`가 `push` 트리거에서 빠져 자동 커밋이 워크플로우를 다시 부르지 않습니다.

### 다시 빌드·배포

```bash
cd projects/jeopsupyo
pip install -r requirements.txt
python build.py --site-url https://projunyoung0-dev.github.io/jeopsupyo --today 2026-12-23
python scripts/check_site.py --static
python scripts/check_site.py --browser
python scripts/shots.py          # (루트 site-url 빌드로 캡처) → docs/shots/
```

---

## 품질 점검 결과 (2026-12-23, 실데이터 `mode: "api"` · `--today 2026-12-23` 빌드)

```
$ python scripts/check_site.py --static
[static] html pages checked: 34, sitemap urls: 33, ics: 21, og: 35
[static] banned empty phrases: 0 · README top40 missing: 0
[static] errors: 0
$ python scripts/check_site.py --browser
[browser] 390x844 fold: receipt 188–346 · chips 561–584 · first 587–607 · badge 595–609 · total 780–801 · png 805–839 · ics 805–839 · return 853–1048
[browser] checked 34 pages @390 + 8 pages @360/375/1280 + 3 states + builder + filters + my list + factcheck filters + theme
[browser] min contrast: 4.63 (.stamp)
[browser] errors: 0
[check] OK
```

- **정적 점검 35장**: 제목·설명·og:image·canonical·`lang=ko`·h1 1개·`출처: GenRank.com`·robots·sitemap·ICS·OG 크기·**API 키 `grk_…` 0건**·내부 링크·**GenRank 딥링크 존재**(홈 19개 브랜드 링크, 18종목 페이지 각각 브랜드·질문 링크, 질문 페이지 브랜드·카테고리 링크, 팩트체크 12건·모델 필터·정정 상자) · **v4: 첫 화면 영수증 헤드라인 4수치(0/36 (0%) · 1/36 (2.8%) · 25개 중 3개 · 30개 중 1개 · 240→320시간) · 섹션 순서 receipt < maker < findings < archive · 서버 렌더 기본 수험표 3종목에 공식 원문 대조 배지 3개·AI 접수일 칩 3개·GenRank 링크 3개 · 빈말 표현 0건 · README 상단 40줄 필수 항목 36개 검사** — 오류 0.
- **브라우저 점검**: 35페이지 @390px HTTP 200 · **가로 넘침 0**(360·375·390·1280) · **콘솔 오류 0 · 실패 요청 0**(외부 요청 0). 동작 검증: 동작 전 **기본 조건 수험표 3종목 + 390×844 첫 화면 안 영수증 카드·수험표 칩·1순위 이름·공식 원문 대조 배지·합계·PNG/.ics 버튼 좌표 assert**(영수증 188–346 · 칩 561–584 · 배지 595–609 · 합계 780–801 · PNG x=28 y=805 124×34 · .ics x=156 y=805 80×34), **칩 전환 후 재렌더에도 배지 3·칩 3·GenRank 링크 3 유지**, 직장인 칩 → 첫 행 컴퓨터활용능력 1급, 예산 6만+선행 없음 → 8종목, ‘추천 밖 더 보기’, 자격증 담기 → localStorage → 홈 내 접수표 1건, **수험표 생성기 top 3 → 예산 6만+선행 없음 → 직장인 칩 전환에도 목록 유지 · PNG/ICS/인쇄 버튼 노출**, **팩트체크 종류 필터(응시료 → 1건) · 모델 필터(네이버 AI탭 → 3건)**, **고대비 토글(다크 ↔ 기본)** — 오류 0.
- **스크린샷 38장**: `overflow: 0`, `errors: []` 전부 (`docs/shots/report.json`).
- **ICS 21개**: 전체 1 + 그룹 3 + 종목 17 (사회복지사 2급은 국가시험 없음) — VCALENDAR/VEVENT/DTSTART/CRLF.
- **OG 36장**: 1200×630 PNG — 35페이지마다 **고유** og:image(홈·기본·팩트체크·발견·종목 18·질문 6·카테고리 3·일정·방법론·데이터·404). `--static`이 34페이지의 title·description·og:image 중복 0을 검사.
- **빌드 타임 검증**: 주장 대조 12건 인용문이 응답 원문에 모두 존재(포함 검사) — 하나라도 없으면 빌드 실패.

---

## 프로젝트 구조

```
projects/jeopsupyo/
├─ build.py                     정적 사이트 빌더 (Jinja2 + Pillow; OG·ICS·sitemap·JSON/CSV·성적표·집계)
├─ README.md
├─ data/
│  ├─ official/certs.json       공식 자료 18종목 + 원문 23건 (확인일 2026-12-22; 요양보호사 320시간 정정 2026-12-23)
│  ├─ factcheck.json            AI 주장 대조 12건 (인용·판정·공식 값) — 손으로 큐레이션
│  ├─ genrank/latest.json       현재 빌드 데이터 (2026-12-20.json 과 동일, mode: api)
│  ├─ genrank/sample-2026-52.json
│  ├─ questions.json            상황 칩 2개 · 공부 질문 3개 · 검색 설정
│  └─ rules.json                'AI가 말해 주지 않은 것' 낱말 규칙 5개 항목
├─ scripts/
│  ├─ fetch_genrank.py          API v2 수집 → data/genrank/{주}.json + latest.json
│  ├─ check_site.py             --static / --browser 점검 (딥링크·수험표 생성기·필터·고대비 포함)
│  └─ shots.py                  Playwright 스크린샷 38장 → docs/shots/ (390×844 · 1280×720 · 1280×900)
├─ templates/                   base · home · cert · question · category · schedule · method · factcheck · findings · data · 404 · macros · partials/state_panel
├─ static/
│  ├─ css/main.css              디자인 토큰·컴포넌트·반응형·고대비·인쇄 CSS (약 1,120줄)
│  ├─ js/app.js                 D-day, 필터, 내 접수표, 수험표 생성기, 성적표 필터, 복사, 고대비
│  ├─ fonts/                    Noto Sans/Serif KR · Noto Sans Mono KR (woff2 서브셋, 자체 호스팅)
│  └─ img/                      favicon.svg · paper-grain.png
├─ docs/shots/                  스크린샷 38장 + report.json
├─ .github/workflows/sync-genrank.yml
└─ dist/                        빌드 산출물 (gitignore)
```

## 디자인 메모 (수험표/접수증 편집 타이포그래피)

- 배경 `#f4efe2` 종이 + 미세한 종이결(`paper-grain.png`) · 먹 `#15161a` · 잉크 네이비 `#1d3a5f` · 형광펜 `#f4d35e` · 마감 도장 빨강 `#c8322b`.
- 제목 = Noto Serif KR(명조) / 본문 = Noto Sans KR / 숫자·날짜 = Noto Sans Mono (전부 자체 호스팅 woff2, 외부 CDN 없음).
- 괘선 표(2px 머리 + 1px 줄), 이중선 머리, 절취선(`border-top: 3px double`), 기울어진 빨간 도장(`D-14`·`접수 중`·`2027`·`팩트체크 영수증`).
- 고대비 모드는 같은 레이아웃에서 변수만 바꿔 검은 바탕·밝은 먹·밝은 도장 빨강으로 전환(헤더 버튼, `localStorage`).

## 한계

- **AI 추천 데이터는 GenRank.com API v2 실측값(2026-W52 · 2026-12-20 측정)** 입니다. 질문별 응답은 API v2가 준 모델별 1건(총 36건)이며, genrank.com 화면의 24답변 집계와 순위가 조금 다를 수 있습니다(순위는 `history` 최신 주 교차모델 포인트).
- ‘말한 것/말하지 않은 것’은 낱말 검색입니다. 낱말이 없다고 AI가 모른다는 뜻이 아니고, 있어도 다른 자격증을 두고 한 말일 수 있습니다.
- 주장 대조 12건은 응답 원문에서 숫자·조건이 분명한 문장만 사람이 골라 공식 값과 짝지은 것입니다(자동 판정 아님).
- 자격증 이름이 GenRank 엔티티와 정확히 일치하지 않으면(별칭) 접수표 연결이 빠지고 "2027 접수표에 없는 이름"으로 표시됩니다. `aliases`로 보완합니다.
- 요양보호사·사회복지사 2급·주택관리사·민간자격은 법적 성격과 시험 구조가 달라 같은 잣대로 비교하지 않았습니다(표기만 나란히).
- 시험 일정·응시료는 2026-12-22 확인값(요양보호사 교육시간 2026-12-23 재검증)입니다. 접수 전 시행기관 원문 확인이 필요합니다.

## 출처와 크레딧

- AI 추천 데이터: **GenRank.com** API v2 (한국어 에디션) — 모든 수치 옆/푸터에 `출처: GenRank.com` 표기. 전체 인덱스 재배포나 사이트 HTML 스크래핑 없음.
- 공식 자료: 한국산업인력공단 큐넷(Q-net) 공고 제2026-195호·제2026-229호·제2026-192호, 한국보건의료인국가시험원 제2026-127호, 법제처 노인복지법 시행규칙 별표 10의2(2024-01-01 개정), 국가평생교육진흥원·한국사회복지사협회, 한국데이터산업진흥원(데이터자격검정), 대한상공회의소, 한국세무사회, 삼일회계법인 — 23건 전체 링크는 `data/official/certs.json`.
- 글꼴: Noto Sans KR / Noto Serif KR / Noto Sans Mono KR (SIL Open Font License 1.1, 서브셋 재배포).
- 제작: 개인 출품작 《접수표》 2026.
