#!/usr/bin/env python3
"""GenRank.com API v2에서 이번 주 측정값을 읽어 data/genrank/{week_start}.json 과 latest.json 으로 저장한다.

- 키는 환경변수 GENRANK_API_KEY 로만 읽고 화면·로그·파일에 쓰지 않는다.
- CORS 헤더가 없으므로 브라우저가 아니라 빌드 타임(서버/Actions)에서만 호출한다.
- 새 측정 주는 /runs?language=ko 의 completed 실행에서 고른다.
- 응답 원문(response_text)은 'AI가 말해 주지 않은 것' 낱말 계산을 위해 그대로 저장한다.

사용:
  GENRANK_API_KEY=grk_... python scripts/fetch_genrank.py [--week 2026-12-20] [--out-dir data/genrank] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
KST = ZoneInfo("Asia/Seoul")
DEFAULT_BASE = "https://www.genrank.com/api/v2"
UA = "jeopsupyo-fetch/1.0 (static site build; +https://github.com/)"


class ApiError(RuntimeError):
    pass


class GenRankClient:
    def __init__(self, base: str, key: str, lang: str = "ko", timeout: int = 30):
        self.base = base.rstrip("/")
        self.key = key
        self.lang = lang
        self.timeout = timeout
        self.calls: list[str] = []

    def get(self, path: str, params: dict | None = None, retries: int = 3):
        q = {"language": self.lang}
        for k, v in (params or {}).items():
            if v is not None:
                q[k] = v
        url = f"{self.base}{path}?{urllib.parse.urlencode(q)}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
            "User-Agent": UA,
        })
        last = None
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    self.calls.append(path)
                    if r.status == 304:
                        return None
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                body = ""
                try:
                    body = e.read().decode("utf-8", "ignore")[:300]
                except Exception:
                    pass
                if e.code in (429, 503) and attempt < retries - 1:
                    wait = e.headers.get("Retry-After") if e.headers else None
                    try:
                        wait = int(wait)
                    except Exception:
                        wait = 5 * (attempt + 1)
                    time.sleep(max(1, min(wait, 60)))
                    last = e
                    continue
                if e.code == 401:
                    raise ApiError("401 UNAUTHORIZED — GENRANK_API_KEY 가 올바른지, 정지되지 않았는지 확인하세요.") from None
                raise ApiError(f"HTTP {e.code} on {path}: {body}") from None
            except urllib.error.URLError as e:
                if attempt < retries - 1:
                    time.sleep(3 * (attempt + 1))
                    last = e
                    continue
                raise ApiError(f"network error on {path}: {e.reason}") from None
        raise ApiError(f"failed after retries on {path}: {last}")

    def remaining(self):
        # 응답 헤더를 직접 읽지 않고 호출 수만 기록 (쿼터 추정용)
        return len(self.calls)


def norm(s: str) -> str:
    return re.sub(r"[\s()\[\]·・,.\-]+", "", (s or "")).lower()


def load_cert_alias_map() -> dict[str, str]:
    certs = json.loads((ROOT / "data" / "official" / "certs.json").read_text(encoding="utf-8"))["certs"]
    amap: dict[str, str] = {}
    for c in certs:
        for a in [c["name"]] + c.get("aliases", []):
            n = norm(a)
            if n:
                amap.setdefault(n, c["slug"])
    return amap


def match_cert(name: str, amap: dict[str, str]) -> str | None:
    n = norm(name)
    if not n:
        return None
    if n in amap:
        return amap[n]
    # 부분 일치 (예: '전기기능사(필기)' 같은 표기)
    for alias, slug in amap.items():
        if len(alias) >= 4 and (alias in n or n in alias):
            return slug
    return None


def question_entities_from_history(res: dict, hist: dict, week: str):
    """질문별 교차모델 순위: /questions/{slug}/history 의 최신 주 포인트(model_id NULL 우선)에서."""
    ent_meta = {e["id"]: e for e in res.get("entities", [])}
    for p in hist.get("points", []):
        eid = p.get("entity_id")
        if eid and eid not in ent_meta:
            # 엔티티 메타가 results.entities 에 없는 경우 history.entities 로 보충
            pass
    for e in hist.get("entities", []):
        ent_meta.setdefault(e["id"], e)

    weeks = sorted({p["week_start"] for p in hist.get("points", []) if p.get("week_start")})
    if not weeks:
        return {}, {}
    cur_week = week if week in weeks else weeks[-1]
    prev_week = weeks[weeks.index(cur_week) - 1] if weeks.index(cur_week) > 0 else None

    def ranks_for(w):
        cross, anyp = {}, {}
        for p in hist.get("points", []):
            if p.get("week_start") != w or not p.get("mentioned", True) or p.get("rank") is None:
                continue
            eid = p.get("entity_id")
            if p.get("model_id") is None:
                cross[eid] = p["rank"]
            else:
                anyp[eid] = min(anyp.get(eid, 10 ** 6), p["rank"])
        return cross or anyp

    cur = ranks_for(cur_week)
    prev = ranks_for(prev_week) if prev_week else {}
    return cur, prev


def fetch_question(client: GenRankClient, slug: str, role: str, week: str, amap: dict[str, str]) -> tuple[dict, dict]:
    res = client.get(f"/questions/{slug}/results", {"week": week})
    hist = client.get(f"/questions/{slug}/history", {"weeks": 9})
    models = res.get("models", [])
    model_name = {m["model_id"]: m.get("name") or m.get("model_id") for m in models}
    q = res.get("question", {})

    responses = []
    mention_models: dict[str, set] = {}
    rank_sum: dict[str, list] = {}
    for r in res.get("responses", []):
        ents = r.get("entities", []) or []
        for e in ents:
            key = e.get("name") or e.get("id")
            mention_models.setdefault(key, set()).add(r.get("model_id"))
            if e.get("rank"):
                rank_sum.setdefault(key, []).append(e["rank"])
        responses.append(dict(
            model_id=r.get("model_id"),
            model_name=model_name.get(r.get("model_id"), r.get("model_id")),
            measured_at=r.get("measured_at"),
            week_start=r.get("week_start") or week,
            status=r.get("status"),
            response_text=r.get("response_text") or "",
            entities=[dict(id=e.get("id"), slug=e.get("slug"), name=e.get("name"), rank=e.get("rank"), role=e.get("role")) for e in ents],
            citations=[dict(url=c.get("url"), domain=c.get("domain"), title=c.get("title"), type=c.get("type")) for c in (r.get("citations") or [])[:6]],
        ))

    # 공식 교차모델 순위 (history 최신 주)
    official_ranks, prev_ranks = question_entities_from_history(res, hist, week)

    # results.entities + responses 에 나온 이름 합치기
    by_id: dict[str, dict] = {}
    for e in res.get("entities", []):
        by_id[e.get("id")] = dict(id=e.get("id"), slug=e.get("slug"), name=e.get("name"))
    for e in hist.get("entities", []):
        by_id.setdefault(e.get("id"), dict(id=e.get("id"), slug=e.get("slug"), name=e.get("name")))
    for r in res.get("responses", []):
        for e in r.get("entities", []) or []:
            by_id.setdefault(e.get("id"), dict(id=e.get("id"), slug=e.get("slug"), name=e.get("name")))

    # 순위: 공식 history rank 우선 → 없으면 언급 모델 수·평균 순위로 정렬
    def fallback_key(item):
        eid, e = item
        name = e.get("name")
        cnt = len(mention_models.get(name, set()))
        rk = rank_sum.get(name) or [99]
        return (-cnt, sum(rk) / len(rk), name)

    if official_ranks:
        ordered = sorted(by_id.items(), key=lambda it: (official_ranks.get(it[0], 10 ** 6), it[1].get("name") or ""))
    else:
        ordered = sorted(by_id.items(), key=fallback_key)

    entities = []
    for rank, (eid, e) in enumerate(ordered, start=1):
        name = e.get("name") or eid
        ents_in_resp = sum(1 for r in res.get("responses", []) if any(x.get("name") == name for x in (r.get("entities") or [])))
        entities.append(dict(
            rank=official_ranks.get(eid, rank) if official_ranks else rank,
            entity_id=eid,
            slug=e.get("slug"),
            name=name,
            score=None,
            previous_rank=prev_ranks.get(eid),
            cert_slug=match_cert(name, amap),
            trials=None,
            mentions=None,
            responses_mentioning=ents_in_resp,
            responses_total=len(res.get("responses", [])),
            models_mentioning=len(mention_models.get(name, set())),
        ))
    entities.sort(key=lambda x: (x["rank"], -x["responses_mentioning"], x["name"]))

    # history: 주별 1위 (교차모델 rank 최소)
    ent_name = {eid: e.get("name") for eid, e in by_id.items()}
    by_week: dict[str, dict] = {}
    for p in hist.get("points", []):
        if p.get("rank") is None or not p.get("mentioned", True):
            continue
        w = p.get("week_start")
        eid = p.get("entity_id")
        if p.get("model_id") is not None:
            continue  # 교차모델 포인트가 있으면 그것만 사용
        cur = by_week.setdefault(w, {})
        cur[eid] = min(cur.get(eid, 10 ** 6), p["rank"])
    if not by_week:  # 교차모델 포인트가 없으면 모델별 최소 순위로 대체
        for p in hist.get("points", []):
            if p.get("rank") is None or not p.get("mentioned", True):
                continue
            w, eid = p.get("week_start"), p.get("entity_id")
            cur = by_week.setdefault(w, {})
            cur[eid] = min(cur.get(eid, 10 ** 6), p["rank"])
    history = []
    for w in sorted(by_week.keys())[-9:]:
        top3 = sorted(by_week[w].items(), key=lambda kv: kv[1])[:3]
        history.append(dict(week_start=w, top=[dict(name=ent_name.get(eid, eid), rank=r) for eid, r in top3]))

    doc_q = dict(
        slug=q.get("slug") or slug,
        text=q.get("text") or "",
        categoryKeys=q.get("categories") or [],
        role=role,
        week_start=res.get("week_start") or week,
        entities=entities,
        responses=responses,
        history=history,
    )
    return doc_q, res


def discover_questions(client: GenRankClient, cfg: dict):
    """data/questions.json 의 검색어로 카테고리→질문을 찾아 후보 목록을 만든다."""
    disc = cfg.get("discovery", {})
    kws = disc.get("question_keywords", ["자격증"])
    cat_keys: list[str] = []
    for qtext in disc.get("category_queries", []):
        try:
            res = client.get("/categories", {"q": qtext, "limit": 12})
        except ApiError:
            continue
        for c in res.get("categories", []):
            k = c.get("key")
            if k and k not in cat_keys:
                cat_keys.append(k)
    candidates: dict[str, dict] = {}
    for k in cat_keys[:8]:
        try:
            res = client.get(f"/categories/{k}/questions", {"limit": 100})
        except ApiError:
            continue
        for qu in res.get("questions", []):
            if qu.get("region_id"):
                continue
            text = qu.get("text") or ""
            if not any(kw in text for kw in kws):
                continue
            if qu["slug"] not in candidates:
                candidates[qu["slug"]] = dict(slug=qu["slug"], text=text, categoryKeys=q_categories(qu, res, k),
                                              score=(qu.get("rank") or {}).get("score") or 0)
    return candidates, cat_keys


def q_categories(qu: dict, res: dict, key: str) -> list[str]:
    cats = qu.get("categories")
    if isinstance(cats, list) and cats:
        return [c if isinstance(c, str) else c.get("key") for c in cats]
    return [key]


def resolve_questions(cfg: dict, candidates: dict):
    out = []
    used = set()
    for a in cfg.get("audiences", []):
        slug = a.get("question_slug")
        cand = candidates.get(slug)
        if not cand:
            kws = a.get("match_keywords", [])
            matches = [c for c in candidates.values() if any(k in c["text"] for k in kws)]
            matches.sort(key=lambda c: -c.get("score", 0))
            cand = matches[0] if matches else None
        if cand:
            out.append(dict(slug=cand["slug"], text=cand["text"], role=f"audience:{a['key']}"))
            used.add(cand["slug"])
        elif slug:
            out.append(dict(slug=slug, text=a.get("hint", slug), role=f"audience:{a['key']}"))
            used.add(slug)
    for s in cfg.get("study", []):
        slug = s.get("slug")
        cand = candidates.get(slug)
        if not cand:
            kws = s.get("match_keywords", [])
            matches = [c for c in candidates.values() if c["slug"] not in used and any(k in c["text"] for k in kws)]
            matches.sort(key=lambda c: -c.get("score", 0))
            cand = matches[0] if matches else None
        if cand and cand["slug"] not in used:
            out.append(dict(slug=cand["slug"], text=cand["text"], role=s.get("role", "study")))
            used.add(cand["slug"])
    # 남은 후보 중 상위 2개까지 보충
    extra = sorted([c for c in candidates.values() if c["slug"] not in used], key=lambda c: -c.get("score", 0))
    for c in extra[:2]:
        out.append(dict(slug=c["slug"], text=c["text"], role="study:extra"))
    return out


def fetch_categories(client: GenRankClient, cat_keys: list[str], week: str, amap: dict[str, str]):
    # 성적/학원 관련 상위 카테고리 위주로 최대 3개
    picked = []
    for k in cat_keys:
        if "learn" in k or "certification" in k or "education" in k or len(picked) < 2:
            if k not in picked:
                picked.append(k)
        if len(picked) >= 3:
            break
    cats = []
    for k in picked:
        try:
            detail = client.get(f"/categories/{k}")
            ranks = client.get(f"/categories/{k}/rankings", {"week": week, "limit": 10})
        except ApiError:
            continue
        cat = (detail or {}).get("category", {}) or (ranks or {}).get("category", {})
        rlist = []
        for r in (ranks or {}).get("rankings", [])[:10]:
            cslug = match_cert(r.get("name") or "", amap)
            rlist.append(dict(rank=r.get("rank"), name=r.get("name"), slug=r.get("slug"), score=r.get("score"),
                              previous_rank=r.get("previous_rank"), cert_slug=cslug))
        cats.append(dict(key=k, name_ko=cat.get("name_ko") or k,
                         question_count=(detail or {}).get("category", {}).get("questions", 0),
                         rankings=rlist))
    return cats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None, help="측정 주 시작일(일요일 YYYY-MM-DD). 기본: /runs에서 최신 completed")
    ap.add_argument("--out-dir", default=str(ROOT / "data" / "genrank"))
    ap.add_argument("--base", default=os.environ.get("GENRANK_API_BASE", DEFAULT_BASE))
    ap.add_argument("--dry-run", action="store_true", help="API 호출과 질문 선택만 확인하고 저장하지 않음")
    args = ap.parse_args()

    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if not key:
        print("[fetch] GENRANK_API_KEY 환경변수가 없습니다. 저장된 데이터를 그대로 둡니다.", file=sys.stderr)
        return 0
    if not key.startswith("grk_"):
        print("[fetch] 경고: GENRANK_API_KEY 는 보통 grk_ 로 시작합니다. 계속 시도합니다.", file=sys.stderr)

    client = GenRankClient(args.base, key, "ko")
    cfg = json.loads((ROOT / "data" / "questions.json").read_text(encoding="utf-8"))
    amap = load_cert_alias_map()

    # 1) 최신 completed 측정 주
    runs = client.get("/runs", {"weeks": 6})
    completed = [r for r in runs.get("runs", []) if r.get("status") == "completed" and r.get("scope", "national") == "national" and (r.get("language") in ("ko", None))]
    if not completed:
        raise ApiError("/runs?language=ko 에 completed 실행이 없습니다.")
    latest_run = max(completed, key=lambda r: r["week_start"])
    week = args.week or latest_run["week_start"]
    print(f"[fetch] latest completed week: {latest_run['week_start']} → 사용할 주: {week}")

    # 2) 질문 찾기
    candidates, cat_keys = discover_questions(client, cfg)
    resolved = resolve_questions(cfg, candidates)
    print("[fetch] questions:", ", ".join(f"{q['slug']}[{q['role']}]" for q in resolved))

    # 3) 질문별 결과·history
    questions = []
    for q in resolved:
        dq, _ = fetch_question(client, q["slug"], q["role"], week, amap)
        questions.append(dq)
        print(f"[fetch]  - {q['slug']}: entities {len(dq['entities'])}, responses {len(dq['responses'])}, matched certs {sum(1 for e in dq['entities'] if e['cert_slug'])}")

    # 4) 모델·방법론·카테고리
    try:
        models_res = client.get("/models")
        models = [dict(id=m.get("model_id") or m.get("id"), name=m.get("name"), model=m.get("model_name") or m.get("model"),
                       provider=m.get("provider"), weight=m.get("weight"), web_search=m.get("web_search"),
                       collection=m.get("collection"))
                  for m in models_res.get("models", [])]
    except ApiError:
        models = []
    methodology_version = None
    for q in questions:
        pass
    try:
        meth = client.get("/methodology")
        methodology_version = (meth.get("current") or {}).get("version")
    except ApiError:
        pass
    if not models:
        # results 응답의 models 로 대체
        seen = {}
        for q in questions:
            for e in q.get("responses", []):
                seen.setdefault(e["model_id"], dict(id=e["model_id"], name=e["model_name"]))
        models = list(seen.values())

    categories = fetch_categories(client, cat_keys, week, amap)

    ws = date.fromisoformat(week)
    mon = ws + timedelta(days=1)
    iso = mon.isocalendar()
    doc = dict(
        schema="jeopsupyo.genrank.dataset.v1",
        mode="api",
        language="ko",
        generated_at=datetime.now(KST).replace(microsecond=0).isoformat(),
        week_start=week,
        week_label=f"{iso.year}-{iso.week:02d}주",
        next_week_start=(ws + timedelta(days=7)).isoformat(),
        methodology_version=methodology_version or "—",
        edition=week,
        models=models,
        questions=questions,
        categories=categories,
        meta=dict(
            source="GenRank.com API v2",
            base=args.base,
            endpoints=["/runs", "/categories", "/categories/{key}/questions", "/questions/{slug}/results",
                       "/questions/{slug}/history", "/categories/{key}", "/categories/{key}/rankings", "/models", "/methodology"],
            api_calls=len(client.calls),
            run=dict(id=latest_run.get("id"), week_start=latest_run.get("week_start"), completed_at=latest_run.get("completed_at")),
            note="GenRank.com API v2 응답을 가공 없이 저장한 값. 인용 시 출처: GenRank.com 표기.",
        ),
    )
    if args.dry_run:
        print("[fetch] dry-run: API 호출", len(client.calls), "회, 질문", len(questions), "개")
        return 0

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in (f"{week}.json", "latest.json"):
        (out_dir / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[fetch] saved {out_dir / (week + '.json')} and latest.json (API calls: {len(client.calls)})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ApiError as e:
        print(f"[fetch] ERROR: {e}", file=sys.stderr)
        sys.exit(1)
