#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 최저시급·주휴수당·4대보험 실수령액 계산기 — 로컬 Playwright 전수 검증

실행 (프로젝트 루트 기준):
    python3 tests/verify.py
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PREVIEWS = os.path.join(ROOT, "previews")
REPORT_PATH = os.path.join(HERE, "report.json")
TODAY = "2026-12-21"
DEPLOY_URL = "https://koreansumilim.github.io/hourly-wage-calc/"
AI_FINDER_URL = "https://koreansumilim.github.io/ai-income-finder/"
OFFICIAL_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
MOCK_MID_URL = "https://link.coupang.com/a/MOCKWAGE1"
MOCK_BOTTOM_URL = "https://link.coupang.com/a/MOCKWAGE2"
# 1팀 쿠팡 파트너스 라이브 단축 링크 (2026-12-21 반영)
LIVE_MID_URL = "https://link.coupang.com/a/jD4fEjbPIy"
LIVE_BOTTOM_URL = "https://link.coupang.com/a/jD4lTHXA5I"
# 함께 보면 좋은 실전 가이드 (2팀 임출판 크티 엑셀+PDF 세트 · 결과 영역 아래)
EBOOK_GUIDE_URL = "https://ctee.kr/item/store/134218"
EBOOK_GUIDE_TITLE = "2027 최저임금 10,700원 반영 | 알바 급여·주휴수당 계산 엑셀 + 가이드 PDF"
EBOOK_GUIDE_PRICE = "4,900원"
EBOOK_GUIDE_CTA = "세트 살펴보기"

BUNDLED_LIBS = "/workspace/.local/chromium-deps/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(BUNDLED_LIBS):
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if BUNDLED_LIBS not in cur:
        os.environ["LD_LIBRARY_PATH"] = BUNDLED_LIBS + (":" + cur if cur else "")

from playwright.sync_api import sync_playwright  # noqa: E402

KST = timezone(timedelta(hours=9))
results = []
metrics = {}


def check(cid, name, cond, detail=""):
    ok = bool(cond)
    results.append({"id": cid, "name": name, "ok": ok, "detail": str(detail)[:500]})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} — {name}" + (f" :: {detail}" if detail else ""))
    return ok


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


def start_server():
    port = free_port()
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 10
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return proc, f"http://127.0.0.1:{port}"
        time.sleep(0.1)
    raise RuntimeError("server did not start")


class ConsoleTracker:
    def __init__(self, base_origin):
        self.base_origin = base_origin
        self.console_errors = []; self.page_errors = []; self.external_requests = []; self.failed_requests = []

    def attach(self, page, label=""):
        def on_console(msg):
            if msg.type == "error":
                self.console_errors.append(f"{label}: {msg.text}")

        def on_pageerror(err):
            self.page_errors.append(f"{label}: {err}")

        def on_request(req):
            url = req.url
            if url.startswith("data:") or url.startswith("blob:"):
                return
            if not url.startswith(self.base_origin):
                (self.external_requests.append(f"{label}: {url}") if ("goatcounter" not in url and "gc.zgo.at" not in url) else None)

        def on_failed(req):
            if req.url.startswith("data:"):
                return
            self.failed_requests.append(f"{label}: {req.url}")

        page.on("console", on_console); page.on("pageerror", on_pageerror)
        page.on("request", on_request); page.on("requestfailed", on_failed)


def overflow_info(page):
    return page.evaluate("""() => {
        const de = document.documentElement; const win = window.innerWidth; const offenders = [];
        document.querySelectorAll('body *').forEach(el => {
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden') return;
            if (el.closest('.table-wrap')) return; // 표는 자체 가로 스크롤 컨테이너 안에서 스크롤됨
            const r = el.getBoundingClientRect();
            if (r.width > 0 && (r.right > win + 1 || r.left < -1)) {
                offenders.push({tag: el.tagName, cls: el.className && String(el.className).slice(0, 60), left: Math.round(r.left), right: Math.round(r.right)});
            }
        });
        return {docScrollWidth: de.scrollWidth, innerWidth: win, offenders: offenders.slice(0, 8)};
    }""")


def hide_toast(page):
    page.evaluate("() => { const t = document.querySelector('#toast'); if (t) t.hidden = true; }")


def static_header(page, on):
    page.evaluate("(on) => { const h = document.querySelector('.site-header'); if (h) h.style.position = on ? 'static' : ''; }", on)


