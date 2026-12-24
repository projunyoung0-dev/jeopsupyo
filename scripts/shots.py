#!/usr/bin/env python3
"""로컬 dist/ 를 띄우고 모바일·데스크톱 핵심 화면을 캡처한다 (Playwright headless Chromium).

사용: python scripts/shots.py [--dist dist] [--out docs/shots]
결과: docs/shots/*.png + docs/shots/report.json (가로 넘침·콘솔 오류·글꼴 로드 확인)
"""
from __future__ import annotations

import argparse
import functools
import glob
import json
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHROME = "/workspace/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell"
CHROME_LIBS = ["/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu", "/workspace/.local/chromelibs/lib/x86_64-linux-gnu"]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def launch(p):
    env = dict(os.environ)
    libs = [d for d in CHROME_LIBS if os.path.isdir(d)]
    if libs:
        env["LD_LIBRARY_PATH"] = ":".join(libs + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else []))
    exe = os.environ.get("CHROME_PATH", DEFAULT_CHROME)
    if os.path.exists(exe):
        return p.chromium.launch(executable_path=exe, args=["--no-sandbox", "--font-render-hinting=none"], env=env)
    return p.chromium.launch(args=["--no-sandbox"], env=env)


SHOTS = [
    # name, path, width, height, full_page, actions
    ("m390-home", "/", 390, 844, False, []),
    ("m390-home-full", "/", 390, 844, True, []),
    ("m390-home-careworker", "/?cert=care-worker", 390, 844, False, []),
    ("m390-home-diag-careworker", "/?cert=electrician-craftsman", 390, 844, True, [("select", "#diag-cert=care-worker")]),
    ("m390-home-diag", "/", 390, 844, False, []),
    ("m390-lab", "/lab/", 390, 844, False, []),
    ("m390-lab-full", "/lab/", 390, 844, True, []),
    ("m390-lab-result", "/lab/", 390, 844, True, [("select", "#lab-sample=0"), ("click", "#lab-load"), ("click", "#lab-run")]),
    ("d1280x720-lab", "/lab/", 1280, 720, False, []),
    ("d1280-lab-full", "/lab/", 1280, 900, True, []),
    ("m390-home-builder", "/?aud=worker&budget=60000&nopreq=1", 390, 844, False, []),
    ("m390-home-archive", "/#archive", 390, 844, False, []),
    ("m390-home-worker", "/", 390, 844, False, [("click", ".chip[data-chip='worker']")]),
    ("m390-home-worker-full", "/", 390, 844, True, [("click", ".chip[data-chip='worker']")]),
    ("m390-home-filter", "/", 390, 844, True, [("click", ".fbtn[data-budget='60000']"), ("check", "#f-noprereq")]),
    ("m390-factcheck", "/factcheck/", 390, 844, False, []),
    ("m390-factcheck-full", "/factcheck/", 390, 844, True, []),
    ("m390-findings", "/findings/", 390, 844, False, []),
    ("m390-findings-full", "/findings/", 390, 844, True, []),
    ("m390-data", "/data/", 390, 844, False, []),
    ("m390-cert-electrician", "/cert/electrician-craftsman/", 390, 844, True, []),
    ("m390-cert-electrician-top", "/cert/electrician-craftsman/", 390, 844, False, []),
    ("m390-cert-careworker", "/cert/care-worker/", 390, 844, True, []),
    ("m390-cert-careworker-top", "/cert/care-worker/", 390, 844, False, []),
    ("m390-q-midlife", "/q/learning-best-general-2/", 390, 844, True, []),
    ("m390-schedule", "/schedule/", 390, 844, False, []),
    ("m390-schedule-full", "/schedule/", 390, 844, True, []),
    ("m390-method", "/method/", 390, 844, False, []),
    ("m390-method-full", "/method/", 390, 844, True, []),
    ("m390-state-empty", "/?state=empty", 390, 844, False, []),
    ("m390-state-slow", "/?state=slow", 390, 844, False, []),
    ("m390-state-error", "/?state=error", 390, 844, False, []),
    ("m390-404", "/404.html", 390, 844, False, []),
    ("m375-home", "/", 375, 812, False, []),
    ("m360-home", "/", 360, 800, False, []),
    ("m360-cert-electrician", "/cert/electrician-craftsman/", 360, 800, False, []),
    ("d1280x720-home", "/", 1280, 720, False, []),
    ("d1280x720-factcheck", "/factcheck/", 1280, 720, False, []),
    ("d1280x720-findings", "/findings/", 1280, 720, False, []),
    ("d1280-home", "/", 1280, 900, False, []),
    ("d1280-home-full", "/", 1280, 900, True, []),
    ("d1280-factcheck-full", "/factcheck/", 1280, 900, True, []),
    ("d1280-findings-full", "/findings/", 1280, 900, True, []),
    ("d1280-cert-electrician", "/cert/electrician-craftsman/", 1280, 900, False, []),
    ("d1280-cert-electrician-full", "/cert/electrician-craftsman/", 1280, 900, True, []),
    ("d1280-schedule", "/schedule/", 1280, 900, False, []),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default=str(ROOT / "dist"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "shots"))
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright

    srv, port = start_server(Path(args.dist))
    base = f"http://127.0.0.1:{port}"
    report = {"base": base, "shots": [], "errors": []}
    with sync_playwright() as p:
        browser = launch(p)
        for name, path, w, h, full, actions in SHOTS:
            if args.only and args.only not in name:
                continue
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w <= 480 else 1)
            page = ctx.new_page()
            errs = []
            page.on("console", lambda m: errs.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(f"pageerror:{e}"))
            page.on("requestfailed", lambda r: errs.append(f"reqfail:{r.url}:{r.failure}"))
            page.goto(base + path, wait_until="networkidle")
            page.evaluate("document.fonts && document.fonts.ready")
            page.wait_for_timeout(350)
            for act, sel in actions:
                if act == "click":
                    page.click(sel)
                elif act == "check":
                    page.check(sel)
                elif act == "select":
                    s, v = sel.split("=", 1)
                    page.select_option(s, v)
                page.wait_for_timeout(250)
            page.screenshot(path=str(out / f"{name}.png"), full_page=full)
            metrics = page.evaluate("""() => ({
              scrollWidth: document.documentElement.scrollWidth,
              innerWidth: window.innerWidth,
              scrollHeight: document.documentElement.scrollHeight,
              title: document.title,
              fonts: Array.from(document.fonts).map(f => ({family: f.family, status: f.status})),
              visibleRows: document.querySelectorAll('#jeopsu-table tr.jrow:not([hidden])').length
            })""")
            overflow = metrics["scrollWidth"] - metrics["innerWidth"]
            rec = dict(name=name, path=path, w=w, h=h, full=full, overflow=overflow, errors=errs,
                       scrollHeight=metrics["scrollHeight"], visibleRows=metrics["visibleRows"], title=metrics["title"])
            report["shots"].append(rec)
            if overflow > 0 or errs:
                report["errors"].append(rec)
            print(f"[shot] {name:32s} {w}x{h} overflow={overflow} errs={len(errs)} rows={metrics['visibleRows']} h={metrics['scrollHeight']}")
            ctx.close()
        browser.close()
    srv.shutdown()
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[shots] errors:", len(report["errors"]))


if __name__ == "__main__":
    main()
