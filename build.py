#!/usr/bin/env python3
"""접수표 — GenRank.com AI 추천 × 2027 공식 시험 공고 정적 사이트 빌더.

사용:
  python build.py [--site-url https://계정.github.io/저장소] [--today 2026-12-22]

입력:
  data/official/certs.json      공식 자료 원문 확인값 (수동 검증, 버전 관리)
  data/genrank/latest.json      GenRank.com API v2 수집본 또는 샘플 (fetch_genrank.py가 갱신)
  data/rules.json               'AI가 말해 주지 않은 것' 낱말 규칙
  data/questions.json           상황(칩)과 질문 설정
출력: dist/ (정적 HTML·CSS·JS·폰트·OG PNG·.ics·sitemap·robots)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote as urlquote
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"
DIST = ROOT / "dist"
KST = ZoneInfo("Asia/Seoul")

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
SITE_NAME = "접수표"
TAGLINE = "AI가 놓친 시험 일정, 2027 수험표로."

GENRANK = "https://www.genrank.com"
GR_METHODOLOGY_URL = f"{GENRANK}/methodology"


def gr_q_url(slug: str) -> str:
    return f"{GENRANK}/ko-kr/q/{slug}"


def gr_e_url(slug: str) -> str:
    """GenRank.com 브랜드(자격증) 엔티티 페이지. 한글 slug를 퍼센트 인코딩한다."""
    return f"{GENRANK}/ko-kr/e/{urlquote(str(slug), safe='')}"


def gr_c_url(key: str) -> str:
    return f"{GENRANK}/ko-kr/c/{key}"


def norm_name(s: str) -> str:
    return re.sub(r"[\s()\[\]·・,.\-]+", "", (s or "")).lower()


# ---------------------------------------------------------------- formatting
def parse_iso(s: str) -> date:
    return date.fromisoformat(s)


def md(iso: str) -> str:
    d = parse_iso(iso)
    return f"{d.month}.{d.day}({WEEKDAYS[d.weekday()]})"


def md_range(a: str | None, b: str | None) -> str:
    if not a:
        return "—"
    if not b or a == b:
        return md(a)
    return f"{md(a)}~{md(b)}"


def ymd(iso: str) -> str:
    d = parse_iso(iso)
    return f"{d.year}. {d.month}. {d.day}.({WEEKDAYS[d.weekday()]})"


def won(n) -> str:
    if n is None:
        return "—"
    return f"{int(n):,}원"


def short_names(names: list[str]) -> str:
    """'전산회계 1급', '전산회계 2급' → '전산회계 1·2급'. 같은 앞단어·'~급'일 때만 줄인다."""
    names = [n for n in names if n]
    if len(names) == 2:
        a, b = names[0].split(), names[1].split()
        if len(a) == 2 and len(b) == 2 and a[0] == b[0] and a[1].endswith("급") and b[1].endswith("급") and a[1][:-1] != b[1][:-1]:
            return f"{a[0]} {a[1][:-1]}·{b[1][:-1]}급"
    out = " · ".join(names[:2])
    if len(names) > 2:
        out += f" 외 {len(names) - 2}종목"
    return out


def dday_num(iso: str, today: date) -> int:
    return (parse_iso(iso) - today).days


def dday_text(iso: str, today: date | None = None) -> str:
    if today is None:
        today = today_kst()
    n = dday_num(iso, today)
    if n == 0:
        return "오늘"
    if n > 0:
        return f"D-{n}"
    return f"D+{-n}"


def today_kst() -> date:
    return datetime.now(KST).date()


def week_info(week_start: str) -> tuple[str, str]:
    """일요일 시작 주 → (2026-W52, 2026-52주). 월요일(주 시작 다음 날)의 ISO 주차를 쓴다."""
    ws = parse_iso(week_start)
    mon = ws + timedelta(days=1)
    iso = mon.isocalendar()
    return f"{iso.year}-W{iso.week:02d}", f"{iso.year}-{iso.week:02d}주"


# ---------------------------------------------------------------- events
def build_events(cert: dict) -> list[dict]:
    events: list[dict] = []
    kind = cert["examType"]
    for rnd in cert["schedule"].get("rounds", []):
        name = rnd["name"]

        def add(t, start, end, label, note=""):
            events.append(dict(type=t, start=start, end=end or start, label=label,
                               round_name=name, note=note or "", cert_slug=cert["slug"],
                               cert_name=cert["name"]))

        if rnd.get("regStart"):
            reg_end = rnd.get("regEnd")
            if not reg_end and rnd.get("examStart"):
                gap = cert.get("regCloseDays", 7 if kind == "rolling-cbt" else 4)
                reg_end = (parse_iso(rnd["examStart"]) - timedelta(days=gap)).isoformat()
            add("reg", rnd["regStart"], reg_end or rnd["regStart"], f"{name} 원서접수", rnd.get("regNote", ""))
        if rnd.get("examStart"):
            if rnd.get("practicalRegStart"):
                label = f"{name} 필기시험"
            else:
                label = f"{name} 시험"
            add("exam", rnd["examStart"], rnd.get("examEnd") or rnd["examStart"], label, rnd.get("passNote", ""))
        if rnd.get("passDate"):
            label = f"{name} 필기 합격 발표" if rnd.get("practicalRegStart") else f"{name} 합격 발표"
            add("pass", rnd["passDate"], rnd["passDate"], label)
        if rnd.get("practicalRegStart"):
            add("reg", rnd["practicalRegStart"], rnd.get("practicalRegEnd"), f"{name} 실기 원서접수")
            add("exam", rnd["practicalExamStart"], rnd.get("practicalExamEnd"), f"{name} 실기시험")
        if rnd.get("finalPass"):
            add("pass", rnd["finalPass"], rnd["finalPass"], f"{name} 최종 합격 발표 (1차)")
        if rnd.get("finalPass2"):
            add("pass", rnd["finalPass2"], rnd["finalPass2"], f"{name} 최종 합격 발표 (2차)")
    events.sort(key=lambda e: (e["start"], {"reg": 0, "exam": 1, "pass": 2}[e["type"]], e["end"]))
    return events


def pick_next_reg(events: list[dict], today: date):
    regs = [e for e in events if e["type"] == "reg"]
    ts = today.isoformat()
    for e in regs:
        if e["start"] <= ts <= e["end"]:
            return e, True
    for e in regs:
        if e["start"] > ts:
            return e, False
    return None, False


# ---------------------------------------------------------------- v8: reverse countdown & miss alarm
def rev_of(cert: dict, today: date) -> dict | None:
    """시험일에서 거꾸로 세는 접수 역산 + 놓침 경보 (공식 일정 이벤트에서만 계산)."""
    ev = cert.get("events") or []
    ts = today.isoformat()
    regs = [e for e in ev if e["type"] == "reg"]
    nxt, ongoing = None, False
    for e in regs:
        if e["start"] <= ts <= e["end"]:
            nxt, ongoing = e, True
            break
    if nxt is None:
        for e in regs:
            if e["start"] > ts:
                nxt = e
                break
    if nxt is None:
        return None
    exams = [e for e in ev if e["type"] == "exam" and e["start"] >= nxt["end"]]
    exam = exams[0] if exams else None
    passes = [e for e in ev if e["type"] == "pass" and exam and e["start"] >= exam["start"]]
    pass_ev = passes[0] if passes else None
    is_prac = "실기" in nxt["label"]
    after = [e for e in regs if e["start"] > nxt["end"]]
    next_any = after[0] if after else None
    next_same = next((e for e in after if ("실기" in e["label"]) == is_prac), None)

    def gap(e):
        return (parse_iso(e["start"]) - parse_iso(nxt["end"])).days

    rn = nxt.get("round_name") or ""
    nodes = [dict(key="reg_start", label="접수 시작", date=nxt["start"], cls="reg"),
             dict(key="reg_end", label="접수 마감", date=nxt["end"], cls="reg")]
    if exam:
        nodes.append(dict(key="exam", label=exam["label"].replace(rn + " ", "").strip() if rn else exam["label"],
                          date=exam["start"], cls="exam"))
    if pass_ev:
        nodes.append(dict(key="pass", label=pass_ev["label"].replace(rn + " ", "").strip() if rn else pass_ev["label"],
                          date=pass_ev["start"], cls="pass"))
    window = (parse_iso(nxt["end"]) - parse_iso(nxt["start"])).days + 1
    back_start = (parse_iso(exam["start"]) - parse_iso(nxt["start"])).days if exam else None
    back_end = (parse_iso(exam["start"]) - parse_iso(nxt["end"])).days if exam else None
    segs = []
    if next_same and next_any and next_any["start"] != next_same["start"]:
        segs.append(dict(kind="any", label=("다음 실기 접수" if "실기" in next_any["label"] else "다음 접수"), date=next_any["start"], gap=gap(next_any)))
        segs.append(dict(kind="same", label="다음 회차 접수", date=next_same["start"], gap=gap(next_same)))
    elif next_same:
        segs.append(dict(kind="same", label="다음 접수", date=next_same["start"], gap=gap(next_same)))
    elif next_any:
        segs.append(dict(kind="any", label=("다음 실기 접수" if "실기" in next_any["label"] else "다음 접수"), date=next_any["start"], gap=gap(next_any)))
    return dict(
        slug=cert["slug"], name=cert["name"], roundLabel=nxt["label"], round_name=rn,
        windowDays=window, ongoing=ongoing,
        regStart=nxt["start"], regEnd=nxt["end"],
        examDate=(exam["start"] if exam else None), examLabel=(exam["label"] if exam else ""),
        passDate=(pass_ev["start"] if pass_ev else None), passLabel=(pass_ev["label"] if pass_ev else ""),
        backStart=back_start, backEnd=back_end,
        nodes=nodes,
        nextSame=(dict(date=next_same["start"], label=next_same["label"], gap=gap(next_same), md=md(next_same["start"])) if next_same else None),
        nextAny=(dict(date=next_any["start"], label=next_any["label"], gap=gap(next_any), md=md(next_any["start"])) if next_any else None),
        warn=[dict(kind=s["kind"], label=s["label"], md=md(s["date"]), gap=f"+{s['gap']}일", date=s["date"]) for s in segs],
        noteHidden=(next_any is None and next_same is None),
    )


# ---------------------------------------------------------------- rules
def rule_hits(text: str, rule_fields: list[dict]) -> dict:
    low = (text or "").lower()
    return {f["key"]: any(p.lower() in low for p in f["patterns"]) for f in rule_fields}


def excerpt_around(text: str, name: str, width: int = 220) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    idx = text.lower().find(name.lower())
    if idx < 0:
        return text[:width] + ("…" if len(text) > width else "")
    start = 0
    for i in range(idx, -1, -1):
        if text[i] in ".!?\n":
            start = i + 1
            break
    end = len(text)
    for i in range(idx + len(name), len(text)):
        if text[i] in ".!?\n":
            end = i + 1
            break
    snip = text[start:end].strip()
    if len(snip) > width:
        rel = idx - start
        a = max(0, rel - width // 2)
        snip = ("…" if a > 0 else "") + snip[a:a + width].strip() + "…"
    return snip


# ---------------------------------------------------------------- OG images
_OG_FONT_CACHE: dict[str, str] | None = None


def og_fonts() -> dict[str, str]:
    """OG 이미지용 TTF 경로.

    환경에 CJK TTF(`/usr/share/fonts/pickle-hwp`, 또는 `JEOPSUPYO_OG_FONT_DIR`)가 있으면
    그대로 쓰고, 없으면(GitHub Actions 등) 저장소 `static/fonts/*.woff2` 서브셋을
    fontTools로 TTF로 변환해 임시 폴더에 둔다. 값은 커밋하지 않는다.
    """
    global _OG_FONT_CACHE
    if _OG_FONT_CACHE is not None:
        return _OG_FONT_CACHE
    sys_dir = Path(os.environ.get("JEOPSUPYO_OG_FONT_DIR", "/usr/share/fonts/pickle-hwp"))
    spec = {
        "serif": ("NotoSerifCJKkr-Regular.ttf", "NotoSerifKR-Regular.subset.woff2"),
        "sans": ("NotoSansCJKkr-Regular.ttf", "NotoSansKR-Regular.subset.woff2"),
        "mono": ("NotoSansMonoCJKkr-Regular.ttf", "NotoSansMonoKR-Regular.subset.woff2"),
    }
    if all((sys_dir / ttf).is_file() for ttf, _ in spec.values()):
        _OG_FONT_CACHE = {k: str(sys_dir / ttf) for k, (ttf, _) in spec.items()}
        return _OG_FONT_CACHE
    import tempfile
    from fontTools.ttLib import TTFont

    tmp = Path(tempfile.mkdtemp(prefix="jeopsupyo-ogfonts-"))
    out: dict[str, str] = {}
    for key, (ttf, woff2) in spec.items():
        font = TTFont(str(STATIC / "fonts" / woff2))
        font.flavor = None
        dest = tmp / ttf
        font.save(str(dest))
        font.close()
        out[key] = str(dest)
    _OG_FONT_CACHE = out
    return out


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        if draw.textlength(trial, font=font) > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def make_og(out_path: Path, title: str, sub: str, big: str | None, small: str, stamp_text: str,
            sample: bool = False, font_dir: str | None = None):
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 630
    PAPER = (244, 239, 226)
    INK = (21, 22, 26)
    NAVY = (29, 58, 95)
    STAMP = (200, 50, 43)
    SOFT = (88, 86, 78)
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    fonts = og_fonts()
    serif = fonts["serif"]
    sans = fonts["sans"]
    mono = fonts["mono"]
    f_brand = ImageFont.truetype(serif, 46)
    f_small = ImageFont.truetype(sans, 22)
    f_mono = ImageFont.truetype(mono, 22)
    f_title = ImageFont.truetype(serif, 66 if len(title) <= 18 else 54)
    f_big = ImageFont.truetype(mono, 34 if big and len(big) <= 28 else 28)
    f_sub = ImageFont.truetype(sans, 27)
    f_stamp = ImageFont.truetype(serif, 40)

    # frame rules
    d.rectangle([0, 0, W, 14], fill=INK)
    d.line([56, 118, W - 56, 118], fill=INK, width=2)
    d.line([56, 124, W - 56, 124], fill=INK, width=1)
    d.text((56, 40), "접수표", font=f_brand, fill=INK)
    d.text((56 + d.textlength("접수표", font=f_brand) + 18, 60), "2027년 자격증 접수표 · jeopsupyo", font=f_small, fill=SOFT)
    right = "출처: GenRank.com" + (" · 샘플" if sample else "")
    d.text((W - 56 - d.textlength(right, font=f_mono), 56), right, font=f_mono, fill=NAVY)

    # title
    y = 168
    for line in _wrap_text(d, title, f_title, W - 150)[:3]:
        d.text((56, y), line, font=f_title, fill=INK)
        y += int(f_title.size * 1.24)
    y += 10
    if big:
        for line in _wrap_text(d, big, f_big, W - 150)[:2]:
            d.text((56, y), line, font=f_big, fill=NAVY)
            y += int(f_big.size * 1.35)
    if sub:
        for line in _wrap_text(d, sub, f_sub, W - 150)[:2]:
            d.text((56, y), line, font=f_sub, fill=(58, 59, 64))
            y += int(f_sub.size * 1.4)

    # stamp (rotated)
    sw, sh = 168, 92
    st = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    sd.rectangle([6, 6, sw - 6, sh - 6], outline=STAMP + (255,), width=5)
    sd.rectangle([15, 15, sw - 15, sh - 15], outline=STAMP + (255,), width=1)
    tw = sd.textlength(stamp_text, font=f_stamp)
    sd.text(((sw - tw) / 2, 20), stamp_text, font=f_stamp, fill=STAMP + (255,))
    st = st.rotate(-8, expand=True, resample=Image.BICUBIC)
    img.paste(st, (W - 56 - st.width - 6, 176), st)

    # footer
    d.line([56, H - 96, W - 56, H - 96], fill=INK, width=1)
    d.text((56, H - 74), small, font=f_small, fill=SOFT)
    d.text((W - 56 - d.textlength("확인 2026-12-22 · 측정 2026-W52", font=f_mono), H - 74),
           "확인 2026-12-22 · 측정 2026-W52", font=f_mono, fill=SOFT)
    img.save(out_path, "PNG", optimize=True)


# ---------------------------------------------------------------- ICS
def ics_escape(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def make_ics(events: list[dict], calname: str, site_url: str) -> str:
    stamp = "20261222T000000Z"
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//jeopsupyo//2027 jeopsupyo//KO",
           "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{ics_escape(calname)}",
           "X-WR-TIMEZONE:Asia/Seoul"]
    for ev in events:
        dtstart = ev["start"].replace("-", "")
        dtend = (parse_iso(ev["end"]) + timedelta(days=1)).strftime("%Y%m%d")
        uid = hashlib.sha1(f"{ev['cert_slug']}|{ev['label']}|{ev['start']}".encode()).hexdigest()[:16]
        desc = f"{ev['cert_name']} {ev['label']} · {md_range(ev['start'], ev['end'])}"
        if ev.get("note"):
            desc += f" · {ev['note']}"
        desc += " · 공식 자료 확인 2026-12-22 · 접수표"
        out += ["BEGIN:VEVENT", f"UID:{uid}@jeopsupyo", f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{dtstart}", f"DTEND;VALUE=DATE:{dtend}",
                f"SUMMARY:{ics_escape(ev['cert_name'] + ' ' + ev['label'])}",
                f"DESCRIPTION:{ics_escape(desc)}",
                f"URL:{site_url}/cert/{ev['cert_slug']}/"]
        if ev.get("type") == "reg":
            # v7: 접수 시작일 09:00 KST(=00:00 UTC) 알람 — 달력에 담으면 그날 아침에 울린다
            out += ["BEGIN:VALARM", "ACTION:DISPLAY",
                    f"DESCRIPTION:{ics_escape(ev['cert_name'] + ' ' + ev['label'] + ' 오늘 시작 — 원서접수')}",
                    f"TRIGGER;VALUE=DATE-TIME:{dtstart}T000000Z", "END:VALARM"]
        out += ["END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


# ---------------------------------------------------------------- claims / scorecard
def make_cert_matcher(certs: list[dict]):
    amap: dict[str, str] = {}
    for c in certs:
        for a in [c["name"]] + c.get("aliases", []):
            k = norm_name(a)
            if k:
                amap.setdefault(k, c["slug"])

    def match(name: str):
        k = norm_name(name)
        if not k:
            return None
        if k in amap:
            return amap[k]
        for alias, slug in amap.items():
            if len(alias) >= 4 and (alias in k or k in alias):
                return slug
        return None

    return match


# ---------------------------------------------------------------- main build
def build(site_url: str, today: date | None = None):
    today = today or today_kst()
    site_url = site_url.rstrip("/")
    # GitHub Pages 프로젝트 사이트(/<저장소>)처럼 하위 경로에 배포해도 링크가 맞도록
    # 사이트 내부 링크·정적 자산에는 site_url 의 경로 부분을 붙인다(도메인 루트면 "").
    base_path = urlparse(site_url).path.rstrip("/")

    official = json.loads((DATA / "official" / "certs.json").read_text(encoding="utf-8"))
    rules = json.loads((DATA / "rules.json").read_text(encoding="utf-8"))
    qcfg = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    factcheck = json.loads((DATA / "factcheck.json").read_text(encoding="utf-8"))
    gr = json.loads((DATA / "genrank" / "latest.json").read_text(encoding="utf-8"))

    SRC = official["sources"]
    certs = official["certs"]
    for c in certs:
        c["_events"] = build_events(c)

    # --- week labels
    wcode, wlabel = week_info(gr["week_start"])
    gr["week_code"] = wcode
    gr["week_label"] = wlabel
    next_ws = (parse_iso(gr["week_start"]) + timedelta(days=7)).isoformat()
    gr["next_week_start"] = next_ws
    sample = gr.get("mode") == "sample"

    rule_fields = rules["fields"]

    # --- cert derived fields
    cert_by_slug = {c["slug"]: c for c in certs}
    max_practical = max((c for c in certs if c["fee"].get("practical")), key=lambda c: c["fee"]["practical"])
    gisa_practical = next((c for c in certs if c["grade"] == "기사" and c["fee"].get("practical")), None)
    forklift = cert_by_slug.get("forklift-craftsman")

    for c in certs:
        ev = c["_events"]
        c["events"] = ev
        c["rev"] = rev_of(c, today)
        nr, ongoing = pick_next_reg(ev, today)
        if nr:
            d = dday_num(nr["start"], today)
            c["next_reg"] = dict(start=nr["start"], end=nr["end"], label=md_range(nr["start"], nr["end"]),
                                 name=nr["label"], dday=d, dday_text=dday_text(nr["start"], today), ongoing=ongoing)
        else:
            c["next_reg"] = None
        c["next_reg_line"] = (f"다음 접수 {c['next_reg']['label']}" if c["next_reg"] else "2027년 접수 일정 없음")
        if nr:
            if ongoing:
                c["status_stamp"] = "접수 중"
                c["status_text"] = f"원서접수 중 · {c['next_reg']['label']} · {nr['label']}"
            else:
                c["status_stamp"] = dday_text(nr["start"], today)
                c["status_text"] = f"다음 원서접수 {nr['label']} · {c['next_reg']['label']} (시작까지 {max(0, dday_num(nr['start'], today))}일)"
        else:
            c["status_stamp"] = "일정 없음"
            c["status_text"] = "2027년 남은 원서접수 일정이 없습니다."

        has_practical = any(r.get("practicalRegStart") for r in c["schedule"].get("rounds", []))
        c["has_practical"] = has_practical
        c["exam_col_label"] = "필기시험" if has_practical else "시험일"
        rows = []
        for r in c["schedule"].get("rounds", []):
            reg_end = r.get("regEnd")
            if not reg_end and r.get("regStart") and r.get("examStart"):
                gap = c.get("regCloseDays", 7 if c["examType"] == "rolling-cbt" else 4)
                reg_end = (parse_iso(r["examStart"]) - timedelta(days=gap)).isoformat()
            if r.get("passDate") and r.get("finalPass"):
                pass_txt = f"필기 {md(r['passDate'])} · 최종 {md(r['finalPass'])}" + (f"/{md(r['finalPass2'])}" if r.get("finalPass2") else "")
            elif r.get("passDate"):
                pass_txt = md(r["passDate"]) + (" (필기)" if has_practical else "")
            else:
                pass_txt = r.get("passNote", "—")
            rows.append(dict(
                name=r["name"],
                reg=md_range(r.get("regStart"), reg_end),
                reg_note=r.get("regNote", ""),
                exam=md_range(r.get("examStart"), r.get("examEnd")),
                pass_txt=pass_txt,
                prac_reg=md_range(r.get("practicalRegStart"), r.get("practicalRegEnd")),
                prac_exam=md_range(r.get("practicalExamStart"), r.get("practicalExamEnd")),
            ))
        # template uses r.pass ; map
        for r in rows:
            r["pass"] = r.pop("pass_txt")
        c["rounds_view"] = rows
        c["schedule_note"] = c["schedule"].get("note", "")
        c["schedule_extra"] = ""
        if c["schedule"].get("kind") == "regular" and c["grade"] == "기능사":
            c["schedule_extra"] = "필기 합격자는 합격자 발표일부터 2년간 필기시험이 면제됩니다. 실기시험은 필기 합격자 발표 다음 날부터 접수할 수 있습니다."
        if c["schedule"].get("kind") == "always":
            c["schedule_extra"] = "위 표는 첫 회차입니다. 2027년 상시검정은 필기 36회(1.5~12.17)·실기 20회(1.7~12.23)로 운영되며 회차별 일정은 공고 별첨 1·2에 있습니다."

        sched_src = SRC.get(c["schedule"].get("source"), {})
        c["notice_url"] = sched_src.get("url", "")
        c["notice_label"] = sched_src.get("label", "공식 공고")
        # v4: 공식 원문 대조 배지 (예: 큐넷 제2026-195호 · 국시원 제2026-127호) + 정정 칩
        m_notice = re.search(r"제\s*(\d{4}-\d+)호", c["notice_label"])
        if m_notice:
            if "국시원" in c["notice_label"] or "보건의료인" in c["notice_label"]:
                org_short = "국시원"
            elif "한국산업인력공단" in c["notice_label"]:
                org_short = "큐넷"
            else:
                org_short = c["organizer"].split("·")[-1].strip()
            c["official_badge"] = f"{org_short} 제{m_notice.group(1)}호"
        else:
            c["official_badge"] = f"{c['organizer'].split('·')[-1].strip()} 기준"
        corr = c.get("correction")
        if corr:
            mf = re.search(r"(\d+)\s*시간", corr.get("from", ""))
            mt = re.search(r"(\d+)\s*시간", corr.get("to", ""))
            my = re.search(r"(20\d{2})", corr.get("to", ""))
            if mf and mt:
                c["correction_chip"] = f"{my.group(1) + ' 개정 ' if my else ''}{mt.group(1)}시간 정정"
            else:
                c["correction_chip"] = "교육시간 정정"
        else:
            c["correction_chip"] = ""
        c["fee_source_label"] = c["fee"].get("sourceLabel", "시행기관 수수료 안내")
        if c["fee"].get("source") and not str(c["fee"]["source"]).startswith("http"):
            c["fee"]["source"] = SRC.get(c["fee"]["source"], {}).get("url", "")

        c["elig"] = dict(c["eligibility"])
        c["elig"]["source_url"] = SRC[c["eligibility"]["source"]]["url"]
        c["elig"]["source_label"] = SRC[c["eligibility"]["source"]]["label"]
        c["prereq"] = bool(c["eligibility"]["prereqFlag"])

        total = c["fee"].get("total")
        if total:
            c["fee_text"] = won(total)
            if has_practical:
                c["fee_sub"] = f"필기 {won(c['fee']['written'])} + 실기 {won(c['fee']['practical'])}"
            elif c["kind"] == "국가전문자격":
                c["fee_sub"] = f"1차 {won(c['fee']['written'])} + 2차 {won(c['fee']['practical'])}"
            else:
                c["fee_sub"] = "단일 응시료"
            c["fee_sort"] = total
        else:
            c["fee_text"] = "응시료 없음"
            c["fee_sub"] = "발급 50,000원(협회 안내)"
            c["fee_sort"] = ""

        # fee comparison line
        c["fee_compare"] = ""
        if c["slug"] == "electrician-craftsman" and forklift and gisa_practical:
            r1 = round(c["fee"]["practical"] / forklift["fee"]["practical"], 1)
            r2 = round(c["fee"]["practical"] / gisa_practical["fee"]["practical"], 1)
            c["fee_compare"] = (f"같은 기능사인 지게차운전기능사 실기({won(forklift['fee']['practical'])})의 {r1}배, "
                                f"기사 등급인 {gisa_practical['name']} 실기({won(gisa_practical['fee']['practical'])})의 {r2}배입니다. "
                                "등급이 높을수록 응시료가 비싸다는 통념과 어긋납니다(2026-12-22 큐넷 수수료 확인).")
        elif has_practical and c["fee"].get("practical", 0) >= 50000 and c["slug"] != "electrician-craftsman":
            r1 = round(c["fee"]["practical"] / 14500, 1)
            c["fee_compare"] = f"실기 응시료 {won(c['fee']['practical'])}은 기능사 필기 응시료(14,500원)의 {r1}배입니다."

        # sources list
        sl, seen = [], set()
        for label, url in [(c["fee_source_label"], c["fee"]["source"]),
                           (c["elig"]["source_label"], c["elig"]["source_url"])] + \
                          [(SRC[k]["label"], SRC[k]["url"]) for k in c.get("sources", []) if k in SRC]:
            if url not in seen:
                seen.add(url)
                sl.append(dict(label=label, url=url))
        c["source_list"] = sl
        c["apply_label"] = ("큐넷 원서접수 페이지 열기" if c["qnet"] else "주관처 접수 페이지 열기")
        c["jan_reg"] = any(e["type"] == "reg" and e["start"].startswith("2027-01") for e in c["events"])
        c["applyUrl"] = c.get("applyUrl", "https://www.q-net.or.kr/")

    # --- v8: 역산 기본값(전기기능사)과 놓침 경보 집계 (위 이벤트에서만 계산)
    revs = {c["slug"]: c["rev"] for c in certs if c.get("rev")}
    rev_order = [c["slug"] for c in certs if c.get("rev")]
    rev_default = revs.get("electrician-craftsman") or (revs[rev_order[0]] if rev_order else None)
    h1_gap = None
    if rev_default:
        if rev_default.get("nextSame"):
            h1_gap = rev_default["nextSame"]["gap"]
        elif rev_default.get("nextAny"):
            h1_gap = rev_default["nextAny"]["gap"]
    narrow = sorted([r for r in revs.values()
                     if r["windowDays"] <= 2 and cert_by_slug[r["slug"]]["examType"] != "rolling-cbt"],
                    key=lambda r: (r["regStart"], r["name"]))
    jan_revs = [r for r in revs.values() if r["regStart"].startswith("2027-01")]
    ext = [r for r in jan_revs if r.get("nextSame")]
    longest = []
    longest_date = ""
    if ext:
        mx = max(r["nextSame"]["gap"] for r in ext)
        longest = [r for r in ext if r["nextSame"]["gap"] == mx]
        longest_date = longest[0]["nextSame"]["date"]
    soonest_rev = []
    soonest_gap = None
    for r in revs.values():
        g = r["nextSame"]["gap"] if r.get("nextSame") else (r["nextAny"]["gap"] if r.get("nextAny") else None)
        if g is not None and (soonest_gap is None or g < soonest_gap):
            soonest_gap = g
    if soonest_gap is not None:
        soonest_rev = [r for r in revs.values()
                       if (r["nextSame"]["gap"] if r.get("nextSame") else (r["nextAny"]["gap"] if r.get("nextAny") else None)) == soonest_gap]
    miss = dict(
        narrow=[dict(name=r["name"], slug=r["slug"], start=r["regStart"], end=r["regEnd"], md=md_range(r["regStart"], r["regEnd"]),
                     days=r["windowDays"]) for r in narrow],
        narrow_n=len(narrow),
        longest_n=len(longest),
        longest_names=[r["name"] for r in longest],
        longest_gap=(longest[0]["nextSame"]["gap"] if longest else None),
        longest_date=longest_date,
        longest_md=(md(longest_date) if longest_date else ""),
        soonest_n=len(soonest_rev),
        soonest_names=[r["name"] for r in soonest_rev],
        soonest_gap=soonest_gap,
        jan_n=len(jan_revs),
        rev_n=len(revs),
    )

    # --- process GenRank dataset
    questions = gr.get("questions", [])
    q_by_slug = {q["slug"]: q for q in questions}
    audiences_cfg = qcfg.get("audiences", [])
    audiences = []
    for a in audiences_cfg:
        q = q_by_slug.get(a["question_slug"])
        if not q:
            q = next((x for x in questions if x.get("role") == f"audience:{a['key']}"), None)
        if q:
            audiences.append(dict(a, resolved_slug=q["slug"], text=q["text"]))
    role_labels = {
        "midlife": "40~50대 재취업 질문", "worker": "직장인 자기계발 질문",
        "study:academy": "자격증 학원·인강 질문", "study:app": "자격증 기출문제 앱 질문",
        "study:public-academy": "공무원 및 자격증 학원 질문",
    }

    # per-question processing
    cert_ai = {c["slug"]: [] for c in certs}
    all_responses = []
    for q in questions:
        responses = q.get("responses", [])
        q["responses"] = responses
        qstats = {f["key"]: 0 for f in rule_fields}
        for r in responses:
            hits = rule_hits(r.get("response_text", ""), rule_fields)
            r["_hits"] = hits
            all_responses.append((q, r, hits))
            for k, v in hits.items():
                if v:
                    qstats[k] += 1
        q["_stats"] = qstats
        q["_n"] = len(responses)
        q["role_label"] = role_labels.get(q.get("role", ""), "")
        q["genrank_url"] = f"https://www.genrank.com/ko-kr/q/{q['slug']}"
        q["role_key"] = q.get("role", "").split(":")[-1] if q.get("role", "").startswith("audience:") else None
        q["audience_key"] = q["role_key"] if q.get("role", "").startswith("audience:") else None

        # entity mention counts from responses
        for e in q.get("entities", []):
            names = {e["name"], e.get("slug", "")}
            mention_n = 0
            for r in responses:
                rnames = {x["name"] for x in r.get("entities", [])} | {x.get("slug", "") for x in r.get("entities", [])}
                if names & rnames:
                    mention_n += 1
            e["mention_n"] = mention_n
            e["mention_of"] = len(responses)
            e["prev"] = e.get("previous_rank")

        # cert appearances
        for e in q.get("entities", []):
            cslug = e.get("cert_slug")
            if not cslug or cslug not in cert_by_slug:
                continue
            cert = cert_by_slug[cslug]
            resp_views = []
            for r in responses:
                rnames = {x["name"] for x in r.get("entities", [])}
                if e["name"] not in rnames:
                    continue
                rank_in_resp = next((x.get("rank") for x in r.get("entities", []) if x["name"] == e["name"]), None)
                flags = r["_hits"]
                flag_list = [dict(key=f["key"], label=f["display"], on=bool(flags.get(f["key"]))) for f in rule_fields]
                resp_views.append(dict(
                    model_name=r.get("model_name") or r.get("model_id"),
                    rank=rank_in_resp,
                    excerpt=excerpt_around(r.get("response_text", ""), e["name"]),
                    flags=flags,
                    flag_list=flag_list,
                    sample=bool(r.get("sample")),
                ))
            stat_cards = []
            for f in rule_fields:
                n = sum(1 for rv in resp_views if rv["flags"].get(f["key"]))
                stat_cards.append(dict(key=f["key"], label=f["display"], n=n, of=len(resp_views)))
            cert_ai.setdefault(cslug, []).append(dict(
                qslug=q["slug"], qtext=q["text"], qrole=q.get("role", ""),
                qurl=q["genrank_url"], rank=e["rank"], score=e["score"], prev=e.get("previous_rank"),
                mention_n=e["mention_n"], mention_of=e["mention_of"],
                entity_slug=e.get("slug") or e["name"], entity_name=e["name"],
                responses=resp_views, stat_cards=stat_cards,
            ))

    # audience order: midlife first (default chip)
    audience_order = [a["key"] for a in audiences] or ["midlife"]
    for cslug, lst in cert_ai.items():
        lst.sort(key=lambda a: (0 if a["qrole"].endswith("midlife") else 1, a["rank"]))
    for q in questions:
        q["is_audience"] = q.get("audience_key") is not None
    questions_sorted = sorted(questions, key=lambda q: (0 if q.get("audience_key") else 1, q.get("order", 0)))

    # GenRank.com 카테고리 딥링크 (질문 → 카테고리)
    cat_name_by_key = {c["key"]: c.get("name_ko") or c["key"] for c in gr.get("categories", [])}
    for q in questions:
        q["gr_cats"] = [dict(key=k, name=cat_name_by_key.get(k, k), url=gr_c_url(k)) for k in q.get("categoryKeys", [])]

    # --- v10: 9주 흔들림 지도 — GenRank.com /questions/{slug}/history 9주 × 질문 6개(주간 상위 3 기록)
    SWAY_SHORT = {
        "study:academy": "자격증 학원·인강",
        "study:app": "자격증 기출문제 앱",
        "study:public-academy": "9급 공무원 학원",
        "study:public-safety": "경찰·소방 공무원 학원",
    }

    def sway_grade(r1: int, nw: int) -> str:
        if nw and r1 == nw:
            return "9주 내내 1위"
        if r1 >= 7:
            return "단골 1위"
        if r1 >= 4:
            return "번갈아 1위"
        if r1 >= 2:
            return "가끔 1위"
        if r1 == 1:
            return "한 주 반짝"
        return "1위 없음"

    sway_qs = []
    _sw_names_all, _sw_stable = set(), []
    _sw_trans = _sw_changed = _sw_keep = _sw_keep_total = 0
    for q in questions_sorted:
        hist = (q.get("history") or [])[-9:]
        nw = len(hist)
        weeks = [dict(ws=h["week_start"], short=f"{int(h['week_start'][5:7])}.{h['week_start'][8:10]}", mm=f"{int(h['week_start'][5:7]):02d}", dd=f"{int(h['week_start'][8:10]):02d}", md=md(h["week_start"])) for h in hist]
        info, r1_sets = {}, []
        for wi, h in enumerate(hist):
            r1s = set()
            for t in (h.get("top") or []):
                nm = t["name"]
                rk = t.get("rank") if t.get("rank") in (1, 2, 3) else 3
                if nm not in info:
                    info[nm] = dict(name=nm, cells=[0] * nw, r1=0, top3=0)
                info[nm]["cells"][wi] = rk
                info[nm]["top3"] += 1
                if rk == 1:
                    info[nm]["r1"] += 1
                    r1s.add(nm)
            r1_sets.append(r1s)
        names = sorted(info.values(), key=lambda x: (-x["r1"], -x["top3"], x["name"]))
        for n in names:
            n["grade"] = sway_grade(n["r1"], nw)
            n["pct"] = round(n["r1"] * 100 / nw) if nw else 0
        changes = sum(1 for i in range(1, nw) if r1_sets[i] != r1_sets[i - 1])
        keep = sum(len(r1_sets[i - 1] & r1_sets[i]) for i in range(1, nw))
        keep_total = sum(len(r1_sets[i - 1]) for i in range(1, nw))
        stable = [n["name"] for n in names if nw and n["r1"] == nw]
        r1names = [n["name"] for n in names if n["r1"] > 0]
        _sw_names_all |= set(info)
        _sw_stable += stable
        _sw_trans += max(0, nw - 1)
        _sw_changed += changes
        _sw_keep += keep
        _sw_keep_total += keep_total
        short = (next((a.get("short") for a in audiences if a.get("resolved_slug") == q["slug"]), None)
                 or SWAY_SHORT.get(q.get("role", ""), None) or q.get("role_label") or q["text"][:14])
        sway_qs.append(dict(
            slug=q["slug"], text=q["text"], short=short, role_label=q.get("role_label", ""),
            gr_url=q.get("genrank_url") or gr_q_url(q["slug"]),
            weeks=weeks, names=names, n_weeks=nw, transitions=max(0, nw - 1), changes=changes,
            same_last=bool(nw >= 2 and r1_sets[-1] == r1_sets[-2]),
            this_w=(sorted(r1_sets[-1]) if r1_sets else []),
            prev_w=(sorted(r1_sets[-2]) if len(r1_sets) > 1 else []),
            stable=stable, r1_names=r1names,
            top_name=(names[0]["name"] if names else ""), top_r1=(names[0]["r1"] if names else 0),
            distinct=len(names), keep=keep, keep_total=keep_total,
            keep_pct=(round(keep * 100 / keep_total) if keep_total else 0),
            first_week=(weeks[0]["ws"] if weeks else ""), last_week=(weeks[-1]["ws"] if weeks else ""),
        ))
    sway_same_last = [s for s in sway_qs if s["same_last"]]
    sway_default = next((s for s in sway_qs if audiences and s["slug"] == audiences[0].get("resolved_slug")),
                        sway_qs[0] if sway_qs else None)
    sway = dict(
        questions=sway_qs, default_slug=(sway_default["slug"] if sway_default else ""), default=sway_default,
        n_questions=len(sway_qs), n_weeks=(sway_qs[0]["n_weeks"] if sway_qs else 0),
        measurements=sum(s["n_weeks"] for s in sway_qs),
        distinct_total=len(_sw_names_all), stable_total=sorted(set(_sw_stable)),
        all_names=sorted(_sw_names_all),
        transitions=_sw_trans, changed=_sw_changed, same=_sw_trans - _sw_changed,
        changed_pct=(round(_sw_changed * 100 / _sw_trans) if _sw_trans else 0),
        keep=_sw_keep, keep_total=_sw_keep_total,
        keep_pct=(round(_sw_keep * 100 / _sw_keep_total) if _sw_keep_total else 0),
        same_last_n=len(sway_same_last), same_last_names=[s["short"] for s in sway_same_last],
        first_week=(sway_qs[0]["first_week"] if sway_qs else ""), last_week=(sway_qs[0]["last_week"] if sway_qs else ""),
        week_labels=[w["ws"] for w in (sway_qs[0]["weeks"] if sway_qs else [])],
    )

    # --- fact-check claims (사람이 짝지은 주장 + 응답 원문 포함 검사)
    match_cert = make_cert_matcher(certs)
    resp_by_qm = {(q["slug"], (r.get("model_name") or r.get("model_id"))): r for q in questions for r in q.get("responses", [])}
    claims = factcheck.get("claims", [])
    for cl in claims:
        key = (cl["qslug"], cl["model"])
        if key not in resp_by_qm:
            raise SystemExit(f"factcheck: no response for {key} ({cl['id']})")
        if cl["quote"] not in (resp_by_qm[key].get("response_text") or ""):
            raise SystemExit(f"factcheck: quote not found in response_text for {cl['id']} ({key})")
        cl["qtext"] = q_by_slug[cl["qslug"]]["text"]
        cl["qurl"] = gr_q_url(cl["qslug"])
        cl["model_id"] = resp_by_qm[key].get("model_id")
        cc = cert_by_slug.get(cl.get("cert") or "")
        cl["cert_name"] = cc["name"] if cc else None
        cl["cert_url"] = f"{base_path}/cert/{cc['slug']}/" if cc else None
        osrc = SRC.get(cl.get("official_source") or "")
        cl["official_url"] = osrc["url"] if osrc else None
        cl["official_label"] = osrc["label"] if osrc else ""
        cl["verdict_label"] = factcheck.get("verdicts", {}).get(cl["verdict"], cl["verdict"])
    q_claims = {q["slug"]: [cl for cl in claims if cl["qslug"] == q["slug"]] for q in questions}
    for q in questions:
        q["claims"] = q_claims.get(q["slug"], [])
    cert_claims = {c["slug"]: [cl for cl in claims if cl.get("cert") == c["slug"]] for c in certs}

    # --- 모델 성적표 (상황 질문 2개 × 6모델 = 12답변 기준) + 36답변 전체 집계
    aud_qs = [q for q in questions if q.get("audience_key")]
    all_resp = [(q, r) for q in questions for r in q.get("responses", [])]
    aud_resp = [(q, r) for q in aud_qs for r in q.get("responses", [])]
    prereq_slugs = {c["slug"] for c in certs if c["prereq"]}

    def prereq_names_in(r):
        out = []
        for e in r.get("entities", []):
            s = match_cert(e.get("name") or "")
            if s in prereq_slugs:
                out.append(dict(name=e["name"], cert_slug=s))
        return out

    scorecard = []
    for m in gr.get("models", []):
        mname = m.get("name") or m.get("id")
        rs = [(q, r) for q, r in aud_resp if (r.get("model_name") or r.get("model_id")) == mname]
        pre_n = covered = 0
        for q, r in rs:
            pn = prereq_names_in(r)
            pre_n += len(pn)
            if r["_hits"].get("eligibility"):
                covered += len(pn)
        names = set()
        for q, r in rs:
            names |= {e["name"] for e in r.get("entities", [])}
        m_claims = [cl for cl in claims if cl["model"] == mname]
        fee_claims = [cl for cl in m_claims if cl["type"] == "fee"]
        elig_claims = [cl for cl in m_claims if cl["type"] == "eligibility"]
        scorecard.append(dict(
            id=m.get("id"), name=mname, provider=m.get("provider", ""),
            weight_pct=round((m.get("weight") or 0) * 100),
            answers=len(rs),
            reg_word=sum(1 for q, r in rs if r["_hits"].get("registration")),
            fee_word=sum(1 for q, r in rs if r["_hits"].get("fee")),
            fee_claims=len(fee_claims), fee_claims_match=sum(1 for cl in fee_claims if cl["verdict"] == "match"),
            elig_word=sum(1 for q, r in rs if r["_hits"].get("eligibility")),
            elig_claims=len(elig_claims), elig_claims_match=sum(1 for cl in elig_claims if cl["verdict"] == "match"),
            prereq_mentions=pre_n, prereq_covered=covered,
            unique_names=len(names),
            names_total=sum(len(r.get("entities", [])) for q, r in rs),
            claims_total=len(m_claims),
        ))

    # 동의어 겹침 (상황 질문별)
    consensus = []
    seen_in_both = set()
    name_qs: dict[str, set] = {}
    for q in aud_qs:
        by_name: dict[str, set] = {}
        for r in q.get("responses", []):
            mn = r.get("model_name") or r.get("model_id")
            for e in r.get("entities", []):
                by_name.setdefault(e["name"], set()).add(mn)
                name_qs.setdefault(e["name"], set()).add(q["slug"])
        all6 = sorted([n for n, s in by_name.items() if len(s) == 6])
        only1 = sorted([n for n, s in by_name.items() if len(s) == 1])
        consensus.append(dict(slug=q["slug"], text=q["text"], qurl=gr_q_url(q["slug"]),
                              unique=len(by_name), all6=all6, only1=only1, only1_n=len(only1),
                              answers=len(q.get("responses", [])), models=6))
    both_names = [n for n, qs in name_qs.items() if len(qs) > 1]
    matched_names = sorted({match_cert(n) for n in name_qs if match_cert(n)})
    unmatched_names = sorted([n for n in name_qs if not match_cert(n)], key=lambda x: (-len(x), x))

    # --- cert AI summary
    for c in certs:
        apps = cert_ai.get(c["slug"], [])
        a_by_key = {}
        for a in apps:
            if a["qrole"].startswith("audience:"):
                key = a["qrole"].split(":")[1]
                if key not in a_by_key:
                    a_by_key[key] = a
        c["ai_appearances"] = apps
        for a in apps:
            a["gr_q"] = gr_q_url(a["qslug"])
            a["gr_e"] = gr_e_url(a["entity_slug"])
            a["gr_cats"] = [dict(key=k, name=cat_name_by_key.get(k, k), url=gr_c_url(k))
                             for k in q_by_slug[a["qslug"]].get("categoryKeys", [])]
        if apps:
            best = min(apps, key=lambda a: (a["rank"] if a["rank"] is not None else 10 ** 6))
            c["gr_entity"] = dict(slug=best["entity_slug"], name=best["entity_name"], url=gr_e_url(best["entity_slug"]),
                                   path=f"/ko-kr/e/{best['entity_slug']}", rank=best["rank"], qslug=best["qslug"], qurl=gr_q_url(best["qslug"]))
        else:
            c["gr_entity"] = None
        c["gr_questions"] = [dict(qslug=a["qslug"], text=a["qtext"], url=gr_q_url(a["qslug"]), rank=a["rank"],
                                   mention_n=a["mention_n"], mention_of=a["mention_of"],
                                   entity_url=gr_e_url(a["entity_slug"])) for a in apps]
        seen_cat: dict[str, dict] = {}
        for a in apps:
            for k in q_by_slug[a["qslug"]].get("categoryKeys", []):
                seen_cat.setdefault(k, dict(key=k, name=cat_name_by_key.get(k, k), url=gr_c_url(k), path=f"/ko-kr/c/{k}"))
        c["gr_cats"] = list(seen_cat.values())
        # v4: AI가 빠뜨린 항목 칩 — 이 자격증을 이름으로 든 AI 답변 중 접수일·응시료를 말한 답변 수
        _mention_resps = [rv for a in apps for rv in a["responses"]]
        c["ai_check"] = dict(
            n=len(_mention_resps),
            reg_n=sum(1 for rv in _mention_resps if rv["flags"].get("registration")),
            fee_n=sum(1 for rv in _mention_resps if rv["flags"].get("fee")),
            elig_n=sum(1 for rv in _mention_resps if rv["flags"].get("eligibility")),
        )
        c["claims"] = cert_claims.get(c["slug"], [])
        c["rank_midlife"] = a_by_key.get("midlife", {}).get("rank")
        c["rank_worker"] = a_by_key.get("worker", {}).get("rank")
        c["mention_midlife"] = (f"{a_by_key['midlife']['mention_of']}곳 중 {a_by_key['midlife']['mention_n']}곳 추천" if "midlife" in a_by_key else "")
        c["mention_worker"] = (f"{a_by_key['worker']['mention_of']}곳 중 {a_by_key['worker']['mention_n']}곳 추천" if "worker" in a_by_key else "")
        c["genrank_q_midlife"] = (f"https://www.genrank.com/ko-kr/q/{a_by_key['midlife']['qslug']}" if "midlife" in a_by_key else None)
        c["genrank_q_worker"] = (f"https://www.genrank.com/ko-kr/q/{a_by_key['worker']['qslug']}" if "worker" in a_by_key else None)
        c["genrank_q_midlife_slug"] = (a_by_key["midlife"]["qslug"] if "midlife" in a_by_key else "")
        c["genrank_q_worker_slug"] = (a_by_key["worker"]["qslug"] if "worker" in a_by_key else "")
        ai_row = []
        for a_cfg in audiences_cfg:
            k = a_cfg["key"]
            ap = a_by_key.get(k)
            ai_row.append(dict(key=k, short=a_cfg.get("short", a_cfg["label"]), label=a_cfg["label"],
                               rank=(ap["rank"] if ap else None),
                               mention_n=(ap["mention_n"] if ap else None),
                               mention_of=(ap["mention_of"] if ap else None),
                               qurl=(f"https://www.genrank.com/ko-kr/q/{ap['qslug']}" if ap else None)))
        c["ai_row"] = ai_row
        # lede (no particle helpers)
        bits = [f"자격 종류 {c['kind']}" + (f"({c['grade']})" if c["grade"] else ""), f"주관 {c['organizer']}"]
        if "midlife" in a_by_key:
            a = a_by_key["midlife"]
            bits.append(f"AI 추천(중장년 재취업) {a['rank']}위 · {a['mention_of']}곳 중 {a['mention_n']}곳 추천")
        elif "worker" in a_by_key:
            a = a_by_key["worker"]
            bits.append(f"AI 추천(직장인) {a['rank']}위 · {a['mention_of']}곳 중 {a['mention_n']}곳 추천")
        bits.append("응시료 " + (c["fee_text"] if c["fee"].get("total") else "없음(발급 50,000원)"))
        if c["next_reg"]:
            bits.append(f"다음 원서접수 {c['next_reg']['label']} {dday_text(c['next_reg']['start'], today)}")
            bits.append(f"응시자격 {c['elig']['summary']}")
        c["lede"] = " · ".join(bits) + "."

    # --- v9: 실격 예방 접수 진단서 (공식 공고 23건 × GenRank API v2 36답변)
    #   결과의 중심을 '마감 카운트다운'이 아니라 '접수 전 준비도·실격 예방'으로 옮긴다.
    mod_names = [m.get("name") or m.get("id") for m in gr.get("models", [])]

    def diag_docs(c: dict) -> dict:
        if not c["prereq"]:
            return dict(state="na", chip="제출 없음", value="응시자격 서류 없음",
                        note="응시자격 서류를 제출하지 않습니다.", src=c["elig"]["source_url"], src_label=c["elig"]["source_label"])
        if c["slug"] == "care-worker":
            return dict(state="check", chip="교육 이수 확인", value="표준교육과정 320시간 수료 확인",
                        note="요양보호사 교육기관에서 이수(예정) — 수료증 확인", src=SRC["law_care_320"]["url"], src_label=SRC["law_care_320"]["label"])
        if c["slug"] == "social-worker-2":
            return dict(state="check", chip="학위·과목 확인", value="학위 · 17과목(51학점) · 실습 160시간",
                        note="성적·졸업 증명으로 이수 과목 확인", src=c["elig"]["source_url"], src_label=c["elig"]["source_label"])
        return dict(state="check", chip="제출 필요", value="응시자격 증빙서류 제출 대상",
                    note="졸업증명서·경력증명서 등 해당 경로 확인", src=SRC["qnet_elig_docs"]["url"], src_label=SRC["qnet_elig_docs"]["label"])

    def diag_steps(c: dict) -> dict:
        if c["slug"] == "social-worker-2":
            return dict(state="check", chip="시험 없음", value="학위·과목 이수 → 협회 자격심사",
                        note="국가시험 없이 자격심사로 발급", src=c["elig"]["source_url"], src_label=c["elig"]["source_label"])
        if c["kind"] == "국가전문자격":
            return dict(state="check", chip="1차·2차 각각 접수", value="1차·2차 시험을 각각 접수",
                        note="1차 면제 시 2차만 접수", src=c["schedule"].get("source") and SRC.get(c["schedule"].get("source"), {}).get("url") or "", src_label=c["notice_label"])
        if c["slug"] in ("computer-literacy-1", "computer-literacy-2"):
            return dict(state="check", chip="필기 → 실기 순서", value="필기 합격 후 2년 이내 실기 접수",
                        note="필기·실기를 각각 접수", src=c["elig"]["source_url"], src_label=c["elig"]["source_label"])
        if c["has_practical"]:
            return dict(state="check", chip="필기·실기 각각 접수", value="필기 접수 → 합격 후 실기 접수",
                        note="응시료도 각각 결제", src=c["schedule"].get("source") and SRC.get(c["schedule"].get("source"), {}).get("url") or "", src_label=c["notice_label"])
        return dict(state="ok", chip="단일 접수", value="시험 1회 접수", note="한 번에 접수",
                    src=c["schedule"].get("source") and SRC.get(c["schedule"].get("source"), {}).get("url") or "", src_label=c["notice_label"])

    def diag_window(c: dict) -> dict:
        note = c["schedule"].get("roundNote") or ""
        if c["examType"] == "rolling-cbt":
            val = note or "시험 개설일 ~ 시험일 4일 전"
            note2 = "시험장별 개설 일정에 따라 다릅니다"
        elif c["examType"] == "always":
            val = "회차별 접수 10:00~18:00"
            note2 = "정원 차면 조기 마감"
        else:
            val = note or "접수 첫날 ~ 마지막 날 18:00"
            note2 = "시작 시각은 공고 확인"
        return dict(state="check", chip="접수 시간", value=val, note=note2,
                    src=c["schedule"].get("source") and SRC.get(c["schedule"].get("source"), {}).get("url") or "", src_label=c["notice_label"])

    for c in certs:
        ac = c["ai_check"]
        docs = diag_docs(c)
        steps = diag_steps(c)
        window = diag_window(c)
        host_note = "원서접수 사이트"
        if c["qnet"]:
            host_note = "Q-net 원서접수 (q-net.or.kr)"
        elif c["slug"] == "care-worker":
            host_note = "국시원 자격시험 홈페이지 (kuksiwon.or.kr)"
        elif c["slug"].startswith("computer-literacy"):
            host_note = "대한상공회의소 자격평가사업단"
        elif c["slug"] in ("sqld", "adsp"):
            host_note = "데이터자격검정 (dataq.or.kr)"
        elif c["slug"].startswith("computerized-accounting"):
            host_note = "한국세무사회 전산세무회계"
        elif c["slug"] == "certified-accounting-manager":
            host_note = "삼일회계법인"
        items = [
            dict(k="elig", no="01", label="응시자격", state=("check" if c["prereq"] else "ok"),
                 value=c["elig"]["summary"], note=(c["elig"]["bullets"][0] if c["elig"].get("bullets") else ""),
                 src=c["elig"]["source_url"], src_label=c["elig"]["source_label"]),
            dict(k="docs", no="02", label="응시자격 서류", **docs),
            dict(k="host", no="03", label="접수처", state="ok", value=f"{c['host']} · {c['organizer']}", note=host_note,
                 src=c["applyUrl"], src_label="접수처 열기"),
            dict(k="account", no="04", label="접수 계정·본인인증", state="check", value="시행기관 회원가입·본인인증",
                 note="시행기관 계정으로 접수", src="", src_label=""),
            dict(k="fee", no="05", label="응시료", state="ok", value=c["fee_text"],
                 note=(c["fee_sub"] + (" · " + c["fee"].get("note", "") if c["fee"].get("note") else "")),
                 src=c["fee"].get("source") or "", src_label=c["fee_source_label"]),
            dict(k="steps", no="06", label="접수 방식", **steps),
            dict(k="window", no="07", label="접수 시간·마감", **window),
            dict(k="notice", no="08", label="공식 공고 확인", state="ok", value=c["official_badge"],
                 note=c["notice_label"], src=c["notice_url"], src_label="공고 원문"),
        ]
        _short_src = dict(elig="응시자격 안내", docs="근거 원문", host="접수처 열기", fee="수수료 조회", steps="시행 공고", window="시행 공고", notice="공고 원문")
        for _it in items:
            _it["src_label"] = _short_src.get(_it["k"], _it.get("src_label") or "원문")
        checks = sum(1 for it in items if it["state"] == "check")
        auto = sum(1 for it in items if it["state"] == "na")
        if c["prereq"]:
            verdict_kind, verdict_main = "check", "선행 요건 먼저 확인"
            verdict_sub = c["elig"]["summary"]
        else:
            verdict_kind, verdict_main = "ok", "지금 접수 가능"
            verdict_sub = "응시자격 제한 없음 · 제출 서류 없음" if not c["prereq"] else c["elig"]["summary"]
        # AI 6곳 답변별 비교 (GenRank API 응답 원문에서 계산된 값)
        ai_models = []
        for mn in mod_names:
            rvs = [rv for a in c["ai_appearances"] for rv in a["responses"] if rv["model_name"] == mn]
            ai_models.append(dict(model=mn, n=len(rvs),
                                  reg=sum(1 for rv in rvs if rv["flags"].get("registration")),
                                  fee=sum(1 for rv in rvs if rv["flags"].get("fee")),
                                  elig=sum(1 for rv in rvs if rv["flags"].get("eligibility"))))
        nr = c["next_reg"]
        next_line = (f"다음 원서접수 {nr['label']} · {nr['name']}" if nr else "2027 원서접수 일정 없음")
        c["diag"] = dict(
            slug=c["slug"], name=c["name"], kind=c["kind"], grade=c.get("grade", ""), organizer=c["organizer"],
            host=c["host"], badge=c["official_badge"], noticeUrl=c["notice_url"], noticeLabel=c["notice_label"],
            applyUrl=c["applyUrl"], url=f"{base_path}/cert/{c['slug']}/",
            genrankQ=(c["genrank_q_midlife"] or c["genrank_q_worker"] or (c["gr_entity"]["url"] if c["gr_entity"] else "")),
            genrankE=(c["gr_entity"]["url"] if c["gr_entity"] else ""),
            verdictKind=verdict_kind, verdictMain=verdict_main, verdictSub=verdict_sub,
            checks=checks, auto=auto, items=items, nextLine=next_line,
            ai=dict(n=ac["n"], reg=ac["reg_n"], fee=ac["fee_n"], elig=ac["elig_n"], models=ai_models),
            riskScore=(1 if c["prereq"] else 0) + (1 if docs["state"] == "check" else 0) + (1 if steps["state"] == "check" else 0) + (1 if window["state"] == "check" else 0),
        )
    diag_default = cert_by_slug.get("electrician-craftsman") or certs[0]
    diag_options = [dict(slug=c["slug"], name=c["name"]) for c in certs]
    # 실격 위험 순위 (공식 자료 기준 위험 항목 + AI 접수일 누락)
    diag_rank = sorted(certs, key=lambda c: (-(c["diag"]["riskScore"] + (1 if c["ai_check"]["n"] and c["ai_check"]["reg_n"] == 0 else 0)),
                                              -(c["ai_check"]["n"]), c["name"]))[:5]
    def _why(c):
        its = {it["k"]: it for it in c["diag"]["items"]}
        parts = []
        if c["prereq"]:
            parts.append("응시자격 " + c["elig"]["summary"])
        if its["docs"]["state"] == "check":
            parts.append(its["docs"].get("chip") or "응시자격 서류")
        if its["steps"]["state"] == "check":
            parts.append(its["steps"].get("chip") or "접수 방식")
        if its["window"]["state"] == "check" and c["examType"] == "always":
            parts.append("조기 마감")
        return " · ".join(parts) or "제출 서류 없음"
    diag_rank_view = [dict(name=c["name"], slug=c["slug"], risks=c["diag"]["checks"],
                           aiN=c["ai_check"]["n"], aiReg=c["ai_check"]["reg_n"], why=_why(c)) for c in diag_rank]

    # --- findings
    aud_qs = [q for q in questions if q.get("audience_key")]
    def sum_stat(key):
        n = sum(q["_stats"].get(key, 0) for q in aud_qs)
        of = sum(q["_n"] for q in aud_qs)
        return dict(n=n, of=of)

    midlife_q = next((q for q in questions if q.get("audience_key") == "midlife"), aud_qs[0] if aud_qs else None)
    mid_top = (midlife_q.get("entities", [])[:10] if midlife_q else [])
    mid_qnet = sum(1 for e in mid_top if e.get("cert_slug") in cert_by_slug and cert_by_slug[e["cert_slug"]]["qnet"])
    mid_nonqnet = sum(1 for e in mid_top if e.get("cert_slug") in cert_by_slug and not cert_by_slug[e["cert_slug"]]["qnet"])
    mid_prog = sum(1 for e in mid_top if e.get("cert_slug") not in cert_by_slug)
    mid_prereq = sum(1 for e in mid_top if e.get("cert_slug") in cert_by_slug and cert_by_slug[e["cert_slug"]]["prereq"])
    below = (midlife_q.get("entities", [])[10:14] if midlife_q else [])
    prog_below = sum(1 for e in below if e.get("cert_slug") not in cert_by_slug)

    jan5_certs = [c for c in certs if any(e["type"] == "reg" and e["start"] == "2027-01-05" for e in c["events"])]
    jan5_craftsman = [c for c in jan5_certs if c["qnet"] and c["grade"] == "기능사"]
    jan5_others = [c["name"] for c in jan5_certs if c not in jan5_craftsman]
    top_prac = max_practical
    cmp1 = forklift if forklift else None
    cmp2 = gisa_practical
    fee_gap = dict(
        cert=top_prac["name"], practical=top_prac["fee"]["practical"],
        compare_name=cmp1["name"], compare_practical=cmp1["fee"]["practical"],
        ratio=f"{top_prac['fee']['practical'] / cmp1['fee']['practical']:.1f}",
        compare2_name=cmp2["name"], compare2_practical=cmp2["fee"]["practical"],
        ratio2=f"{top_prac['fee']['practical'] / cmp2['fee']['practical']:.1f}",
    )
    findings = dict(
        audience_responses=sum(q["_n"] for q in aud_qs),
        fee=sum_stat("fee"), registration=sum_stat("registration"), eligibility=sum_stat("eligibility"),
        organizer=sum_stat("organizer"),
        midlife=dict(total=len(mid_top), qnet=mid_qnet, nonqnet=mid_nonqnet, program=mid_prog, prereq=mid_prereq, program_below=prog_below,
                     program_names=[e["name"] for e in mid_top if e.get("cert_slug") not in cert_by_slug]),
        fee_gap=fee_gap,
        jan5=dict(count=len(jan5_certs), qnet_craftsman=len(jan5_craftsman), others=" · ".join(jan5_others), date="2027-01-05"),
        question_href="https://www.genrank.com/ko-kr/q/" + (midlife_q["slug"] if midlife_q else ""),
    )

    # --- fact-check 집계 (36답변 전체 · 상황 질문 12답변)
    missed = []
    pre_total = pre_covered = 0
    for q, r in aud_resp:
        pn = prereq_names_in(r)
        pre_total += len(pn)
        if r["_hits"].get("eligibility"):
            pre_covered += len(pn)
        else:
            for x in pn:
                missed.append(dict(model=r.get("model_name"), qslug=q["slug"], qtext=q["text"],
                                   qurl=gr_q_url(q["slug"]), name=x["name"], cert_slug=x["cert_slug"],
                                   cert_name=cert_by_slug[x["cert_slug"]]["name"]))
    fee_claim_resp = []
    seen_fee = set()
    for cl in claims:
        if cl["type"] == "fee" and (cl["qslug"], cl["model"]) not in seen_fee:
            seen_fee.add((cl["qslug"], cl["model"]))
            fee_claim_resp.append(dict(model=cl["model"], qslug=cl["qslug"]))
    fc = dict(
        responses_total=len(all_resp),
        audience_responses=len(aud_resp),
        questions_total=len(questions),
        models_total=len(gr.get("models", [])),
        reg_word_total=sum(1 for q, r in all_resp if r["_hits"].get("registration")),
        fee_word_total=sum(1 for q, r in all_resp if r["_hits"].get("fee")),
        elig_word_total=sum(1 for q, r in all_resp if r["_hits"].get("eligibility")),
        organizer_word_total=sum(1 for q, r in all_resp if r["_hits"].get("organizer")),
        reg_word_audience=sum(1 for q, r in aud_resp if r["_hits"].get("registration")),
        fee_word_audience=sum(1 for q, r in aud_resp if r["_hits"].get("fee")),
        fee_claim_answers=len(fee_claim_resp),
        fee_claim_list=fee_claim_resp,
        claims_total=len(claims),
        claims_match=sum(1 for cl in claims if cl["verdict"] == "match"),
        claims_mismatch=sum(1 for cl in claims if cl["verdict"] == "mismatch"),
        claims_unverified=sum(1 for cl in claims if cl["verdict"] == "unverified"),
        corrected_us=sum(1 for cl in claims if cl.get("corrected_us")),
        prereq_mentions=pre_total, prereq_covered=pre_covered, prereq_missed=pre_total - pre_covered,
        prereq_missed_list=missed,
        consensus=consensus,
        combined_unique=len(name_qs), combined_both=len(both_names), both_names=sorted(both_names),
        matched_cert_slugs=matched_names, matched_cert_count=len(matched_names),
        unmatched_name_count=len(name_qs) - len(matched_names), unmatched_names=unmatched_names,
        scorecard=scorecard,
        claims=claims,
        method=factcheck.get("method", ""),
        notes=factcheck.get("notes", []),
        version=factcheck.get("version", ""),
    )

    # --- v4: 팩트체크 영수증 헤드라인 (홈 상단·README·작품 설명에 같은 숫자)
    def _pct(n, of):
        if not of:
            return "0%"
        v = round(n * 100.0 / of, 1)
        return f"{v:.1f}".rstrip("0").rstrip(".") + "%"

    aud_by_key = {q.get("audience_key"): q for q in aud_qs if q.get("audience_key")}
    mid_q_obj = aud_by_key.get("midlife") or (aud_qs[0] if aud_qs else None)
    work_q_obj = aud_by_key.get("worker") or (aud_qs[1] if len(aud_qs) > 1 else None)
    cons_by_slug = {cs["slug"]: cs for cs in consensus}
    cons_head = []
    for key, qobj in (("midlife", mid_q_obj), ("worker", work_q_obj)):
        if not qobj:
            continue
        cs = cons_by_slug.get(qobj["slug"], dict(unique=0, all6=[]))
        cons_head.append(dict(key=key, slug=qobj["slug"], label=("재취업" if key == "midlife" else "직장인"),
                              text=qobj["text"], qurl=gr_q_url(qobj["slug"]), unique=cs["unique"], all6=len(cs["all6"]),
                              all6_names=cs["all6"], pct=_pct(len(cs["all6"]), cs["unique"])))
    corr_cert = next((c for c in certs if c.get("correction")), None)
    corr_head = None
    if corr_cert:
        mf = re.search(r"(\d+)", corr_cert["correction"]["from"])
        mt = re.search(r"(\d+)", corr_cert["correction"]["to"])
        my = re.search(r"(20\d{2})", corr_cert["correction"]["to"])
        corr_head = dict(slug=corr_cert["slug"], name=corr_cert["name"], url=f"{base_path}/cert/{corr_cert['slug']}/",
                         from_h=mf.group(1) if mf else "", to_h=mt.group(1) if mt else "",
                         year=my.group(1) if my else "2024", chip=corr_cert["correction_chip"],
                         note=corr_cert["correction"].get("to", ""))
    headline = dict(
        week_code=wcode, week_start=gr["week_start"], generated_at=gr["generated_at"],
        reg_n=fc["reg_word_total"], reg_of=fc["responses_total"], reg_pct=_pct(fc["reg_word_total"], fc["responses_total"]),
        fee_n=fc["fee_claim_answers"], fee_of=fc["responses_total"], fee_pct=_pct(fc["fee_claim_answers"], fc["responses_total"]),
        fee_word_n=fc["fee_word_total"], prereq_missed=fc["prereq_missed"],
        consensus=cons_head, corr=corr_head,
        claims_total=fc["claims_total"], claims_match=fc["claims_match"], claims_unverified=fc["claims_unverified"], claims_mismatch=fc["claims_mismatch"],
        reg_events=sum(1 for c in certs for e in c["events"] if e["type"] == "reg"),
        reg_event_dates=len({e["start"] for c in certs for e in c["events"] if e["type"] == "reg"}),
        q_midlife=(gr_q_url(mid_q_obj["slug"]) if mid_q_obj else "https://www.genrank.com/ko-kr"),
        q_worker=(gr_q_url(work_q_obj["slug"]) if work_q_obj else "https://www.genrank.com/ko-kr"),
        q_midlife_slug=(mid_q_obj["slug"] if mid_q_obj else ""),
        q_worker_slug=(work_q_obj["slug"] if work_q_obj else ""),
    )

    # --- v7: 반전 팩트 (모두 저장된 실측 데이터에서 계산 — 수치 하드코딩 없음)
    ts = today.isoformat()
    all6_names_all = sorted({n for cs in consensus for n in cs["all6"]})
    names_total = len(name_qs)
    all6_total = len(all6_names_all)
    matched_n = len(matched_names)
    practical_certs = [c for c in certs if c["kind"] == "국가기술자격" and (c["fee"].get("practical") or 0) > 0]
    prac_max = max(practical_certs, key=lambda c: c["fee"]["practical"])
    prac_min = min(practical_certs, key=lambda c: c["fee"]["practical"])
    ip_cert = cert_by_slug.get("information-processing-engineer")
    fee_inv = dict(
        name=prac_max["name"], slug=prac_max["slug"], practical=prac_max["fee"]["practical"],
        min_name=prac_min["name"], min_slug=prac_min["slug"], min_practical=prac_min["fee"]["practical"],
        min_ratio=f"{prac_max['fee']['practical'] / prac_min['fee']['practical']:.1f}",
        gisa_name=(ip_cert["name"] if ip_cert else ""),
        gisa_practical=(ip_cert["fee"]["practical"] if ip_cert else 0),
        gisa_ratio=(f"{prac_max['fee']['practical'] / ip_cert['fee']['practical']:.1f}" if ip_cert else ""),
        forklift_ratio=(f"{prac_max['fee']['practical'] / forklift['fee']['practical']:.1f}" if forklift else ""),
        forklift_name=(forklift["name"] if forklift else ""),
        forklift_practical=(forklift["fee"]["practical"] if forklift else 0),
    )
    first_reg: dict[str, str] = {}
    for c in certs:
        rs = [e["start"] for e in c["events"] if e["type"] == "reg"]
        if rs:
            first_reg[c["slug"]] = min(rs)
    fw_slugs = sorted([s for s, d in first_reg.items() if "2027-01-01" <= d <= "2027-01-05"], key=lambda s: (first_reg[s], cert_by_slug[s]["name"]))
    jan5_slugs = sorted([s for s in fw_slugs if first_reg[s] == "2027-01-05"], key=lambda s: cert_by_slug[s]["name"])
    jan4_slugs = sorted([s for s in fw_slugs if first_reg[s] == "2027-01-04"], key=lambda s: cert_by_slug[s]["name"])
    jan1_slugs = sorted([s for s in fw_slugs if first_reg[s] == "2027-01-01"], key=lambda s: cert_by_slug[s]["name"])
    first_week = dict(
        start="2027-01-01", end="2027-01-05", count=len(fw_slugs),
        jan1=len(jan1_slugs), jan4=len(jan4_slugs), jan5=len(jan5_slugs),
        jan1_names=[cert_by_slug[s]["name"] for s in jan1_slugs],
        jan4_names=[cert_by_slug[s]["name"] for s in jan4_slugs],
        jan5_names=[cert_by_slug[s]["name"] for s in jan5_slugs],
        names=[cert_by_slug[s]["name"] for s in fw_slugs],
    )
    all6_soon = []
    for n in all6_names_all:
        slug = match_cert(n)
        c = cert_by_slug.get(slug) if slug else None
        if c and c.get("next_reg"):
            all6_soon.append(dict(name=c["name"], slug=c["slug"], start=c["next_reg"]["start"],
                                  md=md(c["next_reg"]["start"]), dday_text=dday_text(c["next_reg"]["start"], today)))
    all6_soon.sort(key=lambda x: x["start"])
    reg_events_all = [e for c in certs for e in c["events"] if e["type"] == "reg"]
    open_slugs = sorted({e["cert_slug"] for e in reg_events_all if e["start"] <= ts <= e["end"]})
    up_regs = sorted([e for e in reg_events_all if e["start"] > ts], key=lambda e: (e["start"], e["cert_name"]))
    next_open = None
    if up_regs:
        d0 = up_regs[0]["start"]
        names0: list[str] = []
        for e in up_regs:
            if e["start"] == d0 and e["cert_name"] not in names0:
                names0.append(e["cert_name"])
        next_open = dict(date=d0, md=md(d0), dday_text=dday_text(d0, today),
                         names=names0, names_text=short_names(names0))
    headline.update(
        names_total=names_total, all6_total=all6_total, all6_pct=_pct(all6_total, names_total),
        matched_n=matched_n, matched_pct=_pct(matched_n, names_total),
        matched_slugs=matched_names, unmatched_n=len(name_qs) - matched_n,
        all6_names=all6_names_all, all6_soon=all6_soon,
        all6_soon_n=sum(1 for x in all6_soon if x["start"] <= "2027-01-05"),
        all6_soon_range=(
            f"{all6_soon[0]['md']}~{all6_soon[sum(1 for x in all6_soon if x['start'] <= '2027-01-05') - 1]['md']}"
            if any(x["start"] <= "2027-01-05" for x in all6_soon) else ""),
        fee_inv=fee_inv, first_week=first_week,
        today_open=len(open_slugs), today_open_of=len(certs), next_open=next_open,
        today_md=f"{today.month}.{today.day}({WEEKDAYS[today.weekday()]})",
        today_weekday=WEEKDAYS[today.weekday()],
    )

    # --- all events, upcoming groups, months
    all_events = sorted([e for c in certs for e in c["events"]],
                        key=lambda e: (e["start"], {"reg": 0, "exam": 1, "pass": 2}[e["type"]], e["end"]))
    ts = today.isoformat()
    upcoming_groups = {}
    for e in all_events:
        if e["type"] != "reg" or e["start"] < ts:
            continue
        key = (e["start"], e["end"], e["label"])
        g = upcoming_groups.setdefault(key, dict(date=e["start"], end=e["end"], label=e["label"], note=e.get("note", ""), certs=[]))
        if e["cert_slug"] not in [x[0] for x in g["certs"]]:
            g["certs"].append((e["cert_slug"], e["cert_name"]))
    upcoming_groups = sorted(upcoming_groups.values(), key=lambda g: (g["date"], g["end"]))
    upcoming = []
    for g in upcoming_groups[:6]:
        names = [n for _, n in g["certs"]]
        disp = " · ".join(names[:2]) + (f" 외 {len(names) - 2}종목" if len(names) > 2 else "")
        upcoming.append(dict(date=g["date"], cert_name=disp, cert_slug=g["certs"][0][0], round_name="",
                             label=g["label"], note=g["note"], dday_text=dday_text(g["date"], today)))

    # now banner: ongoing or next opening
    ongoing_regs = [e for e in all_events if e["type"] == "reg" and e["start"] <= ts <= e["end"]]
    if ongoing_regs:
        e = ongoing_regs[0]
        now_banner = dict(stamp="접수 중", label="지금 접수 중", title=f"{e['cert_name']} {e['label']}",
                          sub=f"{md_range(e['start'], e['end'])} · 오늘 마감일까지", date=e["end"],
                          dday_text=dday_text(e["end"], today), href=f"{base_path}/cert/{e['cert_slug']}/", link_label="접수표 보기")
    elif upcoming_groups:
        g = upcoming_groups[0]
        names = [n for _, n in g["certs"]]
        disp = " · ".join(names[:2]) + (f" 외 {len(names) - 2}종목" if len(names) > 2 else "")
        now_banner = dict(stamp=dday_text(g["date"], today), label="다음 원서접수", title=disp,
                          sub=f"{g['label']} · {md_range(g['date'], g['end'])} · 10:00 시작(공고 기준)",
                          date=g["date"], dday_text=dday_text(g["date"], today),
                          href=f"{base_path}/cert/{g['certs'][0][0]}/", link_label="접수표 보기")
    else:
        now_banner = dict(stamp="예정", label="다음 원서접수", title="2027년 남은 접수 일정이 없습니다.",
                          sub="다음 측정 주에 새 일정이 공고되면 반영합니다.", date=ts, dday_text="", href=None, link_label="")

    # months for schedule
    month_names = [f"{i}월" for i in range(1, 13)]
    months_map = {i: [] for i in range(1, 13)}
    for e in all_events:
        d = parse_iso(e["start"])
        if d.year != 2027:
            continue
        months_map[d.month].append(dict(
            date=e["start"], md=md(e["start"]), cert_name=e["cert_name"], cert_slug=e["cert_slug"],
            step={"reg": "접수", "exam": "시험", "pass": "발표"}[e["type"]], tone=e["type"],
            what=e["label"], note=e["note"], dday_text=dday_text(e["start"], today)))
    months = []
    for i in range(1, 13):
        if months_map[i]:
            months.append(dict(num=i, name=month_names[i - 1], rows=months_map[i]))

    # --- home cert rows (order: midlife rank then worker rank etc. default server order = midlife)
    def sort_key_row(c):
        return (0 if c["rank_midlife"] else 1, c["rank_midlife"] or 0, 0 if c["rank_worker"] else 1,
                c["rank_worker"] or 0, c["fee_sort"] if c["fee_sort"] != "" else 10 ** 9, c["name"])
    cert_rows = sorted(certs, key=sort_key_row)
    ranked_count = sum(1 for c in cert_rows if c["rank_midlife"])
    unranked_count = len(cert_rows) - ranked_count
    default_audience = audience_order[0]

    # --- default exam-slip builder: server-rendered first paint (same rule as JS initBuilder/pick)
    def _rank_of(c, chip_key):
        return c["rank_midlife"] if chip_key == "midlife" else c["rank_worker"]

    default_chip = default_audience
    default_picks = [c for c in certs if _rank_of(c, default_chip) is not None]
    default_picks.sort(key=lambda c: (_rank_of(c, default_chip),
                                      c["fee_sort"] if c["fee_sort"] != "" else 10 ** 12, c["name"]))
    default_picks = default_picks[:3]
    default_items = []
    for i, c in enumerate(default_picks, 1):
        nr = c["next_reg"]
        if nr:
            if nr.get("ongoing"):
                reg_text = f"접수 중 · {md(nr['start'])}~{md(nr['end'])} · {dday_text(nr['end'], today)} 마감"
            else:
                reg_text = f"{md(nr['start'])} 접수 시작 · {dday_text(nr['start'], today)}"
        else:
            reg_text = "2027 일정 없음"
        gq = c["genrank_q_midlife"] if default_chip == "midlife" else c["genrank_q_worker"]
        gq_slug = c["genrank_q_midlife_slug"] if default_chip == "midlife" else c["genrank_q_worker_slug"]
        default_items.append(dict(
            rank_no=i, name=c["name"], url=f"{base_path}/cert/{c['slug']}/",
            fee_text=c["fee_text"] + ("" if c["fee"].get("total") else " · 발급 별도"),
            reg_text=reg_text, genrank_rank=_rank_of(c, default_chip),
            genrank_url=gq or (c["gr_entity"]["url"] if c["gr_entity"] else "https://www.genrank.com/ko-kr"),
            genrank_path=(f"GenRank.com/ko-kr/q/{gq_slug}" if gq_slug else "GenRank.com"),
            genrank_qslug=gq_slug,
            entity_url=(c["gr_entity"]["url"] if c["gr_entity"] else ""),
            entity_path=(f"GenRank.com{c['gr_entity']['path']}" if c["gr_entity"] else ""),
            entity_path_nodomain=(c["gr_entity"]["path"] if c["gr_entity"] else ""),
            official_badge=c["official_badge"], notice_url=c["notice_url"], notice_label=c["notice_label"],
            correction_chip=c.get("correction_chip") or "",
            ai_n=c["ai_check"]["n"], ai_reg_n=c["ai_check"]["reg_n"],
        ))
    default_total = sum((c["fee"].get("total") or 0) for c in default_picks)
    soonest_d, soonest_name, soonest_text = None, "", ""
    for c in default_picks:
        nr = c["next_reg"]
        if not nr:
            continue
        d = nr["end"] if nr.get("ongoing") else nr["start"]
        if soonest_d is None or d < soonest_d:
            soonest_d, soonest_name, soonest_text = d, c["name"], dday_text(d, today)
    cond_label = next((a["label"] for a in audiences if a["key"] == default_chip), "")
    builder_default = dict(
        chip=default_chip,
        cond=f"{cond_label} · 예산 상관없음 · 선행 무관",
        items=default_items,
        total_text=(f"응시료 합계 {won(default_total)} · 가장 급한 접수 {soonest_name} {md(soonest_d)} {soonest_text}"
                    if default_picks else ""),
        soonest_iso=soonest_d, soonest_name=soonest_name, soonest_text=soonest_text,
        next_week_start=gr["next_week_start"], count=len(default_picks),
    )

    # --- client data
    client = {
        "site": {"name": SITE_NAME, "url": site_url, "base": base_path},
        "week": {"code": wcode, "start": gr["week_start"], "mode": gr["mode"]},
        "today": today.isoformat(),
        "sway": sway,
        "certs": {
            c["slug"]: {
                "name": c["name"], "kind": c["kind"], "grade": c.get("grade", ""),
                "feeTotal": c["fee"].get("total"), "feeText": c["fee_text"],
                "prereq": c["prereq"], "qnet": c["qnet"], "jan": c["jan_reg"],
                "rank": {"midlife": c["rank_midlife"], "worker": c["rank_worker"]},
                "mention": {"midlife": c["mention_midlife"], "worker": c["mention_worker"]},
                "next": (c["next_reg"]["start"] if c["next_reg"] else None),
                "genrankE": (c["gr_entity"]["url"] if c["gr_entity"] else None),
                "genrankEPath": (c["gr_entity"]["path"] if c["gr_entity"] else None),
                "genrankQ": {"midlife": c["genrank_q_midlife"], "worker": c["genrank_q_worker"]},
                "genrankQSlug": {"midlife": c["genrank_q_midlife_slug"], "worker": c["genrank_q_worker_slug"]},
                "officialBadge": c["official_badge"], "noticeUrl": c["notice_url"], "noticeLabel": c["notice_label"],
                "correctionChip": c.get("correction_chip") or "", "aiCheck": c["ai_check"],
                "nextReg": c["next_reg"], "url": f"{base_path}/cert/{c['slug']}/", "ics": f"{base_path}/ics/{c['slug']}.ics",
                "events": [dict(start=e["start"], end=e["end"], type=e["type"], label=e["label"]) for e in c["events"]],
                "rev": c.get("rev"), "diag": c["diag"],
            } for c in certs
        },
    }
    client_json = json.dumps(client, ensure_ascii=False).replace("</", "<\\/")

    # --- v8: /lab/ AI 답변 누락 진단기 데이터 (GenRank 36답변 원문 + 공식 접수표 18종목)
    qshort = {}
    for a in audiences_cfg:
        qshort[a["question_slug"]] = a.get("short", a.get("label", ""))
    for q in questions:
        qshort.setdefault(q["slug"], q.get("role_label") or q["text"][:18])
    lab_certs = []
    for c in certs:
        lab_certs.append(dict(
            slug=c["slug"], name=c["name"], aliases=[c["name"]] + list(c.get("aliases") or []),
            fee=dict(written=c["fee"].get("written"), practical=c["fee"].get("practical"), total=c["fee"].get("total")),
            feeText=c["fee_text"], feeSub=c["fee_sub"], elig=c["elig"]["summary"],
            url=f"{base_path}/cert/{c['slug']}/", noticeUrl=c["notice_url"], officialBadge=c["official_badge"],
            nextReg=(dict(start=c["next_reg"]["start"], end=c["next_reg"]["end"], label=c["next_reg"]["label"],
                          name=c["next_reg"]["name"], ddayText=c["next_reg"]["dday_text"]) if c["next_reg"] else None),
            rev=c.get("rev"),
            genrankQ=(c["genrank_q_midlife"] or c["genrank_q_worker"] or ""),
        ))
    lab_names = sorted({e["name"] for q in questions if q.get("audience_key") for e in q.get("entities", [])})
    lab_responses = []
    for q in questions:
        for r in q.get("responses", []):
            lab_responses.append(dict(
                id=f"{q['slug']}|{r.get('model_name') or r.get('model_id')}",
                model=(r.get("model_name") or r.get("model_id")),
                qslug=q["slug"], qshort=qshort.get(q["slug"], q["slug"]), qtext=q["text"],
                qurl=gr_q_url(q["slug"]), text=(r.get("response_text") or ""),
            ))
    lab = dict(certs=lab_certs, names=lab_names, responses=lab_responses,
               reg_words=[f["patterns"] for f in rule_fields if f["key"] == "registration"][0],
               fee_words=[f["patterns"] for f in rule_fields if f["key"] == "fee"][0],
               elig_words=[f["patterns"] for f in rule_fields if f["key"] == "eligibility"][0])
    lab_json = json.dumps(lab, ensure_ascii=False).replace("</", "<\\/")
    lab36 = dict(responses=len(lab_responses), reg_word=fc["reg_word_total"], fee_claim=fc["fee_claim_answers"],
                 elig_word=fc["elig_word_total"])

    # --- v9: 홈 실격 예방 진단서가 브라우저에서 다시 계산할 GenRank API v2 원본 응답(36건)
    gr_raw = dict(
        source="GenRank.com API v2", generated_at=gr.get("generated_at"), week_start=gr.get("week_start"),
        week_code=wcode, run=(gr.get("meta", {}).get("run") or {}),
        models=mod_names, questions=[dict(slug=q["slug"], text=q["text"], role=q.get("role", "")) for q in questions],
        certs={c["slug"]: dict(name=c["name"], aliases=[c["name"]] + list(c.get("aliases") or [])) for c in certs},
        rules={f["key"]: f["patterns"] for f in rule_fields},
        responses=[dict(model=(r.get("model_name") or r.get("model_id")), qslug=q["slug"],
                        text=(r.get("response_text") or ""),
                        entities=[e.get("name") for e in r.get("entities", [])])
                   for q in questions for r in q.get("responses", [])],
    )
    gr_raw_json = json.dumps(gr_raw, ensure_ascii=False).replace("</", "<\\/")
    gr_raw_chars = sum(len(x["text"]) for x in gr_raw["responses"])
    gr_raw_meta = dict(responses=len(gr_raw["responses"]), chars=gr_raw_chars, questions=len(questions),
                       models=len(gr_raw["models"]), generated_at=gr.get("generated_at"),
                       generated_kst=(gr.get("generated_at") or "").replace("T", " ")[:16],
                       run_id=((gr.get("meta", {}).get("run") or {}).get("id") or ""),
                       run_at=(((gr.get("meta", {}).get("run") or {}).get("completed_at") or "").replace("T", " ")[:16]),
                       api_calls=((gr.get("meta", {}) or {}).get("api_calls") or 0))

    # --- Jinja env
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=select_autoescape(["html", "xml"]))
    env.globals.update(md=md, ymd=ymd, won=won, dday_text=lambda iso: dday_text(iso, today), today=today.isoformat(),
                       gr_q_url=gr_q_url, gr_e_url=gr_e_url, gr_c_url=gr_c_url, gr_methodology_url=GR_METHODOLOGY_URL)

    def render(tpl_name: str, out_rel: str, ctx: dict):
        tpl = env.get_template(tpl_name)
        html_out = tpl.render(**ctx)
        out = DIST / out_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_out, encoding="utf-8")
        return out

    # --- prepare dist
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    shutil.copytree(STATIC, DIST / "static", dirs_exist_ok=True)
    # critical.css는 index.html의 <style id="first-screen-css">에 인라인되므로 dist에 따로 복사하지 않는다
    (DIST / "static" / "css" / "critical.css").unlink(missing_ok=True)
    (DIST / "og").mkdir(exist_ok=True)
    (DIST / "ics").mkdir(exist_ok=True)

    crit_path = STATIC / "css" / "critical.css"
    critical_css = crit_path.read_text(encoding="utf-8") if crit_path.is_file() else ""
    base_ctx = dict(
        site={"name": SITE_NAME, "tagline": TAGLINE, "url": site_url}, bp=base_path,
        gr=gr, sample=sample, today=today, today_long=f"{today.year}. {today.month}. {today.day}.({WEEKDAYS[today.weekday()]})",
        client_json=client_json, sources_count=len(SRC), fc=fc, headline=headline,
        rev_default=rev_default, h1_gap=h1_gap, miss=miss, gr_raw_meta=gr_raw_meta,
        sway=sway, critical_css=critical_css,
    )

    # --- v9: 페이지별 구조화 데이터(JSON-LD) — 홈 WebApplication·ItemList, 그 밖 페이지 BreadcrumbList·WebPage
    def ld_json(obj) -> str:
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    def ld_crumb(rel_pairs):
        return {"@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n,
                                     "item": site_url + p} for i, (n, p) in enumerate(rel_pairs)]}

    def ld_webpage(name, desc, path, kind="WebPage"):
        return {"@context": "https://schema.org", "@type": kind, "name": name, "description": desc,
                "url": site_url + path, "inLanguage": "ko",
                "isPartOf": {"@type": "WebSite", "name": "접수표", "url": site_url + "/"}}

    home_ld = ld_json([
        {"@context": "https://schema.org", "@type": "WebApplication", "name": "접수표 — 실격 예방 접수 진단서",
         "url": site_url + "/", "applicationCategory": "UtilitiesApplication", "operatingSystem": "Any",
         "browserRequirements": "HTML", "inLanguage": "ko", "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
         "description": "2027 공식 공고 23건과 GenRank.com API v2 36답변으로 응시자격·제출 서류·응시료·접수처 준비도를 진단하는 실격 예방 접수 진단서",
         "publisher": {"@type": "Organization", "name": "접수표"}},
        {"@context": "https://schema.org", "@type": "ItemList", "name": "실격 예방 접수 진단 18종목",
         "numberOfItems": len(certs), "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "name": c["name"],
              "url": f"{site_url}/cert/{c['slug']}/"} for i, c in enumerate(certs)]},
    ])
    for c in certs:
        c["jsonld"] = ld_json([
            ld_crumb([("접수표", "/"), ("실격 예방 접수 진단", "/#diag"), (c["name"], f"/cert/{c['slug']}/")]),
            ld_webpage(f"{c['name']} 2027 접수표 — 응시료 {c['fee_text']} · 원서접수 · 응시자격",
                       f"{c['name']} 응시자격 {c['elig']['summary']} · 응시료 {c['fee_text']} · {c['official_badge']} 공식 공고 대조",
                       f"/cert/{c['slug']}/"),
        ])
    for q in questions_sorted:
        q["jsonld"] = ld_json([
            ld_crumb([("접수표", "/"), ("질문", "/factcheck/"), (q["text"], f"/q/{q['slug']}/")]),
            ld_webpage(q["text"], f"GenRank.com 질문 “{q['text']}”의 {gr['week_code']} AI 6모델 응답 6건과 2027 자격증 접수표 대조", f"/q/{q['slug']}/"),
        ])
    for c in gr.get("categories", []):
        c["jsonld"] = ld_json([
            ld_crumb([("접수표", "/"), ("카테고리", "/findings/"), (c.get("name_ko") or c["key"], f"/c/{c['key']}/")]),
            ld_webpage(c.get("name_ko") or c["key"], f"GenRank.com 카테고리 {c.get('name_ko') or c['key']} 순위와 2027 접수표", f"/c/{c['key']}/"),
        ])
    sub_pages = {
        "schedule": ("2027 접수·시험 달력", "2027 공식 공고 23건의 원서접수·시험·발표 일정", "/schedule/"),
        "method": ("방법론 · API v2 경로", "세는 규칙·주장 대조·정정 기록·공식 자료", "/method/"),
        "factcheck": ("AI 6곳 성적표 · 주장 대조", "GenRank.com 36답변의 주장 12건을 공식 공고와 대조", "/factcheck/"),
        "findings": ("AI가 놓친 것은 무엇인가 — 발견 5건", "36답변에서 찾은 발견 5건과 근거", "/findings/"),
        "data": ("공개 데이터 JSON·CSV", "factcheck·claims·scorecard·findings 내려받기", "/data/"),
        "lab": ("AI 답변 누락 진단기", "내가 받은 AI 답변을 붙여넣어 빠진 접수일·응시료·응시자격을 진단", "/lab/"),
    }
    sub_ld = {k: ld_json([ld_crumb([("접수표", "/"), (v[0], v[2])]), ld_webpage(v[0], v[1], v[2])]) for k, v in sub_pages.items()}

    # --- OG images
    og_home = "/og/home.png"
    make_og(DIST / "og" / "home.png", "접수 전에, 실격되는 이유부터 봅니다",
            "실격 예방 접수 진단서 — 응시자격·제출 서류·응시료·접수처 8칸 준비도 × GenRank.com 36답변 대조",
            f"{diag_default['name']}: 지금 접수 가능 · 제출 서류 없음 · AI 접수일 0/6", "GenRank.com 6모델 36답변 × 2027 공식 공고 23건 · 출처: GenRank.com", "진단", sample=sample)
    make_og(DIST / "og" / "default.png", "접수표", "AI가 놓친 시험 일정, 2027 수험표로.",
            "응시료 · 원서접수 · 응시자격", "GenRank.com AI 추천 × 2027 공식 시험 공고", "2027", sample=sample)
    make_og(DIST / "og" / "factcheck.png", "AI 6곳 성적표",
            "36개 답변에서 원서접수 0번 · 응시료 금액 1번 · 응시자격 누락 1/22",
            f"원서접수 0/{fc['responses_total']} · 응시료 {fc['fee_claim_answers']}/{fc['responses_total']}",
            "AI 주장 vs 큐넷·시행기관 공식 공고 대조 · 출처: GenRank.com", "팩트체크", sample=sample)
    make_og(DIST / "og" / "findings.png", "AI가 놓친 2027 접수표",
            f"6모델 · {fc['responses_total']}응답에서 찾은 발견 5건",
            f"원서접수 0/{fc['responses_total']} · 공통 추천 3개·1개",
            "GenRank.com 2026-W52 실측 데이터", "발견", sample=sample)
    for c in certs:
        big = f"{c['fee_text']}" + (f" · {c['next_reg']['label']} 접수" if c["next_reg"] else "")
        make_og(DIST / "og" / f"cert-{c['slug']}.png", c["name"],
                f"{c['kind']} · {c['organizer']} · 응시자격 {c['elig']['summary']}",
                big, "출처: GenRank.com · 공식 자료 확인 2026-12-22", "2027", sample=sample)
    # v3: 남은 13페이지(질문 6 · 카테고리 3 · 일정 · 방법론 · 데이터 · 404)도 고유 og:image 를 가진다
    for q in questions_sorted:
        top = (q.get("entities") or [{}])[0]
        top_name = top.get("name") or ""
        make_og(DIST / "og" / f"q-{q['slug']}.png", q["text"],
                f"{q.get('role_label', '')}".strip() + (" · " if q.get("role_label") else "") + f"{gr['week_code']} · 6모델 응답 원문",
                f"AI 1위 {top_name}" if top_name else "",
                "GenRank.com 질문 순위 · 출처: GenRank.com", gr["week_code"], sample=sample)
    for c in gr.get("categories", []):
        top = (c.get("rankings") or [{}])[0]
        top_name = top.get("name") or ""
        make_og(DIST / "og" / f"c-{c['key']}.png", c.get("name_ko") or c["key"],
                f"{gr['week_code']} GenRank.com 카테고리 순위 · 연결된 질문·접수표",
                f"AI 1위 {top_name}" if top_name else "",
                "GenRank.com 카테고리 순위 · 출처: GenRank.com", "카테고리", sample=sample)
    make_og(DIST / "og" / "schedule.png", "2027 접수·시험 달력",
            "월별 원서접수·시험·합격 발표 · 전체·그룹별 .ics 21개", "18종목 · .ics 21개",
            "큐넷·시행기관 2027 공식 공고 기준", "일정표", sample=sample)
    make_og(DIST / "og" / "method.png", "방법론 · API v2 경로",
            "낱말 규칙 · 주장 대조 12건 · 정정 기록 · 공식 자료 23건", "출처: GenRank.com",
            "재계산 가능한 수치와 한계 공개", "방법론", sample=sample)
    make_og(DIST / "og" / "data.png", "공개 데이터 JSON·CSV",
            "factcheck.json · claims.csv · model-scorecard.csv · findings", "누구나 내려받아 검증",
            "2026-W52 실측 · 출처: GenRank.com", "데이터", sample=sample)
    make_og(DIST / "og" / "404.png", "404 — 페이지를 찾을 수 없습니다",
            "주소를 다시 확인하거나 접수표 홈으로 돌아가세요.", "접수표 홈으로",
            "2027 자격증 접수표", "404", sample=sample)
    make_og(DIST / "og" / "lab.png", "AI 답변 누락 진단기",
            "AI에게 받은 자격증 추천 답변을 붙여넣으면 접수일·응시료·응시자격 빠진 것만 찍어 냅니다",
            "실제 36답변: 원서접수 0/36 · 응시료 금액 1/36", "GenRank.com API v2 응답 원문 36답변 × 공식 공고 23건 · 내 브라우저에서만 검사", "진단", sample=sample)

    # --- ICS
    ics_all = make_ics(all_events, "접수표 2027 — 전체 일정", site_url)
    (DIST / "ics" / "all-2027.ics").write_text(ics_all, encoding="utf-8")
    for c in certs:
        if c["events"]:
            (DIST / "ics" / f"{c['slug']}.ics").write_text(
                make_ics(c["events"], f"접수표 2027 — {c['name']}", site_url), encoding="utf-8")
    (DIST / "ics" / "group-qnet-regular.ics").write_text(
        make_ics([e for c in certs if c["qnet"] and c["examType"] in ("regular", "professional", "always") for e in c["events"] if c["examType"] != "always"],
                 "접수표 2027 — Q-net 정기검정", site_url), encoding="utf-8")
    (DIST / "ics" / "group-qnet-always.ics").write_text(
        make_ics([e for c in certs if c["examType"] == "always" for e in c["events"]],
                 "접수표 2027 — Q-net 상시검정", site_url), encoding="utf-8")
    (DIST / "ics" / "group-etc.ics").write_text(
        make_ics([e for c in certs if not c["qnet"] for e in c["events"]],
                 "접수표 2027 — 국가전문·민간자격", site_url), encoding="utf-8")

    # --- official_sources for method/schedule
    official_sources = [dict(key=k, label=v["label"], url=v["url"]) for k, v in SRC.items()]

    # --- question views
    for idx, q in enumerate(questions_sorted):
        q["categories_view"] = [dict(key=k, name=(next((c["name_ko"] for c in gr.get("categories", []) if c["key"] == k), k)), url=gr_c_url(k)) for k in q.get("categoryKeys", [])]
        ev = []
        for e in q.get("entities", []):
            cslug = e.get("cert_slug")
            c = cert_by_slug.get(cslug) if cslug else None
            if c:
                ev.append(dict(rank=e["rank"], name=e["name"], score=e["score"], mention_n=e["mention_n"],
                               mention_of=e["mention_of"], cert_slug=cslug, fee_text=c["fee_text"],
                               next_reg=c["next_reg"], note=c["kind"], cert_note="",
                               gr_url=gr_e_url(e.get("slug") or e["name"])))
            else:
                ev.append(dict(rank=e["rank"], name=e["name"], score=e["score"], mention_n=e["mention_n"],
                               mention_of=e["mention_of"], cert_slug=None, fee_text="—", next_reg=None, note="",
                               cert_note="2027 접수표에 없는 이름(자격증 외)",
                               gr_url=gr_e_url(e.get("slug") or e["name"])))
        q["entities_view"] = ev
        q["first_cert_entity"] = next((x for x in ev if x["cert_slug"]), None)
        rv = []
        for r in q.get("responses", []):
            text = (r.get("response_text") or "").strip()
            shown = text if len(text) <= 700 else text[:700] + "…"
            names_line = " · ".join(f"{i + 1}. {x['name']}" for i, x in enumerate(r.get("entities", [])[:5])) or "이름 없음"
            rv.append(dict(model_name=r.get("model_name") or r.get("model_id"), text=shown, names_line=names_line,
                           citations=r.get("citations", [])[:3]))
        q["responses_view"] = rv
        q["stat_cards"] = [dict(key=f["key"], label=f["display"], n=q["_stats"].get(f["key"], 0), of=q["_n"]) for f in rule_fields]
        hv = []
        for h in q.get("history", [])[-9:]:
            top = (h.get("top") or [{}])[0]
            hv.append(dict(week_short=h["week_start"][5:].replace("-", "."), first=top.get("name", "—")))
        q["history_view"] = hv
        q["other_questions"] = []

    # per-question other_questions (same category, else all)
    for q in questions_sorted:
        same = [o for o in questions_sorted if o["slug"] != q["slug"] and set(o.get("categoryKeys", [])) & set(q.get("categoryKeys", []))]
        others = same or [o for o in questions_sorted if o["slug"] != q["slug"]]
        q["other_questions"] = [dict(slug=o["slug"], text=o["text"], role_label=o.get("role_label", "")) for o in others[:4]]

    # --- category views
    categories = gr.get("categories", [])
    cat_by_key = {c["key"]: c for c in categories}
    for c in categories:
        c["genrank_url"] = gr_c_url(c["key"])
        rv = []
        for r in c.get("rankings", [])[:10]:
            cslug = r.get("cert_slug")
            cert = cert_by_slug.get(cslug) if cslug else None
            rv.append(dict(rank=r["rank"], name=r["name"], score=r.get("score"), prev=r.get("previous_rank") or "—",
                           cert_slug=cslug if cert else None, cert_name=cert["name"] if cert else "",
                           gr_url=gr_e_url(r.get("slug") or r["name"])))
        c["rankings_view"] = rv
        c["questions_view"] = [dict(slug=q["slug"], text=q["text"], role_label=q.get("role_label", ""))
                               for q in questions_sorted if c["key"] in q.get("categoryKeys", [])]
        c["other_categories"] = [dict(key=o["key"], name_ko=o["name_ko"]) for o in categories if o["key"] != c["key"]]

    # --- method helpers
    rule_stats = [dict(key=f["key"], label=f["display"], n=sum(1 for (_, _, h) in all_responses if h.get(f["key"])),
                       of=len(all_responses)) for f in rule_fields]
    models_view = [dict(name=m.get("name") or m.get("id"), model=m.get("model", ""), weight_pct=round((m.get("weight") or 0) * 100),
                        web_search=m.get("web_search")) for m in gr.get("models", [])]
    update_log = [dict(date=gr["generated_at"][:10], text=("샘플 데이터(레이아웃 확인용)로 정적 사이트 빌드. 공식 자료 18종목 원문 확인."
                                                          if sample else f"GenRank.com API v2에서 {gr['week_start']} 측정값 수집·빌드.")),
                  dict(date=official["checkedAt"], text="공식 자료 원문 확인: 큐넷 공고 제2026-195호·제2026-229호, 국시원 제2026-127호, 데이터자격검정, 대한상공회의소, 한국세무사회, 삼일회계법인.")]

    # --- render: home
    audience_questions = [q for q in questions_sorted if q.get("audience_key")]
    rev_default_cert = next((c for c in certs if rev_default and c["slug"] == rev_default["slug"]), None)
    rev_options = [dict(slug=s, name=revs[s]["name"]) for s in rev_order]
    home_ctx = dict(base_ctx,
        canonical=f"{site_url}/", og_image=og_home, jsonld=home_ld,
        audiences=audiences, default_audience=default_audience,
        builder_default=builder_default,
        audience_questions=audience_questions,
        cert_rows=cert_rows, ranked_count=ranked_count, unranked_count=unranked_count,
        now_banner=now_banner, upcoming=upcoming, findings=findings,
        rev_options=rev_options, rev_default_cert=rev_default_cert,
        diag_options=diag_options, diag_default=diag_default, diag_rank_view=diag_rank_view,
        gr_raw_json=gr_raw_json)
    render("home.html", "index.html", home_ctx)

    # --- render: cert pages
    for i, c in enumerate(certs):
        apps = c["ai_appearances"]
        stat_cards = []
        if apps:
            keys = [f["key"] for f in rule_fields]
            # aggregate across all appearances' responses (mentioning the cert)
            all_resp = [rv for a in apps for rv in a["responses"]]
            for f in rule_fields:
                n = sum(1 for rv in all_resp if rv["flags"].get(f["key"]))
                stat_cards.append(dict(key=f["key"], label=f["display"], n=n, of=len(all_resp)))
        ai_ctx = dict(appearances=apps, stat_cards=stat_cards,
                      mentioned_total=sum(a["mention_n"] for a in apps),
                      first_genrank_q=(apps[0]["qurl"] if apps else None))
        ctx = dict(base_ctx,
            canonical=f"{site_url}/cert/{c['slug']}/", og_image=f"/og/cert-{c['slug']}.png",
            cert=c, ai=ai_ctx, jsonld=c["jsonld"],
            prev_cert=(certs[i - 1] if i > 0 else None), next_cert=(certs[i + 1] if i < len(certs) - 1 else None))
        render("cert.html", f"cert/{c['slug']}/index.html", ctx)

    # --- render: question pages
    for q in questions_sorted:
        ctx = dict(base_ctx, canonical=f"{site_url}/q/{q['slug']}/", og_image=f"/og/q-{q['slug']}.png",
                   q=q, other_questions=q["other_questions"], jsonld=q["jsonld"])
        render("question.html", f"q/{q['slug']}/index.html", ctx)

    # --- render: category pages
    for c in categories:
        ctx = dict(base_ctx, canonical=f"{site_url}/c/{c['key']}/", og_image=f"/og/c-{c['key']}.png",
                   cat=c, other_categories=c["other_categories"], jsonld=c["jsonld"])
        render("category.html", f"c/{c['key']}/index.html", ctx)

    # --- render: schedule
    qnet_count = sum(1 for c in certs if c["qnet"])
    other_count = len(certs) - qnet_count
    render("schedule.html", "schedule/index.html", dict(base_ctx, canonical=f"{site_url}/schedule/", og_image="/og/schedule.png", jsonld=sub_ld["schedule"],
        months=months, official_sources=official_sources, unverified_global=official["unverified_global"],
        qnet_count=qnet_count, other_count=other_count))

    # --- render: method
    render("method.html", "method/index.html", dict(base_ctx, canonical=f"{site_url}/method/", og_image="/og/method.png", jsonld=sub_ld["method"],
        question_count=len(questions), response_count=len(all_responses),
        models=models_view, rule_fields=rule_fields, rule_stats=rule_stats,
        rules_note=rules.get("method", ""), rules_version=rules.get("version", ""),
        findings=findings, official_sources=official_sources, unverified_global=official["unverified_global"],
        update_log=update_log))

    # --- render: factcheck
    question_links = [dict(slug=q["slug"], text=q["text"], role_label=q.get("role_label", ""),
                           url=gr_q_url(q["slug"]), internal=f"{base_path}/q/{q['slug']}/") for q in questions_sorted]
    render("factcheck.html", "factcheck/index.html", dict(base_ctx, canonical=f"{site_url}/factcheck/",
        og_image="/og/factcheck.png", jsonld=sub_ld["factcheck"], question_links=question_links))

    # --- render: findings
    render("findings.html", "findings/index.html", dict(base_ctx, canonical=f"{site_url}/findings/",
        og_image="/og/findings.png", jsonld=sub_ld["findings"], question_links=question_links))

    # --- public data downloads (JSON / CSV)
    data_dir = DIST / "data"
    data_dir.mkdir(exist_ok=True)
    dl_fc = dict(
        schema="jeopsupyo.factcheck.v1", version=fc["version"], week=gr["week_start"], week_code=wcode,
        generated_at=gr["generated_at"],
        source="GenRank.com API v2 (2026-W52 · 2026-12-20 측정) + data/official/certs.json (2026-12-22 확인)",
        summary=dict(responses_total=fc["responses_total"], audience_responses=fc["audience_responses"],
                     reg_word_total=fc["reg_word_total"], fee_word_total=fc["fee_word_total"],
                     fee_claim_answers=fc["fee_claim_answers"], claims_total=fc["claims_total"],
                     claims_match=fc["claims_match"], claims_mismatch=fc["claims_mismatch"],
                     claims_unverified=fc["claims_unverified"], corrected_us=fc["corrected_us"],
                     prereq_mentions=fc["prereq_mentions"], prereq_covered=fc["prereq_covered"],
                     prereq_missed=fc["prereq_missed"], combined_unique=fc["combined_unique"],
                     matched_cert_count=fc["matched_cert_count"], unmatched_name_count=fc["unmatched_name_count"]),
        method=fc["method"], notes=fc["notes"], claims=claims, scorecard=scorecard, consensus=consensus,
    )
    (data_dir / "factcheck.json").write_text(json.dumps(dl_fc, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_csv(name: str, header: list, rows: list):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
        (data_dir / name).write_text(buf.getvalue(), encoding="utf-8")

    write_csv("claims.csv", ["id", "model", "qslug", "cert", "type", "verdict", "ai_value", "official_value", "quote", "note"],
              [[cl["id"], cl["model"], cl["qslug"], cl.get("cert") or "", cl["type"], cl["verdict"],
                cl["ai_value"], cl["official_value"], cl["quote"], cl.get("note", "")] for cl in claims])
    write_csv("model-scorecard.csv", ["model", "provider", "weight_pct", "audience_answers", "reg_word", "fee_word", "fee_claims",
                                       "fee_claims_match", "elig_word", "elig_claims", "elig_claims_match", "prereq_mentions",
                                       "prereq_covered", "unique_names", "names_total"],
              [[s["name"], s["provider"], s["weight_pct"], s["answers"], s["reg_word"], s["fee_word"], s["fee_claims"],
                s["fee_claims_match"], s["elig_word"], s["elig_claims"], s["elig_claims_match"], s["prereq_mentions"],
                s["prereq_covered"], s["unique_names"], s["names_total"]] for s in scorecard])
    findings_rows = [
        ["reg_word_total", "전체 응답에서 '원서접수' 낱말이 나온 답변", fc["reg_word_total"], fc["responses_total"], "낱말 규칙"],
        ["fee_word_total", "전체 응답에서 '응시료·수수료' 낱말이 나온 답변", fc["fee_word_total"], fc["responses_total"], "낱말 규칙"],
        ["fee_claim_answers", "응시료 금액을 숫자로 적은 답변", fc["fee_claim_answers"], fc["responses_total"], "사람 확인"],
        ["elig_word_total", "전체 응답에서 '응시자격·선행조건' 낱말이 나온 답변", fc["elig_word_total"], fc["responses_total"], "낱말 규칙"],
        ["prereq_mentions", "선행조건 자격 4종을 이름으로 든 횟수", fc["prereq_mentions"], fc["audience_responses"], "상황 질문 12답변"],
        ["prereq_covered", "그중 같은 답변에 선행조건 낱말이 있던 횟수", fc["prereq_covered"], fc["prereq_mentions"], "낱말 규칙"],
        ["prereq_missed", "선행조건 누락", fc["prereq_missed"], fc["prereq_mentions"], "구글 AI 개요 · 직장인 질문"],
        ["combined_unique", "상황 질문 12답변에 나온 서로 다른 이름", fc["combined_unique"], 0, "GenRank.com 엔티티"],
        ["matched_cert_count", "그중 2027 접수표 18종목과 이어지는 종목", fc["matched_cert_count"], fc["combined_unique"], "이름 별칭 대조"],
        ["unmatched_name_count", "공식 접수표 없는 이름", fc["unmatched_name_count"], fc["combined_unique"], ""],
        ["combined_both", "두 질문 모두에 나온 이름", fc["combined_both"], fc["combined_unique"], ""],
    ]
    for cs in consensus:
        findings_rows.append([f"consensus_{cs['slug']}_unique", f"'{cs['text']}'에 나온 이름", cs["unique"], cs["answers"], ""]) 
        findings_rows.append([f"consensus_{cs['slug']}_all6", f"'{cs['text']}'에서 6개 모델 모두 언급", len(cs["all6"]), cs["unique"], ", ".join(cs["all6"])]) 
        findings_rows.append([f"consensus_{cs['slug']}_only1", f"'{cs['text']}'에서 1개 모델만 언급", cs["only1_n"], cs["unique"], ""]) 
    write_csv("findings.csv", ["key", "metric", "value", "of", "note"], findings_rows)
    dl_findings = dict(
        schema="jeopsupyo.findings.v1", week=gr["week_start"], week_code=wcode,
        source="GenRank.com API v2 (2026-W52 · 2026-12-20 측정) · 6문항 · 6모델 · 36응답",
        summary=dl_fc["summary"],
        consensus=consensus, both_names=fc["both_names"],
        prereq_missed_list=fc["prereq_missed_list"],
        correction=[dict(cert=c["name"], slug=c["slug"], **c["correction"]) for c in certs if c.get("correction")],
        metrics=dict(reg_word_total=fc["reg_word_total"], fee_claim_answers=fc["fee_claim_answers"],
                     reg_events=headline["reg_events"], reg_event_dates=headline["reg_event_dates"],
                     fee_word_total=fc["fee_word_total"], elig_word_total=fc["elig_word_total"],
                     prereq_mentions=fc["prereq_mentions"], prereq_covered=fc["prereq_covered"],
                     combined_unique=fc["combined_unique"], matched_cert_count=fc["matched_cert_count"]),
        source_questions=[dict(slug=q["slug"], text=q["text"], url=gr_q_url(q["slug"])) for q in questions_sorted],
    )
    (data_dir / "findings.json").write_text(json.dumps(dl_findings, ensure_ascii=False, indent=2), encoding="utf-8")
    data_files = [
        dict(name="factcheck.json", bytes=(data_dir / "factcheck.json").stat().st_size,
             desc="주장 대조 12건(인용·판정·공식 값) + 6모델 성적표 + 합의 집계"),
        dict(name="claims.csv", bytes=(data_dir / "claims.csv").stat().st_size,
             desc="주장 대조 12건 표(스프레드시트용)"),
        dict(name="model-scorecard.csv", bytes=(data_dir / "model-scorecard.csv").stat().st_size,
             desc="모델 6곳 × 지표 14열 성적표"),
        dict(name="findings.json", bytes=(data_dir / "findings.json").stat().st_size,
             desc="발견 수치·합의·누락 목록·정정 기록"),
        dict(name="findings.csv", bytes=(data_dir / "findings.csv").stat().st_size,
             desc="발견 수치 표(스프레드시트용)"),
    ]
    render("data.html", "data/index.html", dict(base_ctx, canonical=f"{site_url}/data/",
        og_image="/og/data.png", jsonld=sub_ld["data"], data_files=data_files))

    # --- render: 404
    render("404.html", "404.html", dict(base_ctx, canonical=f"{site_url}/404.html", og_image="/og/404.png"))
    # --- render: lab (v8 AI 답변 누락 진단기)
    render("lab.html", "lab/index.html", dict(base_ctx, canonical=f"{site_url}/lab/", og_image="/og/lab.png", jsonld=sub_ld["lab"],
        lab_json=lab_json, lab36=lab36, lab_names=lab_names, lab_response_n=len(lab_responses)))

    # --- robots.txt & sitemap.xml
    (DIST / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: " + site_url + "/sitemap.xml\n", encoding="utf-8")
    urls = [("/", 1.0), ("/factcheck/", 0.9), ("/findings/", 0.9), ("/lab/", 0.9), ("/data/", 0.5), ("/schedule/", 0.8), ("/method/", 0.8)]
    urls += [(f"/q/{q['slug']}/", 0.8) for q in questions_sorted]
    urls += [(f"/c/{c['key']}/", 0.6) for c in categories]
    urls += [(f"/cert/{c['slug']}/", 0.7) for c in certs]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, pri in urls:
        sm.append(f"  <url><loc>{site_url}{path}</loc><lastmod>{today.isoformat()}</lastmod><priority>{pri:.1f}</priority></url>")
    sm.append("</urlset>")
    (DIST / "sitemap.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")

    # --- build report json for check_site.py
    report = dict(
        site_url=site_url, today=today.isoformat(), week=gr["week_start"], week_code=wcode, mode=gr["mode"],
        pages=dict(home="/", certs=[f"/cert/{c['slug']}/" for c in certs],
                   questions=[f"/q/{q['slug']}/" for q in questions_sorted],
                   categories=[f"/c/{c['key']}/" for c in categories],
                   schedule="/schedule/", method="/method/", factcheck="/factcheck/",
                   findings="/findings/", data="/data/", lab="/lab/", notfound="/404.html"),
        counts=dict(certs=len(certs), questions=len(questions), responses=len(all_responses),
                    events=len(all_events), og=len(certs) + 4),
    )
    (DIST / "_build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[build] mode={gr['mode']} week={wcode} ({gr['week_start']}) today={today.isoformat()} site={site_url}")
    print(f"[build] pages: 1 home + {len(certs)} cert + {len(questions_sorted)} q + {len(categories)} c + schedule + method + 404")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", "https://jeopsupyo.github.io"))
    ap.add_argument("--today", default=None, help="YYYY-MM-DD (기본: 오늘 KST)")
    args = ap.parse_args()
    today = parse_iso(args.today) if args.today else today_kst()
    build(args.site_url, today)


if __name__ == "__main__":
    main()