def make_og_image(browser, path):
    html = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>
      * { box-sizing: border-box; margin: 0; padding: 0; }
      body { width: 1200px; height: 630px; overflow: hidden; font-family: "Noto Sans CJK KR", "Liberation Sans", sans-serif; background: #F1FBF7; }
      .wrap { position: relative; width: 100%; height: 100%; padding: 52px 70px; display: flex; flex-direction: column; justify-content: space-between;
        background: radial-gradient(600px 400px at 100% 0%, #FBF0C9, transparent 62%), radial-gradient(560px 400px at 0% 100%, #D6F4EA, transparent 66%), #F1FBF7; }
      .topline { display:flex; justify-content:space-between; font-size:16px; font-weight:800; letter-spacing:1.5px; color:#648279; border-top:3px solid #1C3B33; border-bottom:1px solid #B9DDD2; padding:10px 0; }
      .brand { display:flex; align-items:center; gap:14px; font-weight:800; font-size:27px; color:#1C3B33; margin-top:20px; }
      .brand b { color:#1E7C64; }
      .mark { width:54px; height:54px; border-radius:15px; background:#2A9E80; display:flex; align-items:center; justify-content:center; }
      .eyebrow { display:inline-block; margin-top:14px; padding:9px 18px; border-radius:999px; background:#FFFFFF; border:1px solid #A9E2D2; color:#1E7C64; font-weight:800; font-size:19px; }
      h1 { font-weight:800; font-size:66px; line-height:1.15; letter-spacing:-3px; color:#1C3B33; margin-top:14px; }
      h1 em { font-style:normal; color:#1E7C64; background:linear-gradient(transparent 62%, #FBF3D2 62%); padding:0 4px; }
      p.sub { margin-top:12px; font-size:22px; color:#37584E; font-weight:600; }
      .chips { display:flex; gap:11px; margin-top:18px; flex-wrap:wrap; }
      .chips span { font-size:18px; font-weight:800; padding:8px 16px; border-radius:999px; border:1px solid #D9EEE7; background:#FFFFFF; color:#37584E; }
      .chips span:nth-child(1){ background:#DDF6EE; border-color:#A9E2D2; color:#1E7C64; }
      .chips span:nth-child(2){ background:#FBF3D2; border-color:#EEDFA0; color:#C7982A; }
      .chips span:nth-child(3){ background:#E1F2FC; border-color:#B5DCF4; color:#3A8DC9; }
      .chips span:nth-child(4){ background:#FBE8EE; border-color:#F2C3D1; color:#C9617F; }
      .slip { position:absolute; right:62px; top:130px; width:320px; background:#FFFFFF; border:1px solid #D9EEE7; border-radius:22px; padding:22px 24px; box-shadow:0 22px 40px -26px rgba(28,80,64,.45); }
      .slip::before { content:""; position:absolute; left:22px; right:22px; top:0; height:5px; border-radius:0 0 6px 6px; background:repeating-linear-gradient(90deg,#2A9E80 0 14px,#F0D06A 14px 28px,#6FB7E8 28px 42px,#E79BB2 42px 56px); }
      .slip small { font-size:14px; font-weight:800; color:#648279; }
      .slip .big { font-size:48px; font-weight:800; letter-spacing:-2px; color:#1C3B33; margin-top:4px; }
      .slip .row { display:flex; justify-content:space-between; font-size:16px; color:#37584E; border-bottom:1px dashed #D9EEE7; padding:7px 0; }
      .slip .row b { color:#1C3B33; }
      .slip .row.last { border-bottom:none; border-top:2px solid #1C3B33; margin-top:4px; padding-top:10px; font-weight:800; }
      .slip .row.last b { color:#1E7C64; font-size:19px; }
    </style></head><body><div class="wrap">
      <div>
        <div class="topline"><span>시급계산소</span><span>2027 최저임금 · 주휴수당 · 4대보험</span><span>FREE TOOL</span></div>
        <div class="brand"><span class="mark"><svg width="34" height="34" viewBox="0 0 48 48"><circle cx="24" cy="24" r="14" fill="none" stroke="#FFFFFF" stroke-width="4"/><path d="M24 15.5v8.5l6 3.8" fill="none" stroke="#F8E08E" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg></span>시급<b>계산소</b></div>
        <div class="eyebrow">고용노동부 고시 제2026-60호 · 2027.1.1.~12.31. 적용</div>
        <h1 style="max-width:700px">2027 최저시급 <em>10,700원</em>,<br>내 월급은 얼마일까?</h1>
        <p class="sub">시급 · 일급 · 주휴수당 · 4대보험 공제 후 실수령액 · 월급 시급 환산</p>
      </div>
      <div class="chips"><span>최저시급 10,700원</span><span>주휴수당 자동</span><span>4대보험 공제 후 실수령</span><span>주 14~40시간 월급표</span></div>
      <div class="slip"><small>2027년 1월 · 예상 월급 명세서</small><div class="big">2,012,820원</div>
        <div class="row"><span>세전 월급 (209시간)</span><b>2,236,300원</b></div>
        <div class="row"><span>4대보험 합계</span><b>−223,480원</b></div>
        <div class="row last"><span>4대보험 공제 후</span><b>2,012,820원</b></div>
      </div>
    </div></body></html>"""
    page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
    page.set_content(html, wait_until="load")
    page.wait_for_timeout(200)
    page.screenshot(path=path)
    page.close()


# ----------------------------------------------------------------------------
# Independent Python reference model
# ----------------------------------------------------------------------------
def D(x):
    return Decimal(str(x))


def f10(x):
    return int((D(x) / 10).to_integral_value(rounding=ROUND_FLOOR)) * 10


def f1000(x):
    return int((D(x) / 1000).to_integral_value(rounding=ROUND_FLOOR)) * 1000


def rhalf(x):
    return int(x.to_integral_value(rounding=ROUND_HALF_UP))


def ref_core(wage, weekly, meal=0, apply_ins=True, emp_rate="0.009"):
    w = D(wage); wk = D(weekly)
    hol_elig = weekly >= 15
    hol_hours = (min(wk, D(40)) / 40 * 8) if hol_elig else D(0)
    hol_pay = rhalf(hol_hours * w)
    weekly_work = rhalf(w * wk)
    weekly_pay = weekly_work + hol_pay
    if weekly >= 40:
        mwh, mhh, mh = D(174), D(35), D(209)
    else:
        mwh = wk * D(365) / D(84)
        mhh = hol_hours * D(365) / D(84)
        mh = mwh + mhh
    basic = rhalf(w * mwh); hmonth = rhalf(w * mhh)
    gross = basic + hmonth
    annual = gross * 12
    eff = rhalf(D(weekly_pay) / wk) if wk > 0 else 0
    meal = min(max(0, meal), 200000, gross)
    taxable = max(0, gross - meal)
    ins = {"applied": apply_ins, "pension": 0, "health": 0, "ltc": 0, "employment": 0, "total": 0}
    if apply_ins:
        pbase = min(6590000, max(410000, f1000(taxable)))
        ins["pension"] = f10(D(pbase) * D("0.05"))
        ins["health"] = f10(taxable * D("0.03595"))
        ins["ltc"] = f10(D(ins["health"]) * D("0.139"))
        ins["employment"] = f10(taxable * D(str(emp_rate)))
        ins["total"] = ins["pension"] + ins["health"] + ins["ltc"] + ins["employment"]
    return {"holidayEligible": hol_elig, "holidayHours": float(hol_hours), "holidayPay": hol_pay, "weeklyPay": weekly_pay,
            "monthHours": float(mh), "monthlyBasic": basic, "monthlyHoliday": hmonth, "monthlyGross": gross,
            "annualGross": annual, "effectiveHourly": eff, "meal": meal, "taxable": taxable, "ins": ins,
            "netAfterInsurance": gross - ins["total"]}


def ref_wage(day_hours, work_days, **kw):
    return ref_core(kw.get("wage", 10700), day_hours * work_days, kw.get("meal", 0), kw.get("apply_ins", True), kw.get("emp_rate", "0.009"))


def ref_monthly_check(monthly, weekly):
    weekly = min(max(weekly, 1), 68)
    hol = (min(weekly, 40) / 40 * 8) if weekly >= 15 else 0
    mh = 209 if weekly >= 40 else (weekly + hol) * 365 / 84
    hourly = monthly / mh
    return {"monthHours": mh, "hourly": hourly, "pass": hourly >= 10700 - 0.5, "requiredMonthly": round(10700 * mh)}


WAGE_CASES = [
    {"dayHours": 8, "workDays": 5},
    {"dayHours": 4, "workDays": 5},
    {"dayHours": 3, "workDays": 5},
    {"dayHours": 2.8, "workDays": 5, "apply_ins": False},
    {"dayHours": 6, "workDays": 5},
    {"dayHours": 8, "workDays": 5, "meal": 200000},
    {"dayHours": 8, "workDays": 5, "emp_rate": "0.010"},
    {"dayHours": 8, "workDays": 5, "wage": 12000},
    {"dayHours": 8, "workDays": 5, "wage": 12000, "meal": 200000, "emp_rate": "0.010"},
    {"dayHours": 8, "workDays": 5, "wage": 9000},
    {"dayHours": 8, "workDays": 5, "wage": 40000},
    {"dayHours": 3, "workDays": 5, "wage": 4000},
    {"dayHours": 8, "workDays": 6, "wage": 10700},
    {"dayHours": 5, "workDays": 4, "wage": 11500, "meal": 150000},
    {"dayHours": 8, "workDays": 5, "apply_ins": False, "wage": 13000},
]

CHECK_CASES = [
    {"monthly": 2236300, "weekly": 40}, {"monthly": 2236300, "weekly": 20}, {"monthly": 2236300, "weekly": 30},
    {"monthly": 2100000, "weekly": 40}, {"monthly": 2100000, "weekly": 20}, {"monthly": 1500000, "weekly": 15},
    {"monthly": 1000000, "weekly": 40}, {"monthly": 3000000, "weekly": 45}, {"monthly": 0, "weekly": 40},
]


def main():
    started = datetime.now(KST)
    os.makedirs(PREVIEWS, exist_ok=True)
    server, base = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])

            def fetch(path):
                with urllib.request.urlopen(base + "/" + path, timeout=20) as r:
                    return r.status, r.headers.get("Content-Type", ""), r.read()

            st, ct, html_bytes = fetch("")
            html = html_bytes.decode("utf-8")
            check("static.root", "index.html HTTP 200 text/html", st == 200 and "text/html" in ct and len(html_bytes) > 20000, f"{st} {ct} {len(html_bytes)}b")
            for path, want in [("styles.css", "css"), ("app.js", "javascript"), ("config.js", "javascript"), ("robots.txt", "text/plain"), ("sitemap.xml", "xml")]:
                st, ct, body = fetch(path)
                check("static." + path, f"{path} HTTP 200 ({want})", st == 200 and want in ct, f"{st} {ct} {len(body)}b")
            check("static.nojekyll", ".nojekyll empty file", os.path.exists(os.path.join(ROOT, ".nojekyll")) and os.path.getsize(os.path.join(ROOT, ".nojekyll")) == 0)

            _, _, robots = fetch("robots.txt"); robots = robots.decode()
            check("seo.robots", "robots.txt Allow + Sitemap", "User-agent: *" in robots and "Allow: /" in robots and DEPLOY_URL + "sitemap.xml" in robots)
            _, _, sm = fetch("sitemap.xml"); smx = sm.decode()
            check("seo.sitemap", "sitemap.xml loc = deploy URL · lastmod 2026-12-21", f"<loc>{DEPLOY_URL}</loc>" in smx and "<lastmod>2026-12-21</lastmod>" in smx)

            title = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
            check("seo.title", "title: 2027 최저시급·주휴수당·4대보험 실수령액 계산기 + 10,700원", all(k in title for k in ["2027", "최저시급", "주휴수당", "4대보험", "10,700원"]), title)
            desc = re.search(r'<meta name="description" content="(.*?)"', html, re.S).group(1)
            check("seo.description", "description: 2027 최저임금 10,700원·주휴수당·4대보험 요율 포함", all(k in desc for k in ["2027", "10,700", "주휴수당", "국민연금 5%", "건강보험 3.595%", "고용보험 0.9%"]), f"{len(desc)}자")
            check("seo.canonical", "canonical = deploy URL", f'<link rel="canonical" href="{DEPLOY_URL}">' in html)
            check("seo.og", "OG title/description/url/image/type/locale ko_KR", all(x in html for x in ['property="og:title"', 'property="og:description"', f'property="og:url" content="{DEPLOY_URL}"', f'property="og:image" content="{DEPLOY_URL}previews/og.png"', 'property="og:type" content="website"', 'property="og:locale" content="ko_KR"']))
            check("seo.twitter", "twitter summary_large_image card", 'name="twitter:card" content="summary_large_image"' in html and 'name="twitter:image"' in html)
            check("seo.verify_meta", "google-site-verification meta tag", '<meta name="google-site-verification" content="mgAqCzNkf-Hafx-MFRhesnmiX5JUXHTx2pTtI01GIb0" />' in html)
            check("seo.lang", "html lang=ko + robots index,follow", '<html lang="ko">' in html and 'name="robots" content="index, follow"' in html)

            blocks = re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', html, re.S)
            lds = [json.loads(b) for b in blocks]
            faq_ld = next((x for x in lds if x.get("@type") == "FAQPage"), None)
            app_ld = next((x for x in lds if x.get("@type") == "WebApplication"), None)
            check("seo.jsonld.faq", "JSON-LD FAQPage 10문항", faq_ld is not None and len(faq_ld["mainEntity"]) == 10, f"{len(faq_ld['mainEntity']) if faq_ld else 0}")
            check("seo.jsonld.app", "JSON-LD WebApplication + 무료 offer", app_ld is not None and app_ld.get("url") == DEPLOY_URL and app_ld.get("inLanguage") == "ko")
            faq_html = html.split('id="faq"')[1].split("</section>")[0]
            vis_q = re.findall(r"<summary>(.*?)</summary>", faq_html)
            ld_q = [q["name"] for q in faq_ld["mainEntity"]] if faq_ld else []
            check("seo.faq_match", "화면 FAQ 10문항 ↔ JSON-LD 질문 완전 일치", len(vis_q) == 10 and [v.replace("&amp;", "&") for v in vis_q] == ld_q, f"{len(vis_q)} vs {len(ld_q)}")

            # ---------------- desktop ----------------
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
            tracker = ConsoleTracker(base)
            page = ctx.new_page(); tracker.attach(page, "desktop")
            page.goto(base, wait_until="load"); page.wait_for_timeout(300)

            pol = page.evaluate("() => window.HourlyWageCalc.POLICY")
            check("policy.constants", "POLICY: 기준일 2026-12-21 · 최저시급 2027 10,700 / 2026 10,320 · 월 2,236,300", pol["standardDate"] == "2026-12-21" and pol["currentMinWage"] == 10700 and pol["minWage"]["2026"] == 10320 and pol["minWageMonthly"]["2027"] == 2236300)
            ins = pol["insurance"]
            check("policy.insurance", "4대보험 요율: 국민연금 5% · 건강 3.595% · 장기요양 13.90% · 고용 0.9%/정부안 1.0% · 식대 20만원 · 연금 상한 659만/하한 41만", ins["pensionRate"] == 0.05 and ins["healthRate"] == 0.03595 and ins["ltcRatio"] == 0.139 and ins["employmentRate"] == 0.009 and ins["employmentRateProposed"] == 0.010 and ins["mealTaxFreeMax"] == 200000 and ins["pensionMaxBase"] == 6590000 and ins["pensionMinBase"] == 410000)
            check("policy.holiday", "주휴: 주 15시간 이상 · (주 소정 ÷ 40) × 8시간 최대", pol["holiday"] == {"minWeeklyHours": 15, "divisor": 40, "maxHours": 8})

            ok_cnt = 0
            for i, c in enumerate(WAGE_CASES):
                cjs = {"wage": c.get("wage", 10700), "dayHours": c["dayHours"], "workDays": c["workDays"], "meal": c.get("meal", 0), "employmentRate": c.get("emp_rate", "0.009"), "applyInsurance": c.get("apply_ins", True)}
                js = page.evaluate("(c) => { const r = window.HourlyWageCalc.calcWage(c); return {holidayEligible:r.holidayEligible, holidayHours:r.holidayHours, holidayPay:r.holidayPay, weeklyPay:r.weeklyPay, monthHours:r.monthHours, monthlyBasic:r.monthlyBasic, monthlyHoliday:r.monthlyHoliday, monthlyGross:r.monthlyGross, annualGross:r.annualGross, effectiveHourly:r.effectiveHourly, meal:r.meal, taxable:r.taxable, ins:r.insurance, netAfterInsurance:r.netAfterInsurance, belowMinWage:r.belowMinWage, minWageDiff:r.minWageDiff}; }", cjs)
                e = ref_wage(c["dayHours"], c["workDays"], **{k: v for k, v in c.items() if k not in ("dayHours", "workDays")})
                same = (js["holidayEligible"] == e["holidayEligible"] and js["holidayPay"] == e["holidayPay"] and js["weeklyPay"] == e["weeklyPay"]
                        and abs(js["monthHours"] - e["monthHours"]) < 1e-6 and js["monthlyBasic"] == e["monthlyBasic"] and js["monthlyHoliday"] == e["monthlyHoliday"]
                        and js["monthlyGross"] == e["monthlyGross"] and js["annualGross"] == e["annualGross"] and js["effectiveHourly"] == e["effectiveHourly"]
                        and js["meal"] == e["meal"] and js["taxable"] == e["taxable"] and js["netAfterInsurance"] == e["netAfterInsurance"]
                        and all(js["ins"][k] == e["ins"][k] for k in ("pension", "health", "ltc", "employment", "total")))
                ok_cnt += 1 if same else 0
                if not same:
                    check(f"engine.wage.{i}", f"calcWage case {i}", False, f"js={js} exp={e} case={c}")
            check("engine.wage_cases", f"calcWage 독립 Python 대조 {len(WAGE_CASES)}케이스", ok_cnt == len(WAGE_CASES), f"{ok_cnt}/{len(WAGE_CASES)}")

            ok_c = 0
            for i, c in enumerate(CHECK_CASES):
                cjs = {"monthly": c["monthly"], "weeklyHours": c["weekly"]}
                js = page.evaluate("(c) => { const r = window.HourlyWageCalc.calcMonthlyCheck(c); return {monthHours:r.monthHours, hourly:r.hourly, pass:r.pass, requiredMonthly:r.requiredMonthly}; }", cjs)
                e = ref_monthly_check(c["monthly"], c["weekly"])
                same = abs(js["monthHours"] - e["monthHours"]) < 1e-6 and abs(js["hourly"] - e["hourly"]) < 1e-6 and js["pass"] == e["pass"] and js["requiredMonthly"] == e["requiredMonthly"]
                ok_c += 1 if same else 0
                if not same:
                    check(f"engine.check.{i}", f"calcMonthlyCheck case {i}", False, f"js={js} exp={e}")
            check("engine.check_cases", f"calcMonthlyCheck 독립 Python 대조 {len(CHECK_CASES)}케이스", ok_c == len(CHECK_CASES), f"{ok_c}/{len(CHECK_CASES)}")

            # default DOM
            check("dom.default_total", "기본(10,700·8h·5일) → 4대보험 공제 후 실수령 2,012,820원", page.get_attribute("#slip-total", "data-won") == "2012820" and page.inner_text("#slip-total") == "2,012,820원", page.inner_text("#slip-total"))
            check("dom.default_badge", "배지: 2027 최저임금 기준 (is-good)", page.inner_text("#min-wage-badge") == "2027 최저임금 기준" and "is-good" in (page.get_attribute("#min-wage-badge", "class") or ""), page.inner_text("#min-wage-badge"))
            lines = page.inner_text("#slip-lines").replace("\n", " | ")
            check("dom.default_lines", "명세서: 기본급 1,861,800 · 주휴수당 374,500 · 세전 2,236,300 · 국민연금 111,800 · 건강 80,390 · 장기요양 11,170 · 고용 20,120 · 합계 223,480 · 실수령 2,012,820", all(t in lines for t in ["1,861,800원", "374,500원", "2,236,300원", "111,800원", "80,390원", "11,170원", "20,120원", "223,480원", "2,012,820원"]), lines[:320])
            check("dom.default_stats", "요약: 일급 85,600 · 주휴수당 85,600(8시간) · 주급 513,600 · 실질 시급 12,840 · 연봉 26,835,600", page.get_attribute("#stat-daily", "data-won") == "85600" and page.get_attribute("#stat-holiday", "data-won") == "85600" and page.get_attribute("#stat-weekly", "data-won") == "513600" and page.get_attribute("#stat-effective", "data-won") == "12840" and "26,835,600원" in page.inner_text("#stat-annual-desc") and "8시간" in page.inner_text("#stat-holiday-desc"), f"{page.inner_text('#stat-holiday-desc')} / {page.inner_text('#stat-annual-desc')}")
            check("dom.default_hint", "주 소정근로 40시간 · 주휴수당 대상 안내", "주 소정근로시간 40시간 · 주휴수당 대상" in page.inner_text("#weekly-hours-hint"), page.inner_text("#weekly-hours-hint"))
            check("dom.default_sub", "부제: 세전 2,236,300 − 4대보험 223,480 · 월 유급 209시간", all(t in page.inner_text("#slip-sub") for t in ["2,236,300원", "223,480원", "209시간"]), page.inner_text("#slip-sub"))

            # table
            rows = page.locator("#wage-table-body tr")
            check("dom.table_rows", "주 14~40시간 월급표 9행 (14,15,16,18,20,25,30,35,40)", rows.count() == 9 and page.evaluate("() => Array.from(document.querySelectorAll('#wage-table-body tr')).map(r => r.dataset.hours).join(',')") == "14,15,16,18,20,25,30,35,40", rows.count())
            r40 = page.inner_text('tr[data-hours="40"]').replace("\n", " ")
            check("dom.table_40", "40시간 행: 주휴 85,600 · 209시간 · 세전 2,236,300 · 4대보험 −223,480 · 실수령 2,012,820", all(t in r40 for t in ["85,600원", "209시간", "2,236,300원", "−223,480원", "2,012,820원"]), r40)
            r20 = page.inner_text('tr[data-hours="20"]').replace("\n", " ")
            check("dom.table_20", "20시간 행: 주휴 42,800 · 104.29시간 · 세전 1,115,857 · 4대보험 −111,470 · 실수령 1,004,387", all(t in r20 for t in ["42,800원", "104.29시간", "1,115,857원", "−111,470원", "1,004,387원"]), r20)
            r14 = page.inner_text('tr[data-hours="14"]').replace("\n", " ")
            check("dom.table_14", "14시간 행: 주휴 – · 4대보험 제외 · 세전 650,917원", "–" in r14 and "제외" in r14 and "650,917원" in r14, r14)

            # interactions
            page.fill("#day-hours", "4"); page.wait_for_timeout(120)
            check("dom.part_time_20h", "하루 4시간 × 5일 → 주 20시간 · 실수령 1,004,387원 · 주휴 42,800원 · 실질 시급 12,840원", page.get_attribute("#slip-total", "data-won") == "1004387" and page.get_attribute("#stat-holiday", "data-won") == "42800" and page.get_attribute("#stat-effective", "data-won") == "12840" and "주 소정근로시간 20시간 · 주휴수당 대상" in page.inner_text("#weekly-hours-hint"), f"{page.inner_text('#slip-total')} / {page.inner_text('#weekly-hours-hint')}")
            page.fill("#day-hours", "2.8"); page.wait_for_timeout(120)
            check("dom.below_15h", "주 14시간 → 주휴수당 미발생(0원) 안내 + 주 15시간 미만 문구", page.get_attribute("#stat-holiday", "data-won") == "0" and "주 15시간 미만" in page.inner_text("#weekly-hours-hint") and "주 15시간 미만" in page.inner_text("#stat-holiday-desc"), page.inner_text("#stat-holiday-desc"))
            page.uncheck("#insurance-apply"); page.wait_for_timeout(100)
            check("dom.no_insurance", "4대보험 공제 해제 → 공제 0 · 실수령 = 세전 650,917원", page.get_attribute("#slip-total", "data-won") == "650917" and "미적용" in page.inner_text("#slip-ins-total"), page.inner_text("#slip-total"))
            page.click("#calc-reset"); page.wait_for_timeout(120)
            check("dom.reset", "초기화 → 10,700원 · 8시간 · 5일 · 2,012,820원", page.input_value("#hourly-wage") == "10700" and page.input_value("#day-hours") == "8" and page.get_attribute("#slip-total", "data-won") == "2012820" and page.locator("#insurance-apply").is_checked())

            page.fill("#hourly-wage", "9000"); page.wait_for_timeout(120)
            check("dom.below_min", "시급 9,000원 → 최저임금 미달 −1,700원 (is-bad)", page.inner_text("#min-wage-badge") == "최저임금 미달 −1,700원" and "is-bad" in (page.get_attribute("#min-wage-badge", "class") or ""), page.inner_text("#min-wage-badge"))
            page.click('.chip[data-wage="12000"]'); page.wait_for_timeout(120)
            check("dom.chip_wage", "12,000원 칩 → 최저임금 +1,300원 (is-plus) · 세전 2,508,000원", page.input_value("#hourly-wage") == "12000" and page.inner_text("#min-wage-badge") == "최저임금 +1,300원" and "2,508,000원" in page.inner_text("#slip-gross"), f"{page.inner_text('#min-wage-badge')} / {page.inner_text('#slip-gross')}")
            page.fill("#meal-allowance", "200000"); page.select_option("#employment-rate", "0.010"); page.wait_for_timeout(150)
            check("dom.meal_1pct", "식대 20만원(비과세) + 고용보험 1.0% → 4대보험 232,980원 · 실수령 2,275,020원", page.get_attribute("#slip-total", "data-won") == "2275020" and "232,980원" in page.inner_text("#slip-lines") and "2,308,000원" in page.inner_text("#slip-lines"), f"{page.inner_text('#slip-total')} / {page.inner_text('#slip-ins-total')}")
            page.uncheck("#insurance-apply"); page.wait_for_timeout(100)
            check("dom.meal_no_insurance", "식대 20만원 + 4대보험 해제 → 실수령 = 세전 2,508,000원", page.get_attribute("#slip-total", "data-won") == "2508000", page.inner_text("#slip-total"))
            page.click("#calc-reset"); page.wait_for_timeout(120)

            # check card
            check("dom.check_default", "월급 점검 기본(2,236,300·주 40시간) → 10,700원 · 통과(is-pass)", page.get_attribute("#check-value", "data-won") == "10700" and "is-pass" in (page.get_attribute("#check-result", "class") or ""), page.inner_text("#check-value"))
            page.fill("#check-monthly", "2100000"); page.wait_for_timeout(120)
            check("dom.check_fail", "월급 2,100,000·주 40시간 → 10,048원(반올림) · 미달(is-fail) · 최소 2,236,300원 안내", "is-fail" in (page.get_attribute("#check-result", "class") or "") and "2,236,300원" in page.inner_text("#check-note"), page.inner_text("#check-note"))
            page.fill("#check-weekly-hours", "20"); page.wait_for_timeout(120)
            check("dom.check_20h_pass", "같은 월급·주 20시간 → 시급 20,137원 · 통과", "is-pass" in (page.get_attribute("#check-result", "class") or "") and page.get_attribute("#check-value", "data-won") == "20137", page.inner_text("#check-value"))
            page.click("#calc-reset"); page.wait_for_timeout(120)
            check("dom.check_reset", "초기화 → 월급 점검 2,236,300·40시간 복귀", page.input_value("#check-monthly") == "2236300" and page.input_value("#check-weekly-hours") == "40" and "is-pass" in (page.get_attribute("#check-result", "class") or ""))

            # copy / query
            page.click("#copy-result"); page.wait_for_timeout(200)
            clip = page.evaluate("() => navigator.clipboard.readText()")
            check("dom.copy_result", "결과 복사 → 시급·주휴·세전·4대보험·실수령·실질 시급 포함", all(t in clip for t in ["10,700원", "85,600원", "2,236,300원", "223,480원", "2,012,820원", "12,840원"]), clip[:140].replace("\n", " | "))
            hide_toast(page)
            page.fill("#day-hours", "6"); page.wait_for_timeout(120)
            page.click("#copy-link"); page.wait_for_timeout(200)
            link_clip = page.evaluate("() => navigator.clipboard.readText()")
            check("dom.copy_link", "링크 복사 → w=10700·dh=6·wd=5·emp=0.009·ins=1 쿼리 URL", "w=10700" in link_clip and "dh=6" in link_clip and "wd=5" in link_clip and "emp=0.009" in link_clip and "ins=1" in link_clip, link_clip[-130:])
            hide_toast(page)
            page.goto(base + "/?w=12000&dh=6&wd=4&meal=100000&emp=0.009&ins=1&cm=1800000&cwh=24", wait_until="load"); page.wait_for_timeout(250)
            e = ref_wage(6, 4, wage=12000, meal=100000)
            check("dom.query_restore", "공유 링크 복원(12,000·6h·4일·식대 10만) → 실수령 = 독립 모델", page.input_value("#hourly-wage") == "12000" and page.input_value("#day-hours") == "6" and page.input_value("#work-days") == "4" and page.input_value("#meal-allowance") == "100000" and page.get_attribute("#slip-total", "data-won") == str(e["netAfterInsurance"]), f"{page.get_attribute('#slip-total', 'data-won')} vs {e['netAfterInsurance']}")
            page.goto(base, wait_until="load"); page.wait_for_timeout(250)

            # slots default (paidKit on, coupang live on)
            check("slots.paidkit_default", "기본: AI 부수익 진단기 배너 활성 · CTA = ai-income-finder · rel noopener", page.locator("#paid-kit-card").is_visible() and page.get_attribute("#paid-kit-cta", "href") == AI_FINDER_URL and page.get_attribute("#paid-kit-cta", "rel") == "noopener")
            cfg_src = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
            cm_m = re.search(r"coupangMidBanner:\s*\{([\s\S]*?)\n  \}", cfg_src)
            cp_m = re.search(r"coupangBanner:\s*\{([\s\S]*?)\n  \}", cfg_src)
            cm_block = cm_m.group(1) if cm_m else ""
            cp_block = cp_m.group(1) if cp_m else ""
            check("config.coupang_mid_live", "config.js coupangMidBanner 라이브 활성(enabled:true) + 단축 링크(jD4fEjbPIy) + 공식 대가성 문구",
                  bool(cm_block) and "enabled: true" in cm_block and ("url: '" + LIVE_MID_URL + "'") in cm_block and ("disclosure: '" + OFFICIAL_DISCLOSURE + "'") in cm_block,
                  "coupangMidBanner → " + LIVE_MID_URL)
            check("config.coupang_bottom_live", "config.js coupangBanner 라이브 활성(enabled:true) + 단축 링크(jD4lTHXA5I) + 공식 대가성 문구",
                  bool(cp_block) and "enabled: true" in cp_block and ("url: '" + LIVE_BOTTOM_URL + "'") in cp_block and ("disclosure: '" + OFFICIAL_DISCLOSURE + "'") in cp_block,
                  "coupangBanner → " + LIVE_BOTTOM_URL)
            check("slots.coupang_live_mid", "기본(라이브): 중간 쿠팡 팁 카드 첫 로드부터 노출 · 단축 링크 · rel noopener sponsored · 공식 대가성 문구 · 11px 캡션",
                  page.get_attribute("#coupang-mid-slot", "data-slot-state") == "active" and page.locator("#coupang-mid-card").is_visible()
                  and page.get_attribute("#coupang-mid-card", "href") == LIVE_MID_URL and page.get_attribute("#coupang-mid-card", "target") == "_blank"
                  and page.get_attribute("#coupang-mid-card", "rel") == "noopener sponsored"
                  and page.inner_text("#coupang-mid-disclosure").strip() == OFFICIAL_DISCLOSURE
                  and page.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize") == "11px")
            check("slots.coupang_live_bottom", "기본(라이브): 하단 쿠팡 배너 노출 · 단축 링크 · rel noopener sponsored · 공식 대가성 문구",
                  page.get_attribute("#coupang-banner-slot", "data-slot-state") == "active" and page.locator("#coupang-banner").is_visible()
                  and page.get_attribute("#coupang-cta", "href") == LIVE_BOTTOM_URL and page.get_attribute("#coupang-cta", "rel") == "noopener sponsored"
                  and page.inner_text("#coupang-disclosure").strip() == OFFICIAL_DISCLOSURE)
            eg_m = re.search(r"ebookGuide:\s*\{([\s\S]*?)\n  \}", cfg_src)
            eg_block = eg_m.group(1) if eg_m else ""
            check("config.ebook_guide_live", "config.js ebookGuide 라이브 활성(enabled:true) + 2팀 전자책 제목·가격·링크·CTA·noopener(비스폰서)",
                  bool(eg_block) and "enabled: true" in eg_block
                  and ("title: '" + EBOOK_GUIDE_TITLE + "'") in eg_block
                  and ("price: '" + EBOOK_GUIDE_PRICE + "'") in eg_block
                  and ("url: '" + EBOOK_GUIDE_URL + "'") in eg_block
                  and ("ctaLabel: '" + EBOOK_GUIDE_CTA + "'") in eg_block
                  and "rel: 'noopener'" in eg_block and "sponsored" not in eg_block
                  and "disclosure:" not in eg_block,
                  "ebookGuide → " + EBOOK_GUIDE_URL)
            check("slots.ebook_guide_live", "기본(라이브): 2팀 전자책 가이드 카드 활성 · 제목·가격·구성칩·CTA · _blank/noopener(비스폰서) · 쿠팡 파트너스 문구 없음",
                  page.get_attribute("#ebook-guide-slot", "data-slot-state") == "active" and page.locator("#ebook-guide-card").is_visible()
                  and page.inner_text("#ebook-guide-title").strip() == EBOOK_GUIDE_TITLE
                  and page.inner_text("#ebook-guide-card .book-guide-price").strip() == EBOOK_GUIDE_PRICE
                  and len(page.locator("#ebook-guide-card .book-guide-points li").all()) == 3
                  and page.inner_text("#ebook-guide-cta").strip() == EBOOK_GUIDE_CTA
                  and page.get_attribute("#ebook-guide-cta", "href") == EBOOK_GUIDE_URL
                  and page.get_attribute("#ebook-guide-cta", "target") == "_blank"
                  and page.get_attribute("#ebook-guide-cta", "rel") == "noopener"
                  and "쿠팡 파트너스" not in page.inner_text("#ebook-guide-card"),
                  f"{page.inner_text('#ebook-guide-title').strip()} · {page.get_attribute('#ebook-guide-cta', 'href')}")
            eg_geo = page.evaluate("""() => {
                const el = document.getElementById('ebook-guide-card');
                const calc = document.getElementById('calc');
                const tbl = document.getElementById('table');
                if (!el || !calc || !tbl) return null;
                const er = el.getBoundingClientRect(), cr = calc.getBoundingClientRect(), tr = tbl.getBoundingClientRect();
                return {top: Math.round(er.top + window.scrollY), bottom: Math.round(er.bottom + window.scrollY), w: Math.round(er.width), h: Math.round(er.height),
                        calcBottom: Math.round(cr.bottom + window.scrollY), tableTop: Math.round(tr.top + window.scrollY), overflow: document.documentElement.scrollWidth};
            }""")
            check("slots.ebook_guide_position", "전자책 가이드 카드는 계산기 섹션 아래·주별 월급표(#table) 위에 분리 배치 · 가로 스크롤 0",
                  bool(eg_geo) and eg_geo["top"] >= eg_geo["calcBottom"] - 1 and eg_geo["bottom"] <= eg_geo["tableTop"]
                  and eg_geo["w"] <= 1080 and eg_geo["h"] > 120 and eg_geo["overflow"] <= 1280,
                  json.dumps(eg_geo, ensure_ascii=False))
            page.locator("#ebook-guide-slot").screenshot(path=os.path.join(PREVIEWS, "ebook_guide_card.png"))

            # ---------------- layout desktop ----------------
            def layout_checks(pg, label, expected_w):
                ov = overflow_info(pg)
                metrics[label + "_landing"] = ov
                check(f"layout.{label}.landing", f"{label} 초기 화면 가로 스크롤 0 ({expected_w}px)", ov["docScrollWidth"] <= expected_w and ov["innerWidth"] == expected_w and not ov["offenders"], f"scrollWidth={ov['docScrollWidth']} / inner={ov['innerWidth']} / 넘침={len(ov['offenders'])}")
                pg.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
                pg.wait_for_timeout(100)
                ov2 = overflow_info(pg)
                check(f"layout.{label}.faq_open", f"{label} FAQ 모두 펼침 가로 스크롤 0", ov2["docScrollWidth"] <= expected_w and not ov2["offenders"], f"scrollWidth={ov2['docScrollWidth']} / 넘침={len(ov2['offenders'])}")
                pg.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = false)")

            layout_checks(page, "desktop", 1280)
            page.evaluate("() => window.scrollTo(0, 0)"); page.wait_for_timeout(120)
            page.screenshot(path=os.path.join(PREVIEWS, "landing.png"))
            page.locator("#result-card").screenshot(path=os.path.join(PREVIEWS, "payslip.png"))
            page.locator("#table").scroll_into_view_if_needed(); page.wait_for_timeout(120)
            page.locator(".table-card").screenshot(path=os.path.join(PREVIEWS, "table.png"))
            page.evaluate("() => window.scrollTo(0, 0)"); page.wait_for_timeout(100)

            # ---------------- mobile ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            mtracker = ConsoleTracker(base)
            mp = mctx.new_page(); mtracker.attach(mp, "mobile")
            mp.goto(base, wait_until="load"); mp.wait_for_timeout(250)
            static_header(mp, True)
            layout_checks(mp, "mobile", 390)
            check("layout.mobile.default", "모바일 기본 실수령 2,012,820원", mp.get_attribute("#slip-total", "data-won") == "2012820")
            mp.screenshot(path=os.path.join(PREVIEWS, "mobile_landing.png"))
            mp.locator("#result-card").scroll_into_view_if_needed(); mp.wait_for_timeout(120)
            mp.screenshot(path=os.path.join(PREVIEWS, "mobile_payslip.png"))
            ov_after = overflow_info(mp)
            check("layout.mobile.result_overflow", "모바일 명세서·요약 후 가로 스크롤 0", ov_after["docScrollWidth"] <= 390 and not ov_after["offenders"], f"scrollWidth={ov_after['docScrollWidth']} / 넘침={len(ov_after['offenders'])}")
            btn_h = mp.locator("#calc-submit").bounding_box()["height"]
            check("layout.mobile.tap_target", "모바일 계산 버튼 높이 44px 이상", btn_h >= 44, f"{btn_h:.0f}px")
            mob_eg = mp.evaluate("""() => {
                const el = document.getElementById('ebook-guide-card');
                if (!el) return null;
                const r = el.getBoundingClientRect();
                return {w: Math.round(r.width), h: Math.round(r.height), href: document.getElementById('ebook-guide-cta').getAttribute('href'), overflow: document.documentElement.scrollWidth};
            }""")
            check("layout.mobile.ebook_guide", "모바일 390px: 전자책 가이드 카드 노출(폭 390px 이내 · 링크 유지 · 가로 스크롤 0)",
                  bool(mob_eg) and mob_eg["w"] <= 390 and mob_eg["h"] > 200
                  and mob_eg["href"] == EBOOK_GUIDE_URL and mob_eg["overflow"] <= 390,
                  json.dumps(mob_eg, ensure_ascii=False))

            # ---------------- slots mock-enabled -----------------
            mock_cfg = """window.HOURLY_WAGE_CONFIG = {
              siteName: '2027 최저시급·주휴수당·4대보험 실수령액 계산기', publisherName: '시급계산소',
              siteUrl: 'https://koreansumilim.github.io/hourly-wage-calc/',
              paidKit: { enabled: true, badge: '시급 올리는 것 말고도', title: '알바·퇴근 후 하루 1시간, 나에게 맞는 AI 부수익 루트 1분 진단', description: '6문항 1분 진단으로 확인해 보세요.', bullets: [], priceLabel: '', priceNote: '', ctaLabel: '1분 무료 진단 해보기', url: 'https://koreansumilim.github.io/ai-income-finder/', note: '무료 · 회원가입 없음', rel: 'noopener' },
              coupangMidBanner: { enabled: true, kicker: '💡 출퇴근·근무할 때 같이 챙기는 것', title: '하루 종일 서서 일한다면, 발 편한 신발 한 켤레가 급여만큼 중요해요', description: '장시간 근무·알바에 편한 쿠션 인솔과 미끄럼 방지 안전화 — 발이 편해야 일이 오래가요.', ctaLabel: '편한 신발 살펴보기', url: 'https://link.coupang.com/a/MOCKWAGE1', disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.' },
              coupangBanner: { enabled: true, badge: '쿠팡 파트너스', title: '알바·직장인 급여 관리에 도움 되는 책', description: '첫 월급부터 시작하는 가계부와 재테크 입문서', imageUrl: '', ctaLabel: '쿠팡에서 보기', url: 'https://link.coupang.com/a/MOCKWAGE2', disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.' }
            };"""
            cctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctracker = ConsoleTracker(base)
            cp = cctx.new_page(); ctracker.attach(cp, "slots")
            cp.route("**/config.js", lambda route: route.fulfill(status=200, content_type="application/javascript", body=mock_cfg))
            cp.goto(base, wait_until="load"); cp.wait_for_timeout(300)
            static_header(cp, True)
            check("slots.mock_mid_visible_first_load", "중간 쿠팡 팁 카드: 첫 로드부터 상시 노출 · 활성 상태", cp.locator("#coupang-mid-card").is_visible() and cp.get_attribute("#coupang-mid-slot", "data-slot-state") == "active")
            check("slots.mock_mid_link", "중간 카드 전체가 단축 URL 링크 · target _blank · rel noopener sponsored", cp.get_attribute("#coupang-mid-card", "href") == MOCK_MID_URL and cp.get_attribute("#coupang-mid-card", "target") == "_blank" and cp.get_attribute("#coupang-mid-card", "rel") == "noopener sponsored")
            check("slots.mock_mid_copy", "중간 카드: kicker·title·desc·CTA·쿠팡 파트너스 표기", all(t in cp.inner_text("#coupang-mid-card") for t in ["💡 출퇴근·근무할 때 같이 챙기는 것", "발 편한 신발", "편한 신발 살펴보기", "쿠팡 파트너스"]))
            mid_disc_size = cp.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize")
            mid_disc_color = cp.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).color")
            check("slots.mock_mid_disclosure", "대가성 문구 공식 원문 그대로 + 11px 회색 캡션", cp.inner_text("#coupang-mid-disclosure").strip() == OFFICIAL_DISCLOSURE and mid_disc_size == "11px", f"{mid_disc_size} {mid_disc_color}")
            form_box = cp.locator(".calc-form-card").bounding_box()
            mid_box = cp.locator("#coupang-mid-card").bounding_box()
            res_box = cp.locator("#result-card").bounding_box()
            check("slots.mock_mid_position", "중간 카드가 입력 폼 카드 바로 아래(첫 화면 동선) · 결과 카드와 겹치지 않음", mid_box and form_box and mid_box["y"] >= form_box["y"] + form_box["height"] - 1 and mid_box["y"] < 1500 and mid_box["x"] < res_box["x"], f"form bottom={form_box['y'] + form_box['height']:.0f} mid y={mid_box['y']:.0f} mid x={mid_box['x']:.0f} res x={res_box['x']:.0f}")
            check("slots.mock_bottom_link", "하단 쿠팡 배너: 활성 · 단축 URL · rel noopener sponsored · 공식 대가성 문구", cp.locator("#coupang-banner").is_visible() and cp.get_attribute("#coupang-cta", "href") == MOCK_BOTTOM_URL and cp.get_attribute("#coupang-cta", "rel") == "noopener sponsored" and cp.inner_text("#coupang-disclosure").strip() == OFFICIAL_DISCLOSURE)
            kit_box = cp.locator("#paid-kit-card").bounding_box()
            bot_box = cp.locator("#coupang-banner").bounding_box()
            check("slots.mock_stack", "결과 하단: AI 진단기 배너(위) → 쿠팡 배너(아래) 위아래 스택 · 겹침 없음", kit_box and bot_box and kit_box["y"] + kit_box["height"] <= bot_box["y"] + 1 and kit_box["y"] < bot_box["y"], f"kit y={kit_box['y']:.0f} h={kit_box['height']:.0f} / coupang y={bot_box['y']:.0f}")
            check("slots.mock_order", "순서: 중간 카드 → 결과·진단기 배너 → 하단 쿠팡 배너", mid_box["y"] < kit_box["y"] < bot_box["y"])
            ov_cp = overflow_info(cp)
            check("slots.mock_overflow", "배너 3종 활성 상태 데스크톱 가로 스크롤 0", ov_cp["docScrollWidth"] <= 1280 and not ov_cp["offenders"], f"scrollWidth={ov_cp['docScrollWidth']} / 넘침={len(ov_cp['offenders'])}")
            check("slots.mock_ebook_off", "ebookGuide 미설정 시 전자책 가이드 슬롯은 숨겨짐(slot-state=off)",
                  cp.locator("#ebook-guide-slot").is_hidden() and cp.get_attribute("#ebook-guide-slot", "data-slot-state") == "off")
            cp.locator("#coupang-mid-slot").screenshot(path=os.path.join(PREVIEWS, "coupang_mid_card.png"))
            cp.evaluate("() => window.scrollTo(0, document.body.scrollHeight)"); cp.wait_for_timeout(150)
            cp.locator(".slot-stack").screenshot(path=os.path.join(PREVIEWS, "slots_stacked.png"))

            cmctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            cmtracker = ConsoleTracker(base)
            cmp_ = cmctx.new_page(); cmtracker.attach(cmp_, "slots_mobile")
            cmp_.route("**/config.js", lambda route: route.fulfill(status=200, content_type="application/javascript", body=mock_cfg))
            cmp_.goto(base, wait_until="load"); cmp_.wait_for_timeout(250)
            static_header(cmp_, True)
            ov_cm = overflow_info(cmp_)
            check("slots.mock_mobile", "모바일: 중간 카드 첫 로드부터 노출 · 가로 스크롤 0", cmp_.locator("#coupang-mid-card").is_visible() and ov_cm["docScrollWidth"] <= 390 and not ov_cm["offenders"], f"scrollWidth={ov_cm['docScrollWidth']} / 넘침={len(ov_cm['offenders'])}")
            cmctx.close(); cctx.close()

            # ---------------- runtime ----------------
            all_console = tracker.console_errors + mtracker.console_errors + ctracker.console_errors + cmtracker.console_errors
            all_pageerr = tracker.page_errors + mtracker.page_errors + ctracker.page_errors + cmtracker.page_errors
            all_ext = tracker.external_requests + mtracker.external_requests + ctracker.external_requests + cmtracker.external_requests
            all_fail = tracker.failed_requests + mtracker.failed_requests + ctracker.failed_requests + cmtracker.failed_requests
            metrics.update({"console_errors": all_console, "page_errors": all_pageerr, "external_requests": all_ext, "failed_requests": all_fail})
            check("runtime.console", "콘솔 에러 0", len(all_console) == 0, str(all_console[:5]))
            check("runtime.pageerror", "페이지 예외 0", len(all_pageerr) == 0, str(all_pageerr[:5]))
            check("runtime.external", "외부 네트워크 요청 0", len(all_ext) == 0, str(all_ext[:5]))
            check("runtime.failed", "리소스 로드 실패 0", len(all_fail) == 0, str(all_fail[:5]))

            og_path = os.path.join(PREVIEWS, "og.png")
            make_og_image(browser, og_path)
            check("preview.og", "OG 이미지 previews/og.png 생성 (1200×630)", os.path.exists(og_path) and os.path.getsize(og_path) > 8000, f"{os.path.getsize(og_path)}b")

            mctx.close(); ctx.close(); browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()

    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    finished = datetime.now(KST)
    report = {"generated_at": finished.isoformat(), "today": TODAY, "deploy_url": DEPLOY_URL, "passed": passed, "failed": failed, "total": len(results), "metrics": metrics, "results": results}
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("\n" + "=" * 70)
    print(f"결과: {passed} / {len(results)} 통과 · 실패 {failed} · 소요 {(finished - started).total_seconds():.1f}s")
    if failed:
        print("실패 목록:")
        for r in results:
            if not r["ok"]:
                print(f" - {r['id']}: {r['name']} :: {r['detail']}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
