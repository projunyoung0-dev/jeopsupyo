#!/usr/bin/env python3
"""접수표 정적 사이트 점검.

  python scripts/check_site.py --static    # 파일·메타·링크·키 유출·ICS·OG·sitemap (의존성 없음)
  python scripts/check_site.py --browser   # + Playwright: 200·가로 넘침 0·상태 화면·명암비·필터 동작
  python scripts/check_site.py             # 둘 다
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
CHROME_LIBS = ["/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu", "/workspace/.local/chromelibs/lib/x86_64-linux-gnu"]
DEFAULT_CHROME = "/workspace/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self.meta = {}
        self.links = []
        self.canonical = None
        self.lang = None
        self.h1 = 0
        self._jsonld = False
        self.text_chunks = []
        self._skip_text = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            if a.get("name"):
                self.meta[a["name"]] = a.get("content", "")
            if a.get("property"):
                self.meta[a["property"]] = a.get("content", "")
        elif tag == "link":
            if a.get("rel") == "canonical":
                self.canonical = a.get("href")
            self.links.append(a.get("href", ""))
        elif tag in ("a", "link"):
            if a.get("href"):
                self.links.append(a["href"])
        elif tag in ("img", "script", "source"):
            if a.get("src"):
                self.links.append(a["src"])
        elif tag == "h1":
            self.h1 += 1
        elif tag in ("script", "style"):
            self._skip_text = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style"):
            self._skip_text = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self._skip_text:
            self.text_chunks.append(data)


def resolve_internal(href: str) -> str | None:
    """내부 링크를 dist 안의 파일 경로로 사상. 외부·앵커·메일은 None."""
    if not href or href.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")):
        return None
    p = urlparse(href).path
    if not p:
        return None
    p = p.lstrip("/")
    if p == "":
        return "index.html"
    if p.endswith("/"):
        return p + "index.html"
    # 확장자가 없으면 디렉터리 index 로 시도
    if "." not in Path(p).name:
        return p + "/index.html"
    return p


# ---------------------------------------------------------------- check
def site_base_path(report: dict) -> str:
    """site_url 의 경로 부분 (예: /jeopsupyo). 도메인 루트면 빈 문자열."""
    return urlparse(report["site_url"]).path.rstrip("/")


def check_static(report: dict) -> list[str]:
    errors: list[str] = []
    warns: list[str] = []
    base_path = site_base_path(report)

    def err(msg):
        errors.append(msg)

    # 1) 필수 파일
    must = ["index.html", "404.html", "robots.txt", "sitemap.xml", "static/css/main.css", "static/js/app.js",
            "static/fonts/NotoSansKR-Regular.subset.woff2", "static/fonts/NotoSerifKR-Regular.subset.woff2",
            "static/fonts/NotoSansMonoKR-Regular.subset.woff2", "static/img/paper-grain.png", "static/img/favicon.svg",
            "ics/all-2027.ics", "og/home.png", "og/default.png", "og/factcheck.png", "og/findings.png", "og/lab.png",
            "factcheck/index.html", "findings/index.html", "data/index.html", "lab/index.html",
            "data/factcheck.json", "data/claims.csv", "data/model-scorecard.csv", "data/findings.json", "data/findings.csv"]
    for m in must:
        if not (DIST / m).is_file():
            err(f"missing {m}")

    pages = ["/"] + report["pages"]["certs"] + report["pages"]["questions"] + report["pages"]["categories"] + \
            [report["pages"]["schedule"], report["pages"]["method"], report["pages"]["factcheck"],
             report["pages"]["findings"], report["pages"]["data"], report["pages"]["lab"]]
    html_files = [DIST / "index.html"] + [DIST / resolve_internal(p) for p in pages[1:]] + [DIST / "404.html"]

    # 2) HTML 메타·본문
    checked = 0
    titles_seen: dict[str, str] = {}
    descs_seen: dict[str, str] = {}
    ogs_seen: dict[str, str] = {}
    for p in html_files:
        if not p.is_file():
            err(f"page missing: {p.relative_to(DIST)}")
            continue
        checked += 1
        html = p.read_text(encoding="utf-8")
        pp = PageParser()
        pp.feed(html)
        rel = str(p.relative_to(DIST))
        if not pp.title.strip():
            err(f"{rel}: empty <title>")
        if not pp.meta.get("description", "").strip():
            err(f"{rel}: empty meta description")
        if not pp.meta.get("og:image", "").strip():
            err(f"{rel}: empty og:image")
        if not pp.meta.get("og:title", "").strip():
            err(f"{rel}: empty og:title")
        if not pp.canonical:
            err(f"{rel}: missing canonical")
        if pp.lang != "ko":
            err(f"{rel}: html lang != ko")
        if pp.h1 != 1 and rel != "404.html":
            err(f"{rel}: h1 count = {pp.h1}")
        text = "".join(pp.text_chunks)
        if "출처: GenRank.com" not in text and rel not in ("404.html",):
            err(f"{rel}: '출처: GenRank.com' not found in text")
        if rel != "404.html" and re.search(r'name=["\']robots["\'][^>]*noindex', html, re.I):
            err(f"{rel}: noindex found")
        ogi = pp.meta.get("og:image", "")
        site_base = report["site_url"].rstrip("/")
        if ogi.startswith(site_base):
            ogi = ogi[len(site_base):]
        if not ogi.endswith(".png"):
            err(f"{rel}: og:image is not png")
        elif not (DIST / ogi.lstrip("/")).is_file():
            err(f"{rel}: og:image file missing {ogi}")
        if "GenRank.com" not in text:
            err(f"{rel}: GenRank.com not mentioned")
        # v3: 페이지별 고유 title · meta description · og:image
        tt, dd = pp.title.strip(), pp.meta.get("description", "").strip()
        if tt in titles_seen:
            err(f"{rel}: duplicate title with {titles_seen[tt]}")
        titles_seen[tt] = rel
        if dd in descs_seen:
            err(f"{rel}: duplicate description with {descs_seen[dd]}")
        descs_seen[dd] = rel
        if ogi in ogs_seen:
            err(f"{rel}: duplicate og:image with {ogs_seen[ogi]} ({ogi})")
        ogs_seen[ogi] = rel
        # 내부 링크 확인 (하위 경로 배포면 내부 링크가 site_url 경로로 시작해야 한다)
        for href in pp.links:
            h = href
            if base_path and (h == base_path or h.startswith(base_path + "/")):
                h = h[len(base_path):] or "/"
            elif base_path and h.startswith("/") and not h.startswith("//"):
                err(f"{rel}: root-relative link lacks base path {base_path}: {href}")
            tgt = resolve_internal(h)
            if tgt is None:
                continue
            tgt_clean = tgt.split("#")[0].split("?")[0]
            if not tgt_clean:
                continue
            if tgt_clean.startswith("static/") or tgt_clean.startswith("og/") or tgt_clean.startswith("ics/"):
                if not (DIST / tgt_clean).is_file():
                    err(f"{rel}: broken asset link {href}")
            elif not (DIST / tgt_clean).is_file():
                err(f"{rel}: broken page link {href}")
        # 첫 HTML에 GenRank 원문 링크 있는지
        if rel.startswith(("cert/", "q/", "c/")) or rel == "index.html":
            if "genrank.com" not in html:
                err(f"{rel}: no genrank.com link in first HTML")

    # 3) 홈 페이지 핵심 요소 (v8: 접수 역산 헤드라인 → 뒤집어 세는 접수표 → 팩트체크 영수증 → 3단 행동 흐름 → 반전 팩트 → 아래쪽 상세 접수표)
    home = (DIST / "index.html").read_text(encoding="utf-8")
    for needle in ["AI가 놓친", "3번 누르면, 내 2027 수험표 PNG·달력(.ics)", "D-day", "출처: GenRank.com", "2026-W52",
                   "0/36", "(0%)", "1/36", "(2.8%)", "/46", "(8.7%)", "재취업 3/25", "직장인 1/30", "3/25", "1/30",
                   "4.7배", "106,200", "22,600", "5.1배", "11종목", "6종목", "90건", "43일", "17종목", "(37%)",
                   "240→320시간", "2024년 시행 개정", "정정 기록",
                   'data-chip="midlife"', 'data-chip="worker"', 'id="jeopsu-table"', "?state=empty", "?state=error",
                   "팩트체크 영수증", 'id="suheom"', 'id="b-noprereq"', 'id="suheom-png"', 'id="suheom-ics"',
                   'id="return-reason"', "다시 찾아올 이유", "매주 월요일 08:00 KST", "VALARM",
                   "여는 순간", "밤에 AI에게 “내년에 딸 자격증 뭐가 좋아?” 물어 1위 하나를 들고 학원 등록 버튼 앞에서 멈춘 40~50대가",
                   # v10: 9주 흔들림 지도 — 질문 선택·주간 표·이름 성적표·첫 화면 인라인 꾸밈 규칙
                   'id="sway"', 'id="sway-q"', 'id="sway-grid"', 'id="sway-rows"', 'id="sway-verdict"', 'id="sway-stamp"',
                   'id="sway-name"', 'id="sway-check"', 'id="sway-me-out"', 'id="sway-chips"', 'id="sway-legend"',
                   "9주 흔들림 지도", "지난주 1위와 이번주 1위가", "9주 내내 1위를 지킨 이름은", "1위 교체 ", 'class="sway__r1"',
                   'class="sway__c sway__c--1"', 'id="first-screen-css"', "--paper: #f4efe2", "first-screen-css",
                   "새 측정 주 자동 갱신", "2027-01-05(", "회차별 원서접수 개시일마다 내 접수 진단서·수험표·달력(.ics)을 다시 받으러 돌아옵니다",
                   "AI 6곳 모두 접수일 미표기", "2024 개정 320시간 정정", "공식 원문 대조 · 국시원 제2026-127호",
                   "공식 원문 대조 · 큐넷 제2026-195호", "공식 원문 대조 · 큐넷 제2026-229호",
                   "AI 접수일 0/6", "AI 접수일 0/5", "GenRank /ko-kr/q/", "id=\"suheom-today\"", "오늘", "접수 가능", "다음 접수", "1.1(금)", "전산회계 1·2급",
                   "id=\"checklist\"", "접수 체크리스트", "data-check=\"elig\"", "receipt__links", "genrank.com/ko-kr/c/activities-learning",
                   "아래쪽 상세 접수표", "2027 공식 접수표 · AI 대조 아카이브", 'id="archive"',
                   'aria-label="수험표 이미지 저장(PNG)"', 'aria-label="캘린더 파일(.ics) 내려받기"',
                   "genrank.com/ko-kr/q/", "genrank.com/ko-kr/e/", "genrank.com/ko-kr/c/", "class=\"urlpath\"",
                   "단 2일", "1월에 접수하는", "놓치면 가장 오래 기다리는 회차", "AI 답변 누락 진단기",
                   'href="' + base_path + '/lab/"',
                   # v9: 실격 예방 접수 진단서 — 8칸 준비도 · AI 6곳 응답 재계산 · 실격 위험 5 · 구조화 데이터
                   'id="diag"', 'id="diag-cert"', 'id="diag-verdict"', 'id="diag-check"', 'id="diag-ai"',
                   'id="diag-recount"', 'id="diag-recount-out"', 'id="diag-png"', 'id="diag-print"', 'id="diag-ics"',
                   'id="diag-add"', 'id="gr-raw"', "실격 예방 접수 진단서",
                   "지금 접수 가능", "응시자격 제한 없음 · 제출 서류 없음", "AI 6곳은 이 자격증을 어떻게 말했나",
                   "GenRank.com API v2 응답 원문", "실격 위험이 큰 자격증 5", 'data-diag-check="elig"',
                   'data-diag-check="docs"', 'data-diag-check="notice"', 'aria-label="실격 예방 접수 진단서 이미지 저장(PNG)"',
                   'aria-label="선택한 시험 접수 일정 달력 파일(.ics) 내려받기"', "확인 필요 ", "실격 위험",
                   'type="application/ld+json"', "준비도 ", "제출 서류 없음"]:
        if needle not in home:
            err(f"index.html: missing '{needle}'")
    for pat in [r'id="diag-progress-n">\d/8', r'class="diag-item"', r'class="diag-ai__m"']:
        if not re.search(pat, home):
            err(f"index.html: missing pattern '{pat}'")
    # v9: 실격 예방 접수 진단서(#diag) → 실격 위험 5 → 영수증 → 다시 찾아올 이유 → 수험표 발급기 → (발견) → 아래쪽 상세 접수표
    pos_diag, pos_rank = home.find('id="diag"'), home.find('id="diag-rank-title"')
    pos_receipt = home.find('id="receipt"')
    pos_ret, pos_maker = home.find('id="return-reason"'), home.find('id="maker"')
    pos_findings, pos_archive = home.find('id="findings-title"'), home.find('id="archive"')
    if not (0 <= pos_diag < pos_rank < pos_receipt < pos_ret < pos_maker < pos_findings < pos_archive):
        err(f"index.html: section order diag({pos_diag}) < rank({pos_rank}) < receipt({pos_receipt}) < return({pos_ret}) < maker({pos_maker}) < findings({pos_findings}) < archive({pos_archive})")
    # v9: 서버 렌더 기본 진단서(전기기능사): 체크리스트 8칸 + 판정 + AI 6곳 응답 재계산 데이터
    diag_html = home[pos_diag:pos_rank] if 0 <= pos_diag < pos_rank else ""
    if diag_html.count('class="diag-item"') < 8:
        err(f"index.html: server-rendered diag checklist items < 8 ({diag_html.count('class=\\"diag-item\\"')})")
    if "지금 접수 가능" not in diag_html or "AI 6곳은 이 자격증을 어떻게 말했나" not in diag_html:
        err("index.html: diag card missing verdict / AI line")
    if diag_html.count('class="diag-ai__m"') < 6:
        err(f"index.html: diag AI model rows < 6 ({diag_html.count('class=\\"diag-ai__m\\"')})")
    if 'id="gr-raw"' not in home or '"responses"' not in home:
        err("index.html: missing embedded GenRank raw responses (#gr-raw)")
    # v10: 9주 흔들림 지도(#sway)가 실격 예방 접수 진단서(#diag)보다 먼저 — 서버 렌더 기본 질문(재취업) 9주 표 + 질문 선택 6개 + 이름 검색
    pos_sway = home.find('id="sway"')
    if not (0 <= pos_sway < pos_diag):
        err(f"index.html: section order sway({pos_sway}) < diag({pos_diag})")
    sway_html = home[pos_sway:pos_diag] if 0 <= pos_sway < pos_diag else ""
    if sway_html.count("<option value=") < 6:
        err(f"index.html: sway question options < 6 ({sway_html.count('<option value=')})")
    if sway_html.count('class="sway__r1"') < 5:
        err(f"index.html: sway server-rendered name rows < 5 ({sway_html.count('class=\\"sway__r1\\"')})")
    if sway_html.count('class="sway__c sway__c--1"') < 8:
        err(f"index.html: sway 1위 cells < 8 ({sway_html.count('class=\\"sway__c sway__c--1\\"')})")
    if home.count('type="application/ld+json"') < 1:
        err("index.html: JSON-LD structured data missing")
    # v4: 첫 HTML(자바스크립트 실행 전)에 기본 조건 수험표 결과가 이미 3종목 렌더되어 있어야 한다
    br = home.find('id="suheom"')
    br_end = home.find('id="now-banner"', br) if br >= 0 else -1
    builder_html = home[br:br_end] if br >= 0 and br_end > br else ""
    if builder_html.count('class="suheom__item"') < 3:
        err(f"index.html: server-rendered builder items < 3 ({builder_html.count('class=\"suheom__item\"')})")
    if "자격증이 없" in builder_html:
        err("index.html: default builder HTML shows empty-result message")
    if 'class="suheom__rank">1<' not in builder_html or "응시료 합계" not in builder_html or 'id="suheom-png"' not in builder_html:
        err("index.html: default builder HTML missing rank1 / fee total / PNG button")
    if builder_html.count('class="suheom__badge"') < 3 or builder_html.count("omit-chip--sm") < 3:
        err("index.html: builder HTML missing official badges / AI omission chips")
    if builder_html.count('class="suheom__gr"') < 3 or "genrank.com/ko-kr/q/" not in builder_html:
        err("index.html: builder items missing GenRank.com link next to data")
    if home.count('class="jrow"') < 12:
        err("index.html: cert rows < 12")
    if home.count("genrank.com/ko-kr/e/") < 12:
        err(f"index.html: GenRank entity links too few ({home.count('genrank.com/ko-kr/e/')})")

    # 3-3) 빈말 표현 0건 (v4) — templates·static·build.py·README·dist HTML
    banned = [r"한눈에", r"인사이트(?!온)", r"스마트한", r"AI\s*기반", r"간편하게", r"손쉽게", r"스마트하게"]
    banned_hits = []
    data_script = re.compile(r'<script[^>]+type=["\']application/json["\'][^>]*>.*?</script>', re.S)
    scan = [ROOT / "README.md", ROOT / "build.py"] + sorted((ROOT / "templates").rglob("*.html")) + \
           sorted((ROOT / "static").rglob("*.css")) + sorted((ROOT / "static").rglob("*.js")) + sorted(DIST.rglob("*.html"))
    for f in scan:
        if not f.is_file():
            continue
        t = f.read_text(encoding="utf-8", errors="ignore")
        if f.suffix == ".html" and str(f).startswith(str(DIST)):
            # 내려받은 API 응답 원문(JSON script)은 화면 문구가 아니므로 검사에서 제외한다
            t = data_script.sub("", t)
        for pat in banned:
            for m in re.finditer(pat, t):
                banned_hits.append(f"{f.relative_to(ROOT)}:{m.group(0)}")
    if banned_hits:
        err(f"banned empty phrases: {banned_hits[:5]}")

    # 3-4) README 상단 40줄 안에 실제 주소·워크플로·initState 코드·딥링크·디자인 수치·스크린샷 (v4)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    top40 = "\n".join(readme.splitlines()[:40])
    readme_missing = []
    for needle in ["2027 공식 접수표 · AI 대조 아카이브", "원서접수 날짜 0/36 (0%)", "응시료 금액 1/36 (2.8%)",
                   "재취업 3/25", "요양보호사 240→320시간",
                   "/cert/care-worker/", "/cert/electrician-craftsman/", "/q/learning-best-general-2/", "/c/activities-learning/",
                   "genrank.com/ko-kr/q/learning-best-general-2", "genrank.com/ko-kr/e/", "genrank.com/ko-kr/c/activities-learning",
                   "sync-genrank.yml", "cron: \"0 23 * * 0\"", "workflow_dispatch", "fetch_genrank.py", "check_site.py --static",
                   "initState()", "getElementById(\"state-\" + state)", "state-panel__box",
                   "Noto Sans KR", "Noto Serif KR", "#f4efe2", "#1d3a5f", "#c8322b", "#f4d35e",
                   "4.63:1", "@media", "640px", "780px", "1024px", "880px", "390×844", "docs/shots/m390-home.png",
                   "여는 순간", "퇴직·전직을 앞둔 40~50대", "다시 찾아올 이유", "회차별 원서접수 개시일",
                   "git clone https://github.com/projunyoung0-dev/jeopsupyo.git && cd jeopsupyo", "pip install -r requirements.txt",
                   "python build.py && python -m http.server -d dist 8000", "GENRANK_API_KEY",
                   "?state=empty", "?state=slow", "?state=error",
                   "docs/shots/m390-state-empty.png", "docs/shots/m390-state-slow.png", "docs/shots/m390-state-error.png",
                   "github.com/projunyoung0-dev/jeopsupyo/blob/main/docs/shots/m390-home.png",
                   "github.com/projunyoung0-dev/jeopsupyo/blob/main/.github/workflows/sync-genrank.yml", "2026-12-20",
                   "뒤집어 세는 접수표", "놓침 경보", "AI 답변 누락 진단기", "/lab/", "+66일", "접수 창이 단 **2일**",
                   "9주 흔들림 지도", "지난주 1위와 이번주 1위가 같은 질문은 6개 중 1개", "44개 중 1개(공단기)",
                   "41번(85%)", "70개(56%)", "first-screen-css", "initSway()", "sway__melist"]:
        if needle not in top40:
            readme_missing.append(needle)
            err(f"README.md top40: missing '{needle}'")
    # v6: 날짜가 지나면 D-day 숫자가 바뀌므로 정규식으로 확인(월요일 자동 갱신이 깨지지 않게)
    if not re.search(r"2027-01-05\(D-\d+\)", top40):
        readme_missing.append("2027-01-05(D-n)")
        err("README.md top40: missing '2027-01-05(D-<n>)'")
    # v6: README 첫 3,000자 안에 API 경로·상태 코드·오류 처리·워크플로·상태 화면 문구
    head3k = readme[:3000]
    for needle in ["/questions/{slug}/results", "/runs?language=ko", "/categories/{key}/questions",
                   "/categories/{key}/rankings", "/questions/{slug}/history", "/models", "/methodology",
                   "200", "304", "429", "503", "401", "Retry-After", "ApiError", "time.sleep",
                   "sync-genrank.yml", "cron: \"0 23 * * 0\"", "workflow_dispatch", "fetch_genrank.py",
                   "check_site.py --static", "?state=empty", "?state=slow", "?state=error",
                   "조건에 맞는 자격증이 없습니다.", "응답이 늦어지고 있습니다.", "불러오지 못했습니다.",
                   "initState()", "getElementById(\"state-\" + state)", "state-panel__box"]:
        if needle not in head3k:
            readme_missing.append(f"head3k:{needle}")
            err(f"README.md first 3000 chars: missing '{needle}'")
    if not re.search(r"공식 접수 \d+건 대조", home):
        err("index.html: missing '공식 접수 N건 대조' badge")
    top35 = "\n".join(readme.splitlines()[:35])
    for needle in ["git clone https://github.com/projunyoung0-dev/jeopsupyo.git && cd jeopsupyo", "pip install -r requirements.txt",
                   "python build.py && python -m http.server -d dist 8000", "?state=empty", "?state=slow", "?state=error",
                   "docs/shots/m390-state-empty.png", "docs/shots/m390-home.png",
                   "github.com/projunyoung0-dev/jeopsupyo/blob/main/.github/workflows/sync-genrank.yml"]:
        if needle not in top35:
            err(f"README.md top35: missing '{needle}'")
    if not re.search(r"-?\d+px", top40):
        readme_missing.append("px coordinates")
        err("README.md top40: missing measured px coordinates")

    # 3-2) 팩트체크 · 발견 · 내려받기 페이지
    fc_html = (DIST / "factcheck" / "index.html").read_text(encoding="utf-8")
    for needle in ["AI 6곳 성적표", 'id="scorecard-table"', 'id="claims"', 'data-claim-type="fee"',
                   'data-model-filter="Naver AI Tab"', "genrank.com/ko-kr/q/", "genrank.com/methodology",
                   'id="correction"', "320시간"]:
        if needle not in fc_html:
            err(f"factcheck: missing '{needle}'")
    if fc_html.count('class="claim claim--') < 12:
        err(f"factcheck: claims < 12 ({fc_html.count('class=\"claim claim--')})")
    fd_html = (DIST / "findings" / "index.html").read_text(encoding="utf-8")
    for needle in ["발견 1", "발견 5", "data-copy-target=", "genrank.com/ko-kr/q/", "/data/findings.json"]:
        if needle not in fd_html:
            err(f"findings: missing '{needle}'")
    # v8: /lab/ AI 답변 누락 진단기
    lab_html = (DIST / "lab" / "index.html").read_text(encoding="utf-8")
    for needle in ["AI 답변 누락 진단기", 'id="lab-text"', 'id="lab-run"', 'id="lab-load"', 'id="lab-run36"',
                   'id="lab-data"', 'id="lab-result"', 'id="lab-summary"', 'id="lab-list"',
                   "36답변", "genrank.com/ko-kr/q/", "공식 접수표", "브라우저", "출처: GenRank.com",
                   "원서접수", "응시료", "응시자격"]:
        if needle not in lab_html:
            err(f"lab: missing '{needle}'")
    if 'id="lab-data"' in lab_html:
        m_lab = re.search(r'<script id="lab-data" type="application/json">(.*?)</script>', lab_html, re.S)
        if not m_lab:
            err("lab: lab-data JSON script not found")
        else:
            try:
                lj = json.loads(m_lab.group(1).replace("<\\/", "</"))
                if len(lj.get("certs", [])) < 18 or len(lj.get("responses", [])) != 36:
                    err(f"lab: lab-data certs {len(lj.get('certs', []))} / responses {len(lj.get('responses', []))}")
            except Exception as e:
                err(f"lab: lab-data JSON parse failed {e}")
    if lab_html.count("genrank.com") < 5:
        err(f"lab: genrank.com links too few ({lab_html.count('genrank.com')})")
    for f in ("factcheck.json", "claims.csv", "model-scorecard.csv", "findings.json", "findings.csv"):
        if not (DIST / "data" / f).is_file() or (DIST / "data" / f).stat().st_size < 200:
            err(f"data/{f}: missing or tiny")
    try:
        j = json.loads((DIST / "data" / "factcheck.json").read_text(encoding="utf-8"))
        if len(j.get("claims", [])) < 10 or len(j.get("scorecard", [])) != 6:
            err("data/factcheck.json: claims/scorecard count")
    except Exception as e:
        err(f"data/factcheck.json: parse failed {e}")

    # 3-1) CSS 안의 상대 자산(폰트·배경) 확인 — 하위 경로 배포에서도 맞아야 한다
    for css_file in sorted((DIST / "static" / "css").glob("*.css")):
        css_text = css_file.read_text(encoding="utf-8")
        for m in re.finditer(r"url\(([^)]+)\)", css_text):
            u = m.group(1).strip().strip("\"'")
            if u.startswith(("data:", "http://", "https://", "//", "/")):
                if u.startswith("/") and not u.startswith("//"):
                    err(f"{css_file.name}: root-relative asset url {u}")
                continue
            tgt = (css_file.parent / u.split("#")[0].split("?")[0]).resolve()
            if not tgt.is_file():
                err(f"{css_file.name}: missing asset {u}")

    # 4) cert / q 페이지별 확인
    for u in report["pages"]["certs"]:
        h = (DIST / resolve_internal(u)).read_text(encoding="utf-8")
        if "genrank.com" not in h:
            err(f"{u}: no genrank link")
        if "genrank.com/ko-kr/e/" not in h:
            err(f"{u}: no GenRank entity deep link")
        if "genrank.com/ko-kr/q/" not in h:
            err(f"{u}: no GenRank question deep link")
        if ".ics" not in h and "/cert/social-worker-2/" not in u:
            err(f"{u}: no .ics link")
        if "응시료" not in h or "응시자격" not in h or "2027 접수표" not in h:
            err(f"{u}: missing sections")
    for u in report["pages"]["questions"]:
        h = (DIST / resolve_internal(u)).read_text(encoding="utf-8")
        if "genrank.com" not in h or "GenRank.com 원문" not in h:
            err(f"{u}: missing GenRank original link")
        if "genrank.com/ko-kr/e/" not in h or "genrank.com/ko-kr/c/" not in h:
            err(f"{u}: missing GenRank entity/category deep link")

    # 5) robots / sitemap / ics / og
    robots = (DIST / "robots.txt").read_text(encoding="utf-8")
    if "Allow: /" not in robots or "Disallow: /\n" in robots or "Sitemap:" not in robots:
        err("robots.txt: must allow all and list Sitemap")
    sm = (DIST / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    if len(locs) < 20:
        err(f"sitemap: only {len(locs)} urls")
    base = report["site_url"].rstrip("/")
    for loc in locs:
        if not loc.startswith(base + "/"):
            err(f"sitemap url not under site_url: {loc}")
        path = loc[len(base):]
        f = resolve_internal(path) or "index.html"
        if not (DIST / f).is_file():
            err(f"sitemap broken: {loc}")

    ics_files = sorted((DIST / "ics").glob("*.ics"))
    if len(ics_files) < 17:
        err(f"ics files: {len(ics_files)}")
    for f in ics_files:
        with open(f, "r", encoding="utf-8", newline="") as fh:
            t = fh.read()
        if t.count("BEGIN:VEVENT") < 1:
            err(f"{f.name}: no VEVENT")
        if "BEGIN:VCALENDAR" not in t or "END:VCALENDAR" not in t:
            err(f"{f.name}: broken VCALENDAR")
        if "DTSTART" not in t:
            err(f"{f.name}: no DTSTART")
        if "\r\n" not in t:
            err(f"{f.name}: not CRLF")
    # 전기기능사 ics 이벤트 수 점검 (정기 4회 → 접수/시험/발표 합 20+)
    with open(DIST / "ics" / "electrician-craftsman.ics", "r", encoding="utf-8", newline="") as fh:
        elec = fh.read()
    if elec.count("BEGIN:VEVENT") < 16:
        err(f"electrician ics events too few: {elec.count('BEGIN:VEVENT')}")

    try:
        from PIL import Image
        for og in ("home.png", "default.png", "cert-electrician-craftsman.png"):
            im = Image.open(DIST / "og" / og)
            if im.size != (1200, 630):
                err(f"og/{og}: size {im.size} != 1200x630")
        if len(list((DIST / "og").glob("*.png"))) < 20:
            err("og images < 20")
    except ImportError:
        warns.append("PIL 없음: og 크기 검사 생략")

    # 6) API 키 유출 검사 (dist·data·scripts·templates·static 전체)
    key_pat = re.compile(r"grk_[A-Za-z0-9]{8,}")
    scan_exts = {".html", ".js", ".css", ".json", ".py", ".md", ".yml", ".yaml", ".txt", ".svg"}
    skip_dirs = {"dist", ".git", "__pycache__", "docs"}
    hits = []
    for base_dir in [ROOT / "dist", ROOT / "data", ROOT / "scripts", ROOT / "templates", ROOT / "static", ROOT / ".github"]:
        if not base_dir.exists():
            continue
        for f in base_dir.rglob("*"):
            if f.is_file() and f.suffix in scan_exts:
                try:
                    t = f.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                if key_pat.search(t):
                    hits.append(str(f.relative_to(ROOT)))
    if hits:
        err(f"possible API key hardcoded in: {hits[:5]}")
    if (ROOT / "build.py").exists():
        bt = (ROOT / "build.py").read_text(encoding="utf-8")
        if "GENRANK_API_KEY" in bt and "os.environ" not in bt:
            warns.append("build.py mentions GENRANK_API_KEY")

    print(f"[static] html pages checked: {checked}, sitemap urls: {len(locs)}, ics: {len(ics_files)}, og: {len(list((DIST / 'og').glob('*.png')))}")
    print(f"[static] banned empty phrases: {len(banned_hits)} · README top40 missing: {len(readme_missing)}")
    for w in warns:
        print("  [warn]", w)
    print(f"[static] errors: {len(errors)}")
    for e in errors[:40]:
        print("  [err]", e)
    return errors


def audience_expect(key: str) -> tuple[str | None, int]:
    """현재 데이터셋(latest.json)에서 상황 칩 key의 1위 종목과 노출 종목 수를 계산."""
    gr = json.loads((ROOT / "data" / "genrank" / "latest.json").read_text(encoding="utf-8"))
    certs_data = json.loads((ROOT / "data" / "official" / "certs.json").read_text(encoding="utf-8"))["certs"]
    cert_by_slug = {c["slug"]: c for c in certs_data}
    q = next((x for x in gr.get("questions", []) if x.get("role") == f"audience:{key}"), None)
    if not q:
        return None, 0
    ranked: dict[str, int] = {}
    for e in q.get("entities", []):
        s = e.get("cert_slug")
        if s in cert_by_slug and e.get("rank") is not None:
            ranked.setdefault(s, e["rank"])
    if not ranked:
        return None, 0

    def fee_of(slug: str):
        t = cert_by_slug[slug].get("fee", {}).get("total")
        return t if t is not None else 10 ** 9

    first = sorted(ranked.items(), key=lambda kv: (kv[1], fee_of(kv[0])))[0][0]
    return first, len(ranked)


def check_browser(report: dict) -> list[str]:
    errors: list[str] = []
    worker_first, worker_rows = audience_expect("worker")
    from playwright.sync_api import sync_playwright

    class Q(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    base_path = site_base_path(report)
    if base_path:
        # GitHub Pages 프로젝트 사이트처럼 하위 경로에 배포된 모양 그대로 로컬에서 서빙
        serve_root = Path(tempfile.mkdtemp(prefix="jeopsupyo-serve-"))
        dest = serve_root / base_path.lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(DIST, dest)
    else:
        serve_root = DIST

    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(serve_root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}{base_path}"

    env = dict(os.environ)
    libs = [d for d in CHROME_LIBS if os.path.isdir(d)]
    if libs:
        env["LD_LIBRARY_PATH"] = ":".join(libs + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else []))
    exe = os.environ.get("CHROME_PATH", DEFAULT_CHROME)

    pages = ["/"] + report["pages"]["certs"] + report["pages"]["questions"] + report["pages"]["categories"] + \
            [report["pages"]["schedule"], report["pages"]["method"], report["pages"]["factcheck"],
             report["pages"]["findings"], report["pages"]["data"], report["pages"]["lab"], "/404.html"]

    CONTRAST_JS = r"""
    () => {
      function lum(c) {
        const m = c.match(/[\d.]+/g).map(Number);
        const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]);
      }
      function bg(el) {
        let e = el;
        while (e) {
          const s = getComputedStyle(e);
          const c = s.backgroundColor;
          if (c && c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c;
          e = e.parentElement;
        }
        return 'rgb(244, 239, 226)';
      }
      const res = [];
      const sels = ['p', '.src', '.jnote', '.stamp', '.btn', '.nav a', '.finding__label', '.tag', '.filters__label', '.jai', '.tl__note', '.cell-note', 'a',
                    '.receipt__v', '.receipt__k', '.receipt__links', '.suheom__today', '.checklist__sum', '.urlpath', '.omit-chip', '.suheom__badge', '.suheom__meta', '.suheom__total'];
      for (const sel of sels) {
        const el = document.querySelector(sel);
        if (!el) continue;
        const s = getComputedStyle(el);
        const L1 = lum(s.color), L2 = lum(bg(el));
        const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
        const size = parseFloat(s.fontSize), w = parseInt(s.fontWeight) || 400;
        const large = size >= 24 || (size >= 18.66 && w >= 700);
        res.push({sel, ratio: Math.round(ratio * 100) / 100, size, weight: w, large, color: s.color});
      }
      return res;
    }
    """

    with sync_playwright() as p:
        if os.path.exists(exe):
            browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"], env=env)
        else:
            browser = p.chromium.launch(args=["--no-sandbox"], env=env)

        def open_page(path, width=390, height=844, actions=None):
            ctx = browser.new_context(viewport={"width": width, "height": height})
            page = ctx.new_page()
            errs = []
            page.on("console", lambda m: errs.append(f"console:{m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(f"pageerror:{e}"))
            page.on("requestfailed", lambda r: errs.append(f"reqfail:{r.url}"))
            resp = page.goto(base + path, wait_until="networkidle")
            page.evaluate("document.fonts && document.fonts.ready")
            page.wait_for_timeout(150)
            if actions:
                actions(page)
            return ctx, page, errs, resp

        # 1) 모든 페이지 390px: 200, 넘침 0, h1, title, 출처 문구, 콘솔 오류
        min_contrast = {"ratio": 99, "sel": ""}
        for path in pages:
            ctx, page, errs, resp = open_page(path)
            st = resp.status if resp else 0
            if st != 200:
                errors.append(f"{path}: HTTP {st}")
            m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth, h1: document.querySelectorAll('h1').length, t: document.title})")
            if m["sw"] > m["iw"]:
                errors.append(f"{path}: horizontal overflow {m['sw']} > {m['iw']} at 390")
            if not m["t"].strip():
                errors.append(f"{path}: empty title")
            if errs:
                errors.append(f"{path}: console errors {errs[:2]}")
            body_text = page.inner_text("body")
            if "출처: GenRank.com" not in body_text and path != "/404.html":
                errors.append(f"{path}: no '출처: GenRank.com' in visible text")
            if path == "/":
                for c in page.evaluate(CONTRAST_JS):
                    if c["ratio"] < min_contrast["ratio"]:
                        min_contrast = {"ratio": c["ratio"], "sel": c["sel"]}
                    need = 3.0 if c["large"] else 4.5
                    if c["ratio"] < need:
                        errors.append(f"contrast {c['sel']} on /: {c['ratio']} < {need}")
            ctx.close()

        # 2) 다른 폭에서 넘침 확인 (360, 375, 1280)
        for w, h in [(360, 800), (375, 812), (1280, 900)]:
            for path in ["/", "/cert/electrician-craftsman/", "/q/learning-best-general-2/", "/schedule/", "/method/",
                         "/factcheck/", "/findings/", "/data/", "/lab/"]:
                ctx, page, errs, resp = open_page(path, w, h)
                m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
                if m["sw"] > m["iw"]:
                    errors.append(f"{path}: overflow at {w}px ({m['sw']} > {m['iw']})")
                if errs:
                    errors.append(f"{path}@{w}: console errors {errs[:2]}")
                ctx.close()

        # 3) 상태 화면
        for st_name, needle in [("empty", "조건에 맞는 자격증이 없습니다"), ("slow", "응답이 늦어지고 있습니다"), ("error", "불러오지 못했습니다")]:
            ctx, page, errs, resp = open_page(f"/?state={st_name}")
            vis = page.evaluate("""(n) => { const b = document.getElementById('state-' + n); if (!b) return false; const r = b.getBoundingClientRect(); return !b.hidden && r.width > 0 && getComputedStyle(document.getElementById('state-panel')).display !== 'none'; }""", st_name)
            txt = page.inner_text("#state-" + st_name) if vis else ""
            if not vis or needle not in txt:
                errors.append(f"state={st_name}: panel not visible or text missing")
            ctx.close()

        # 4) 필터·상황 칩·내 접수표 동작
        ctx, page, errs, resp = open_page("/")
        page.click(".chip[data-chip='worker']")
        page.wait_for_timeout(200)
        first = page.evaluate("() => { const r = document.querySelector('#jeopsu-table tr.jrow:not([hidden])'); return r ? r.dataset.slug : null; }")
        if worker_first and first != worker_first:
            errors.append(f"worker chip: first row is {first}, expected {worker_first}")
        n_worker = page.evaluate("() => document.querySelectorAll('#jeopsu-table tr.jrow:not([hidden])').length")
        if worker_rows and n_worker != worker_rows:
            errors.append(f"worker chip: visible rows {n_worker} != {worker_rows}")
        page.click(".chip[data-chip='midlife']")
        page.click(".fbtn[data-budget='60000']")
        page.check("#f-noprereq")
        page.wait_for_timeout(200)
        n_filtered = page.evaluate("() => document.querySelectorAll('#jeopsu-table tr.jrow:not([hidden])').length")
        if not (1 <= n_filtered < max(n_worker, 2)):
            errors.append(f"budget+noprereq filter: visible rows {n_filtered}")
        page.click("#f-showall")
        page.wait_for_timeout(200)
        n_all = page.evaluate("() => document.querySelectorAll('#jeopsu-table tr.jrow:not([hidden])').length")
        if n_all <= n_filtered:
            errors.append(f"showall: rows did not increase ({n_filtered} → {n_all})")
        ctx.close()

        # 5) 내 접수표(localStorage) + cert 담기
        ctx, page, errs, resp = open_page("/cert/electrician-craftsman/")
        page.click("[data-add-cert='electrician-craftsman']")
        page.wait_for_timeout(200)
        saved = page.evaluate("() => localStorage.getItem('jeopsupyo.my.v1')")
        if not saved or "electrician-craftsman" not in saved:
            errors.append(f"my list: not saved after add ({saved})")
        page.goto(base + "/", wait_until="networkidle")
        page.wait_for_timeout(200)
        cnt = page.inner_text("#nav-my-count")
        my_items = page.evaluate("() => document.querySelectorAll('#my-list li').length")
        if cnt != "1" or my_items != 1:
            errors.append(f"my list on home: count={cnt} items={my_items}")
        ctx.close()

        # 6) 첫 화면 수험표 만들기 (상황·예산·선행 → top 3, PNG/ICS/인쇄 버튼)
        ctx, page, errs, resp = open_page("/")
        n_top = page.evaluate("() => document.querySelectorAll('#suheom-list li').length")
        if n_top != 3:
            errors.append(f"builder: default top items {n_top} != 3")
        # v3: 390×844 첫 화면(스크롤 0) 안에 기본 수험표 결과(1순위·D-day·합계·PNG/ICS 버튼)가 보여야 한다
        fold = page.evaluate("""() => {
          const vh = window.innerHeight;
          const rect = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {top: Math.round(r.top + window.scrollY), bottom: Math.round(r.bottom + window.scrollY), x: Math.round(r.x), w: Math.round(r.width), h: Math.round(r.height)}; };
          return {
            vh,
            h1: rect('.hero__h1'),
            sway: rect('#sway'),
            swaySel: rect('#sway-q'),
            swayVerdict: rect('#sway-verdict'),
            swayHead: rect('#sway-grid thead'),
            swayRow1: rect('#sway-rows tr'),
            swayCheck: rect('#sway-check'),
            diag: rect('#diag'),
            diagSel: rect('#diag-cert'),
            diagVerdict: rect('#diag-verdict'),
            diagFirst: rect('#diag-check .diag-item'),
            diagAi: rect('#diag-ai'),
            receipt: rect('#receipt'),
            today: rect('#suheom-today'),
            first: rect('#suheom-list .suheom__name'),
            total: rect('#suheom-total'),
            png: rect('#suheom-png'), ics: rect('#suheom-ics'),
            emptyHidden: document.getElementById('suheom-empty').hidden,
            ret: rect('#return-reason'),
            retNow: rect('.return__now'),
            when: document.querySelector('.hero__when') ? document.querySelector('.hero__when').textContent : null
          };
        }""")
        for key in ("sway", "swaySel", "swayVerdict", "swayHead", "swayRow1"):
            box = fold.get(key)
            if not box or box["top"] < 0 or (box["top"] > fold["vh"] if key == "sway" else box["bottom"] > fold["vh"]):
                errors.append(f"fold: {key} not visible in first 390x844 screen ({box})")
        print("[browser] 390x844 fold:", {k: fold[k] for k in ("h1", "sway", "swaySel", "swayVerdict", "swayHead", "swayRow1", "swayCheck", "diag", "receipt", "ret", "retNow")})
        if fold.get("when") != "여는 순간":
            errors.append(f"hero: missing '여는 순간' label under h1 ({fold.get('when')})")
        rt, rc = fold.get("ret"), fold.get("receipt")
        if not rt or not rc or rt["top"] - rc["bottom"] > 24:
            errors.append(f"fold: '다시 찾아올 이유' not right below the receipt ({rt}, {rc})")
        if not fold.get("emptyHidden"):
            errors.append("builder: empty message visible on default state")
        first_name = page.evaluate("() => { const a = document.querySelector('#suheom-list .suheom__name'); return a ? a.textContent : null; }")
        if not first_name:
            errors.append("builder: no first name")
        ctx.close()

        # 6-1) v8: 수험표 발급기(첫 화면 바로 아래 섹션) — 예산·선행·상황 칩 → top 3 갱신, 배지·칩·GenRank 링크 유지
        ctx, page, errs, resp = open_page("/")
        n_top = page.evaluate("() => document.querySelectorAll('#suheom-list li').length")
        if n_top != 3:
            errors.append(f"builder: default top items {n_top} != 3")
        if page.is_hidden("#suheom-png") or page.is_hidden("#suheom-ics") or page.is_hidden("#suheom-print"):
            errors.append("builder: action buttons hidden")
        page.click(".bchip[data-budget='60000']")
        page.check("#b-noprereq")
        page.wait_for_timeout(200)
        names = page.evaluate("() => Array.from(document.querySelectorAll('#suheom-list .suheom__name')).map(a => a.textContent)")
        if not names:
            errors.append("builder: empty after budget+noprereq")
        page.click(".chip[data-chip='worker']")
        page.wait_for_timeout(200)
        w_first = page.evaluate("() => { const a = document.querySelector('#suheom-list .suheom__name'); return a ? a.textContent : null; }")
        if not w_first:
            errors.append("builder: worker chip cleared list")
        w_badges = page.evaluate("() => document.querySelectorAll('#suheom-list .suheom__badge').length")
        w_chips = page.evaluate("() => document.querySelectorAll('#suheom-list .omit-chip').length")
        w_gr = page.evaluate("() => document.querySelectorAll('#suheom-list .suheom__gr').length")
        if w_badges != 3 or w_chips < 3 or w_gr != 3:
            errors.append(f"builder: worker re-render badges={w_badges} chips={w_chips} genrank={w_gr}")
        ctx.close()

        # 6-2) v7 접수 체크리스트: 펼치고 체크 → 새로고침 후 유지
        ctx, page, errs, resp = open_page("/")
        page.click("#checklist summary")
        page.wait_for_timeout(120)
        page.check("#checklist input[data-check='elig']")
        page.wait_for_timeout(120)
        c1 = page.inner_text("#checklist-count").strip()
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(250)
        c2 = page.inner_text("#checklist-count").strip()
        checked = page.evaluate("() => document.querySelector(\"#checklist input[data-check='elig']\").checked")
        if c1 != "1/4" or c2 != "1/4" or not checked:
            errors.append(f"checklist: after check={c1!r}, after reload={c2!r}, checked={checked}")
        ctx.close()

        # 7) 팩트체크 필터·모델 필터
        ctx, page, errs, resp = open_page("/factcheck/")
        total_claims = page.evaluate("() => document.querySelectorAll('#claim-list .claim').length")
        if total_claims < 12:
            errors.append(f"factcheck: claims {total_claims} < 12")
        page.click("[data-claim-type='fee']")
        page.wait_for_timeout(150)
        vis = page.evaluate("() => Array.from(document.querySelectorAll('#claim-list .claim')).filter(a => !a.hidden).length")
        if vis != 1:
            errors.append(f"factcheck: fee filter shows {vis} claims (expect 1)")
        page.click("[data-claim-type='all']")
        page.click(".modelbtn[data-model-filter='Naver AI Tab']")
        page.wait_for_timeout(150)
        vis2 = page.evaluate("() => Array.from(document.querySelectorAll('#claim-list .claim')).filter(a => !a.hidden).length")
        if vis2 != 3:
            errors.append(f"factcheck: Naver AI Tab filter shows {vis2} claims (expect 3)")
        if errs:
            errors.append(f"factcheck: console errors {errs[:2]}")
        ctx.close()

        # 7-1b) v10 9주 흔들림 지도: 질문 변경 → 표·판정 갱신, 이름 입력·칩 → 9주 성적표, 기록 밖 이름 → 1위 없음
        ctx, page, errs, resp = open_page("/")
        s0 = page.inner_text("#sway")
        if "9주 흔들림 지도" not in s0 or "전기기능사" not in s0:
            errors.append("sway: default card missing title / 전기기능사")
        if page.evaluate("() => document.querySelectorAll('#sway-q option').length") != 6:
            errors.append("sway: question options != 6")
        if page.evaluate("() => document.querySelectorAll('#sway-rows tr').length") < 6:
            errors.append("sway: default table rows < 6")
        if "8/8" not in page.inner_text("#sway-stamp"):
            errors.append(f"sway: default stamp not 8/8 ({page.inner_text('#sway-stamp')!r})")
        page.select_option("#sway-q", "education-certification-best-general")
        page.wait_for_timeout(200)
        if "공단기" not in page.inner_text("#sway-rows") or "9/9" not in page.inner_text("#sway-rows"):
            errors.append("sway: select 9급 question did not render 공단기 9/9")
        if "9주 내내 1위 <b>1개</b>" not in page.inner_html("#sway-verdict"):
            errors.append(f"sway: 9급 verdict missing stable 1 ({page.inner_text('#sway-verdict')!r})")
        page.select_option("#sway-q", "learning-best-general-2")
        page.wait_for_timeout(200)
        page.fill("#sway-name", "전기기능사")
        page.click("#sway-check")
        page.wait_for_timeout(150)
        o1 = page.inner_text("#sway-me-out")
        if "7주 1위" not in o1 or "단골 1위" not in o1:
            errors.append(f"sway: lookup 전기기능사 unexpected: {o1[:90]!r}")
        if "2027 접수표" not in o1:
            errors.append("sway: lookup 전기기능사 missing cert link")
        page.fill("#sway-name", "한식조리기능사")
        page.click("#sway-check")
        page.wait_for_timeout(150)
        o2 = page.inner_text("#sway-me-out")
        if "1위 없음" not in o2:
            errors.append(f"sway: unknown name not reported as 1위 없음: {o2[:90]!r}")
        page.click("#sway-chips .schip")
        page.wait_for_timeout(120)
        o3 = page.inner_text("#sway-me-out")
        if "주 1위" not in o3:
            errors.append(f"sway: chip click did not run lookup: {o3[:90]!r}")
        if errs:
            errors.append(f"sway: console errors {errs[:2]}")
        ctx.close()

        # 7-2) v9 실격 예방 접수 진단서: 시험 변경 → 판정·체크리스트 8칸·AI 6곳 갱신, 36답변 재계산 일치, 체크 저장, .ics 다운로드
        ctx, page, errs, resp = open_page("/")
        opt_n = page.evaluate("() => document.querySelectorAll('#diag-cert option').length")
        if opt_n < 15:
            errors.append(f"diag: cert options {opt_n} < 15")
        t0 = page.inner_text("#diag")
        if "실격 예방 접수 진단서" not in t0 or "지금 접수 가능" not in t0:
            errors.append("diag: default card missing title / verdict")
        if page.evaluate("() => document.querySelectorAll('#diag-check .diag-item').length") != 8:
            errors.append("diag: default checklist items != 8")
        if page.evaluate("() => document.querySelectorAll('#diag-ai-models .diag-ai__m').length") < 6:
            errors.append("diag: AI model rows < 6")
        r0 = page.inner_text("#diag-recount-out")
        if "✓ 화면 숫자와 같음" not in r0:
            errors.append(f"diag: browser recount not matching server numbers: {r0[:80]!r}")
        page.select_option("#diag-cert", "care-worker")
        page.wait_for_timeout(200)
        t1 = page.inner_text("#diag")
        if "요양보호사" not in t1 or t1 == t0:
            errors.append("diag: select care-worker did not update card")
        if "선행 요건 먼저 확인" not in t1 or "320시간" not in t1:
            errors.append("diag: care-worker missing prerequisite verdict / 320시간")
        if "교육 이수 확인" not in t1:
            errors.append("diag: care-worker missing docs chip")
        r1 = page.inner_text("#diag-recount-out")
        if "요양보호사" not in r1 or "✓ 화면 숫자와 같음" not in r1:
            errors.append(f"diag: care-worker recount mismatch: {r1[:80]!r}")
        page.select_option("#diag-cert", "industrial-safety-engineer")
        page.wait_for_timeout(150)
        if "응시자격 증빙서류 제출 대상" not in page.inner_text("#diag"):
            errors.append("diag: industrial-safety-engineer missing docs required line")
        page.select_option("#diag-cert", "electrician-craftsman")
        page.wait_for_timeout(150)
        if "지금 접수 가능" not in page.inner_text("#diag"):
            errors.append("diag: electrician back to default missing '지금 접수 가능'")
        # 체크박스 저장(localStorage) 후 새로고침 유지
        page.check("#diag-check input[data-diag-check='account']")
        page.wait_for_timeout(150)
        p1 = page.inner_text("#diag-progress-n").strip()
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(250)
        p2 = page.inner_text("#diag-progress-n").strip()
        ck = page.evaluate("() => document.querySelector(\"#diag-check input[data-diag-check='account']\").checked")
        if p1 != "2/8" or p2 != "2/8" or not ck:
            errors.append(f"diag: checklist after check={p1!r}, after reload={p2!r}, checked={ck}")
        page.click("#diag-recount")
        page.wait_for_timeout(120)
        if "✓ 화면 숫자와 같음" not in page.inner_text("#diag-recount-out"):
            errors.append("diag: recount button output mismatch")
        try:
            with page.expect_download(timeout=4000) as dl:
                page.click("#diag-ics")
            if not dl.value.suggested_filename.endswith(".ics"):
                errors.append(f"diag: ics filename {dl.value.suggested_filename}")
        except Exception as e:
            errors.append(f"diag: ics download failed {e}")
        if errs:
            errors.append(f"diag: console errors {errs[:2]}")
        ctx.close()

        # 7-3) v8 /lab/ AI 답변 누락 진단기: 36답변 불러오기 → 진단서 → 36답변 전체 재집계
        ctx, page, errs, resp = open_page("/lab/")
        o_n = page.evaluate("() => document.querySelectorAll('#lab-sample option').length")
        if o_n != 37:
            errors.append(f"lab: sample options {o_n} != 37 (36 responses + placeholder)")
        page.select_option("#lab-sample", "0")
        page.click("#lab-load")
        page.wait_for_timeout(120)
        if len(page.input_value("#lab-text")) < 100:
            errors.append("lab: sample answer not loaded into textarea")
        page.click("#lab-run")
        page.wait_for_timeout(200)
        if page.evaluate("() => document.getElementById('lab-result').hidden"):
            errors.append("lab: result hidden after run")
        n_items = page.evaluate("() => document.querySelectorAll('#lab-list .lab-item').length")
        if n_items < 1:
            errors.append(f"lab: recognized certs {n_items} < 1 for sample answer")
        summary_txt = page.inner_text("#lab-summary")
        if "/" not in summary_txt or "접수일" not in summary_txt:
            errors.append("lab: summary missing counts")
        page.click("#lab-run36")
        page.wait_for_timeout(150)
        o36 = page.inner_text("#lab36-out")
        if "원서접수 0/36" not in o36 or "✓" not in o36:
            errors.append(f"lab: 36-answer recount mismatch: {o36!r}")
        page.click("#lab-clear")
        page.click("#lab-run")
        page.wait_for_timeout(100)
        if not page.evaluate("() => document.getElementById('lab-result').hidden"):
            errors.append("lab: result not hidden after clear")
        # 직접 붙여넣은 한국어 답변에서 접수일 누락을 잡는지 (테스트 문장)
        page.fill("#lab-text", "전기기능사는 응시 자격 제한이 없고 응시료는 30,000원입니다. 취업에 좋습니다.")
        page.click("#lab-run")
        page.wait_for_timeout(150)
        lab_txt = page.inner_text("#lab-list")
        if "접수일 없음" not in lab_txt or "응시료 다름" not in lab_txt:
            errors.append(f"lab: synthetic answer flags missing: {lab_txt[:120]!r}")
        if errs:
            errors.append(f"lab: console errors {errs[:2]}")
        ctx.close()

        # 8) 고대비 토글
        ctx, page, errs, resp = open_page("/")
        page.click("#theme-toggle")
        page.wait_for_timeout(100)
        th = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
        if th != "dark":
            errors.append(f"theme toggle: data-theme={th}")
        page.click("#theme-toggle")
        page.wait_for_timeout(100)
        th2 = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
        if th2 is not None:
            errors.append(f"theme toggle: did not revert ({th2})")
        ctx.close()

        browser.close()
    srv.shutdown()
    if base_path:
        shutil.rmtree(serve_root, ignore_errors=True)
    print(f"[browser] checked {len(pages)} pages @390 + 8 pages @360/375/1280 + 3 states + builder + filters + my list + factcheck filters + theme")
    print(f"[browser] min contrast: {min_contrast['ratio']} ({min_contrast['sel']})")
    print(f"[browser] errors: {len(errors)}")
    for e in errors[:40]:
        print("  [err]", e)
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--static", action="store_true")
    ap.add_argument("--browser", action="store_true")
    args = ap.parse_args()
    run_static = args.static or not (args.static or args.browser)
    run_browser = args.browser or not (args.static or args.browser)
    rp = DIST / "_build_report.json"
    if not rp.is_file():
        print("dist/_build_report.json 이 없습니다. 먼저 python build.py 를 실행하세요.", file=sys.stderr)
        sys.exit(2)
    report = json.loads(rp.read_text(encoding="utf-8"))
    errors = []
    if run_static:
        errors += check_static(report)
    if run_browser:
        errors += check_browser(report)
    if errors:
        print(f"[check] FAILED: {len(errors)} error(s)")
        sys.exit(1)
    print("[check] OK")


if __name__ == "__main__":
    main()
