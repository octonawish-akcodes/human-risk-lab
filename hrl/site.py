"""The project website: a static, single-page story of the analysis.
Charts are hand-built SVG so the site has no JavaScript chart dependency."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .store import DATA, ROOT

SITE = ROOT / "site"
REPO_URL = "https://github.com/"  # set to the public repo once it's pushed

INK, PAPER, HI, RED, TEAL, RULE, MUTED = "#172033", "#F3F5F8", "#FFE34D", "#E5484D", "#0E9F8E", "#D5DAE3", "#5B657A"
ARM_COLOR = {"control": "#8A93A6", "video": "#3F5BD9", "nudge": TEAL}
THEME_NAME = {"reporting_unclear": "Don't know how to report", "workload_pressure": "Deadline pressure",
              "tool_friction": "Security tools get in the way", "training_positive": "Training helped",
              "training_fatigue": "Training is a chore", "phishing_confusion": "Can't tell real from fake",
              "leadership_signal": "Leaders set a bad example"}
DRIVER = {"click_rate": "clicks", "report_rate": "low reporting", "median_minutes_to_report": "slow reporting",
          "mfa_coverage": "low MFA", "dlp_alerts_per_100": "data-loss alerts", "training_overdue_rate": "overdue training",
          "culture_score": "weak culture"}
FEATURE = {"difficulty": "How convincing the email is", "prior_click_rate": "Clicked before", "month": "Time of year",
           "dept_Engineering": "Works in Engineering", "nudge_post": "Got nudge lessons", "prior_report_rate": "Reported before",
           "dlp_alerts_prior": "Past data-loss alerts", "dept_IT": "Works in IT", "dept_Sales": "Works in Sales",
           "tenure_months": "Time at the company", "remote": "Works remotely", "mfa_enabled_last_month": "Has MFA on",
           "clicked_last_month": "Clicked last month", "prior_clicks": "Number of past clicks", "new_joiner": "New joiner"}

CSS = """
:root{--ink:#172033;--paper:#F3F5F8;--hi:#FFE34D;--red:#E5484D;--teal:#0E9F8E;--rule:#D5DAE3;--muted:#5B657A;--white:#fff;
--display:'Bricolage Grotesque',system-ui,sans-serif;--body:'Instrument Sans',system-ui,sans-serif;color-scheme:light}
*{box-sizing:border-box}html{scroll-behavior:smooth}html,body{overflow-x:hidden}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.6 var(--body);-webkit-font-smoothing:antialiased}
a{color:inherit}a:focus-visible,button:focus-visible{outline:3px solid var(--ink);outline-offset:3px;border-radius:4px}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
nav{position:sticky;top:0;z-index:10;background:color-mix(in srgb,var(--paper) 88%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--rule)}
nav .wrap{display:flex;align-items:center;gap:28px;height:60px}
.mark{font:800 19px/1 var(--display);letter-spacing:-.03em;text-decoration:none;display:flex;align-items:center;gap:9px}
.mark i{width:14px;height:14px;background:var(--hi);border:2px solid var(--ink);border-radius:3px;display:inline-block;transform:rotate(-8deg)}
nav ul{display:flex;gap:22px;list-style:none;margin:0 0 0 auto;padding:0;font-size:15px}
nav ul a{text-decoration:none;color:var(--muted)}nav ul a:hover{color:var(--ink)}
.gh{font-size:15px;font-weight:600;text-decoration:none;border:1.5px solid var(--ink);padding:6px 14px;border-radius:99px}
.gh:hover{background:var(--ink);color:var(--paper)}
@media(max-width:860px){nav ul{display:none}.gh{margin-left:auto}}

header.hero{padding:72px 0 88px}
.hero .wrap{display:grid;grid-template-columns:1.05fr .95fr;gap:56px;align-items:center}
@media(max-width:960px){.hero .wrap{grid-template-columns:1fr;gap:40px}header.hero{padding:48px 0 64px}}
h1{font:800 clamp(42px,6.2vw,78px)/.98 var(--display);letter-spacing:-.045em;margin:0 0 26px;text-wrap:balance}
.lede{font-size:20px;line-height:1.55;max-width:34em;margin:0 0 28px;color:#2C3650}
.facts{display:flex;flex-wrap:wrap;gap:10px 28px;font-size:15px;color:var(--muted);padding:0;margin:0;list-style:none}
.facts b{color:var(--ink);font-weight:650}

.mail{background:var(--white);border-radius:14px;box-shadow:0 1px 0 var(--rule),0 24px 60px -28px rgba(23,32,51,.45);overflow:hidden;position:relative;transform:rotate(1.2deg)}
.mail-bar{display:flex;gap:6px;padding:12px 16px;background:#EDF0F5;border-bottom:1px solid var(--rule)}
.mail-bar span{width:10px;height:10px;border-radius:50%;background:#C9CFDA}
.mail-head{padding:18px 22px 10px;font-size:14.5px;line-height:1.7}
.mail-head .k{color:var(--muted);display:inline-block;width:62px}
.mail-subj{font:700 21px/1.25 var(--display);letter-spacing:-.02em;padding:4px 22px 0}
.mail-body{padding:14px 22px 22px;font-size:15.5px;line-height:1.6}
.mail-body p{margin:0 0 12px}
.cta-fake{display:inline-block;background:#1F6FEB;color:#fff;font-weight:600;padding:10px 18px;border-radius:6px;border:0;font:600 15px var(--body);cursor:pointer}
.mail-actions{display:flex;gap:10px;align-items:center;padding:14px 22px;border-top:1px solid var(--rule);background:#FAFBFC;font-size:14px;color:var(--muted)}
.mail-actions button{font:600 14px var(--body);border:1.5px solid var(--ink);background:var(--white);color:var(--ink);padding:7px 12px;border-radius:8px;cursor:pointer}
.flag{transition:background .25s,box-shadow .25s;border-radius:3px}
.mail.reveal .flag{background:var(--hi);box-shadow:0 0 0 3px var(--hi);color:var(--ink)}
.flagnote{display:none;font-size:12.5px;font-weight:700;color:var(--ink);background:var(--hi);border-radius:3px;padding:0 5px;margin-left:6px;white-space:nowrap}
.mail.reveal .flagnote{display:inline}
.verdict{display:none;padding:16px 22px 20px;border-top:2px solid var(--ink);font-size:15.5px}
.verdict h3{font:750 20px/1.2 var(--display);letter-spacing:-.02em;margin:0 0 6px}
.mail.clicked .verdict.bad,.mail.reported .verdict.good{display:block}
.mail.clicked .verdict.bad{background:#FFF1F1}.mail.reported .verdict.good{background:#EAFBF7}
.again{background:none;border:0;padding:0;font:600 14px var(--body);text-decoration:underline;cursor:pointer;color:var(--ink);margin-top:6px}
.hint{font-size:14px;color:var(--muted);margin:14px 4px 0;text-align:center}

section{padding:88px 0;border-top:1px solid var(--rule)}
section.alt{background:var(--white)}
h2{font:780 clamp(32px,4.2vw,52px)/1.03 var(--display);letter-spacing:-.04em;margin:0 0 18px;max-width:16em;text-wrap:balance}
h3{font:700 21px/1.25 var(--display);letter-spacing:-.02em;margin:0 0 8px}
.prose{max-width:36em}.prose p{margin:0 0 16px}.small{font-size:14.5px;color:var(--muted)}
.split{display:grid;grid-template-columns:5fr 7fr;gap:56px;align-items:start;margin-top:36px}
@media(max-width:960px){.split{grid-template-columns:1fr;gap:28px}section{padding:64px 0}}
figure{margin:0}figcaption{font-size:14.5px;color:var(--muted);margin-top:10px;max-width:46em}
svg text{font-family:var(--body)}
.big{font:800 clamp(56px,8vw,104px)/.9 var(--display);letter-spacing:-.05em}
.stat-row{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;margin:8px 0 0}
@media(max-width:700px){.stat-row{grid-template-columns:1fr}}
.stat-row div{border-top:3px solid var(--ink);padding-top:12px}.stat-row b{font:800 34px/1.1 var(--display);letter-spacing:-.03em;display:block}
.stat-row span{font-size:15px;color:var(--muted)}
table{border-collapse:collapse;width:100%;font-size:15px}
th{font-weight:600;color:var(--muted);text-align:left;padding:8px 10px;border-bottom:2px solid var(--ink);font-size:14px}
td{padding:10px;border-bottom:1px solid var(--rule);vertical-align:top}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}.nw{white-space:nowrap}
.tick{display:inline-flex;align-items:center;gap:6px;font-weight:650;color:var(--teal)}
.tick::before{content:"";width:16px;height:16px;border-radius:50%;background:var(--teal);
-webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M3.5 8.5l3 3 6-7' stroke='black' stroke-width='2.2' fill='none'/%3E%3C/svg%3E") center/contain no-repeat;mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M3.5 8.5l3 3 6-7' stroke='black' stroke-width='2.2' fill='none'/%3E%3C/svg%3E") center/contain no-repeat}
.guard{display:grid;grid-template-columns:repeat(2,1fr);gap:0 48px;margin-top:36px}
@media(max-width:800px){.guard{grid-template-columns:1fr}}
.guard div{padding:20px 0;border-top:1px solid var(--rule)}.guard p{margin:0;color:#2C3650;font-size:16px}
.quote{font:600 22px/1.35 var(--display);letter-spacing:-.015em;margin:0 0 18px;padding-left:18px;border-left:4px solid var(--hi);max-width:24em}
.quote small{display:block;font:400 14px var(--body);color:var(--muted);margin-top:6px;letter-spacing:0}
.ask{background:var(--ink);color:var(--paper);border-radius:16px;padding:28px;font-size:16px}
.ask .q{font:650 19px/1.35 var(--display);margin:0 0 14px}
.ask .a{color:#C9D1E3;margin:0}.ask code{background:#2A3550;padding:2px 6px;border-radius:4px;font-size:14px}
footer{background:var(--ink);color:#C9D1E3;padding:56px 0;font-size:15px}
footer .wrap{display:grid;grid-template-columns:2fr 1fr 1fr;gap:40px}
@media(max-width:800px){footer .wrap{grid-template-columns:1fr}}
footer h4{font:700 16px var(--display);color:#fff;margin:0 0 10px}footer ul{list-style:none;padding:0;margin:0;line-height:2}
footer a{color:#fff}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
"""

JS = """
const mail=document.getElementById('mail');
document.getElementById('fake-link').addEventListener('click',()=>{mail.classList.remove('reported');mail.classList.add('clicked','reveal')});
document.getElementById('report').addEventListener('click',()=>{mail.classList.remove('clicked');mail.classList.add('reported','reveal')});
document.getElementById('flags').addEventListener('click',()=>mail.classList.toggle('reveal'));
document.querySelectorAll('.again').forEach(b=>b.addEventListener('click',()=>mail.classList.remove('clicked','reported','reveal')));
"""


def _esc(s) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------- SVG charts

def svg_trend(monthly: list[dict]) -> str:
    W, H, L, R, T, B = 760, 340, 48, 128, 24, 40
    months = sorted({m["month"] for m in monthly})
    val = {(m["month"], m["arm"]): m["click_rate"] * 100 for m in monthly}
    lo, hi = 4, max(val.values()) + 1.5
    x = lambda m: L + (m - 1) / (len(months) - 1) * (W - L - R)
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Monthly phishing click rate by training arm">']
    for v in range(int(lo) + 1, int(hi) + 1, 2):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{RULE}"/>'
                   f'<text x="{L - 10}" y="{y(v) + 4:.1f}" text-anchor="end" font-size="12" fill="{MUTED}">{v}%</text>')
    x7 = x(7) - (x(7) - x(6)) / 2
    out.append(f'<rect x="{x7:.1f}" y="{T}" width="{W - R - x7:.1f}" height="{H - T - B}" fill="{HI}" opacity=".22"/>'
               f'<text x="{x7 + 8:.1f}" y="{T + 16}" font-size="13" font-weight="600" fill="{INK}">Training starts</text>')
    for m in months:
        out.append(f'<text x="{x(m):.1f}" y="{H - 14}" text-anchor="middle" font-size="12" fill="{MUTED}">{"JFMAMJJASOND"[m - 1]}</text>')
    for arm in ("control", "video", "nudge"):
        pts = " ".join(f"{x(m):.1f},{y(val[(m, arm)]):.1f}" for m in months)
        w = 3.5 if arm == "nudge" else 2.2
        out.append(f'<polyline points="{pts}" fill="none" stroke="{ARM_COLOR[arm]}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')
        end = val[(months[-1], arm)]
        out.append(f'<circle cx="{x(months[-1]):.1f}" cy="{y(end):.1f}" r="4" fill="{ARM_COLOR[arm]}"/>')
    ends = sorted(((val[(months[-1], a)], a) for a in ARM_COLOR), reverse=True)
    last_y = -99
    for v, a in ends:  # direct labels, nudged apart so they never overlap
        ly = max(y(v) + 4, last_y + 17)
        last_y = ly
        name = {"control": "No new training", "video": "Annual video", "nudge": "Nudge lessons"}[a]
        out.append(f'<text x="{x(months[-1]) + 10:.1f}" y="{ly:.1f}" font-size="13" font-weight="{700 if a == "nudge" else 500}" fill="{ARM_COLOR[a]}">{name}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_forest(exp: dict) -> str:
    rows = [("Nudge lessons", "clicks", exp["clicks"]["nudge"]), ("Annual video", "clicks", exp["clicks"]["video"]),
            ("Nudge lessons", "reports", exp["reports"]["nudge"]), ("Annual video", "reports", exp["reports"]["video"])]
    W, L, R, rowh, T = 640, 190, 30, 46, 34
    H = T + rowh * len(rows) + 30
    lo = min(-60, min(r[2]["rel_ci_low_pct"] for r in rows) - 5)
    hi = max(60, max(r[2]["rel_ci_high_pct"] for r in rows) + 5)
    x = lambda v: L + (v - lo) / (hi - lo) * (W - L - R)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Effect of each training on clicks and reports, with 95% confidence intervals">']
    for v in range(-60, 61, 20):
        out.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{T - 8}" y2="{H - 28}" stroke="{RULE if v else INK}" stroke-width="{1 if v else 1.5}"/>'
                   f'<text x="{x(v):.1f}" y="{H - 10}" text-anchor="middle" font-size="12" fill="{MUTED}">{v:+d}%</text>')
    out.append(f'<text x="{x(-30):.1f}" y="{T - 16}" text-anchor="middle" font-size="12" fill="{MUTED}">fewer</text>'
               f'<text x="{x(30):.1f}" y="{T - 16}" text-anchor="middle" font-size="12" fill="{MUTED}">more</text>')
    for i, (arm, what, e) in enumerate(rows):
        cy = T + i * rowh + rowh / 2
        sig = e["ci_low_pp"] > 0 or e["ci_high_pp"] < 0
        good = (what == "clicks") == (e["effect_pp"] < 0)
        col = (TEAL if good else RED) if sig else "#8A93A6"
        out.append(f'<text x="0" y="{cy - 3:.1f}" font-size="14" font-weight="650" fill="{INK}">{arm}</text>'
                   f'<text x="0" y="{cy + 14:.1f}" font-size="13" fill="{MUTED}">effect on {what}</text>'
                   f'<line x1="{x(e["rel_ci_low_pct"]):.1f}" x2="{x(e["rel_ci_high_pct"]):.1f}" y1="{cy:.1f}" y2="{cy:.1f}" stroke="{col}" stroke-width="5" stroke-linecap="round" opacity=".45"/>'
                   f'<circle cx="{x(e["relative_change_pct"]):.1f}" cy="{cy:.1f}" r="7" fill="{col}"/>'
                   f'<text x="{x(e["relative_change_pct"]):.1f}" y="{cy - 13:.1f}" text-anchor="middle" font-size="13" font-weight="700" fill="{col}">{e["relative_change_pct"]:+.0f}%</text>')
    out.append("</svg>")
    return "".join(out)


def svg_heatmap(cells: list[dict]) -> str:
    depts = sorted({c["dept"] for c in cells})
    regions = ["Americas", "EMEA", "India", "APAC"]
    val = {(c["dept"], c["region"]): c["risk_index"] for c in cells}
    W, L, T, cw, ch = 560, 110, 30, 112, 40
    H = T + ch * len(depts) + 4
    lo, hi = min(val.values()), max(val.values())
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Human Risk Index by department and region">']
    for j, g in enumerate(regions):
        out.append(f'<text x="{L + j * cw + cw / 2}" y="{T - 10}" text-anchor="middle" font-size="13" font-weight="600" fill="{INK}">{g}</text>')
    for i, d in enumerate(depts):
        y0 = T + i * ch
        out.append(f'<text x="{L - 12}" y="{y0 + ch / 2 + 5}" text-anchor="end" font-size="14" fill="{INK}">{d}</text>')
        for j, g in enumerate(regions):
            v = val.get((d, g))
            if v is None:
                continue
            t = (v - lo) / (hi - lo)
            fill = f"color-mix(in srgb, {RED} {round(8 + t * 82)}%, white)"
            out.append(f'<rect x="{L + j * cw + 2}" y="{y0 + 2}" width="{cw - 4}" height="{ch - 4}" rx="5" style="fill:{fill}"/>'
                       f'<text x="{L + j * cw + cw / 2}" y="{y0 + ch / 2 + 5}" text-anchor="middle" font-size="14" font-weight="650" fill="{"#fff" if t > .6 else INK}">{v:.0f}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_drivers(imp: list[dict], n: int = 8) -> str:
    rows = imp[:n]
    W, L, rowh, T = 620, 230, 34, 6
    H = T + rowh * len(rows) + 6
    mx = max(r["mean_abs_shap"] for r in rows)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="What drives a click, by average SHAP impact">']
    for i, r in enumerate(rows):
        cy = T + i * rowh
        up = r["direction"] > 0
        name = FEATURE.get(r["feature"], r["feature"].replace("_", " "))
        w = r["mean_abs_shap"] / mx * (W - L - 70)
        out.append(f'<text x="{L - 12}" y="{cy + 21}" text-anchor="end" font-size="14" fill="{INK}">{_esc(name)}</text>'
                   f'<rect x="{L}" y="{cy + 7}" width="{w:.1f}" height="20" rx="4" fill="{RED if up else TEAL}"/>'
                   f'<text x="{L + w + 8:.1f}" y="{cy + 22}" font-size="13" fill="{MUTED}">{"raises" if up else "lowers"} risk</text>')
    out.append("</svg>")
    return "".join(out)


def svg_themes(shares: list[dict]) -> str:
    order = ["reporting_unclear", "workload_pressure", "tool_friction", "phishing_confusion",
             "leadership_signal", "training_fatigue", "training_positive"]
    greys = ["#2C3650", "#4A5571", "#6B7590", "#8E97AE", "#B3BACB", "#D3D8E3"]
    regions = sorted(shares, key=lambda s: -s["reporting_unclear"])
    W, L, rowh, T = 640, 92, 40, 4
    H = T + rowh * len(regions) + 4
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Share of survey comments by theme in each region">']
    for i, s in enumerate(regions):
        cy, x0 = T + i * rowh, L
        out.append(f'<text x="{L - 12}" y="{cy + 25}" text-anchor="end" font-size="14" font-weight="600" fill="{INK}">{s["region"]}</text>')
        for k, t in enumerate(order):
            w = s[t] * (W - L)
            col = HI if t == "reporting_unclear" else greys[(k - 1) % len(greys)]
            out.append(f'<rect x="{x0:.1f}" y="{cy + 6}" width="{max(0, w - 1.5):.1f}" height="26" fill="{col}"><title>{THEME_NAME[t]}: {s[t]:.0%}</title></rect>')
            if t == "reporting_unclear":
                out.append(f'<text x="{x0 + 8:.1f}" y="{cy + 24}" font-size="13" font-weight="700" fill="{INK}">{s[t]:.0%}</text>')
            x0 += w
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- page

def render_site(r: dict) -> str:
    exp, mod, txt, org = r["experiment"], r["model"], r["text"], r["org"]
    n_click, n_rep, v_click = exp["clicks"]["nudge"], exp["reports"]["nudge"], exp["clicks"]["video"]
    lr, gbm = mod["metrics"]["logistic_regression"], mod["metrics"]["gradient_boosting"]
    q4 = [m for m in exp["monthly"] if m["month"] >= 10]
    q4_click = sum(m["click_rate"] for m in q4) / len(q4)
    q4_report = sum(m["report_rate"] for m in q4) / len(q4)
    apac = next(s for s in txt["region_theme_share"] if s["region"] == "APAC")
    checks = "".join(f"<tr><td>{_esc(c['planted'])}</td><td>{_esc(c['found'].replace('_', ' '))}</td>"
                     f"<td>{'<span class=tick>Found</span>' if c['recovered'] else 'Missed'}</td></tr>" for c in r["checks"])
    teams = "".join(f"<tr><td class=nw>{t['team_id']}</td><td>{t['dept']}, {t['region']}</td><td class=n>{t['n_employees']}</td>"
                    f"<td class=n><b>{t['risk_index']:.0f}</b></td><td>{DRIVER[t['top_driver']]}</td></tr>" for t in r["risk_index_q4"][:6])
    f1 = txt["scores"]["tfidf_logreg"]["macro_f1"]
    claude = txt["scores"].get("claude")

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Human Risk Lab</title>
<meta name="description" content="Measuring, predicting and changing security behaviour in a 5,000-person organisation: a risk index, a randomised training experiment, an explainable model and a privacy-safe AI agent.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800&family=Instrument+Sans:wght@400..700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<nav><div class="wrap"><a class="mark" href="#top"><i></i>Human Risk Lab</a>
<ul><li><a href="#experiment">Experiment</a></li><li><a href="#risk">Risk map</a></li><li><a href="#predict">Prediction</a></li>
<li><a href="#voices">Voices</a></li><li><a href="#privacy">Privacy</a></li><li><a href="brief.html">Brief</a></li></ul>
<a class="gh" href="{REPO_URL}">Code on GitHub</a></div></nav>

<header class="hero" id="top"><div class="wrap">
<div>
<h1>Most breaches start with a click. Which training actually stops it?</h1>
<p class="lede">A simulated company of {org['employees']:,} people, followed for a year. Six behaviours were planted in its data, and this project builds the analysis that finds them: a risk score for every team, a randomised training experiment, a model that predicts the next click, and an AI agent leaders can question without exposing anyone.</p>
<ul class="facts"><li><b>{org['phishing_emails']:,}</b> simulated phishing emails</li><li><b>{org['teams']}</b> teams</li><li><b>{org['survey_responses']:,}</b> survey answers</li></ul>
</div>
<div>
<div class="mail" id="mail" aria-live="polite">
 <div class="mail-bar"><span></span><span></span><span></span></div>
 <div class="mail-head"><span class="k">From</span>IT Service Desk &lt;<span class="flag">support@c0rp-helpdesk.com</span>&gt;<span class="flagnote">Not our domain</span><br>
 <span class="k">To</span>you@corp.example</div>
 <div class="mail-subj"><span class="flag">Action required: your password expires today</span><span class="flagnote">Urgency</span></div>
 <div class="mail-body"><p><span class="flag">Dear user,</span><span class="flagnote">Generic greeting</span></p>
 <p>Your network password expires in 2 hours. To keep access to email and files, confirm your current password now.</p>
 <p><button class="cta-fake flag" id="fake-link" type="button">Keep my password</button><span class="flagnote">Asks for your password</span></p></div>
 <div class="mail-actions">What would you do?<button id="report" type="button">Report phishing</button><button id="flags" type="button">Show red flags</button></div>
 <div class="verdict bad"><h3>You clicked. So did {q4_click:.0%} of employees.</h3>
 That's the moment the nudge teams got a two-minute lesson: the four red flags, now highlighted. Teams who got it clicked {abs(n_click['relative_change_pct']):.0f}% less afterwards.<br><button class="again" type="button">Try again</button></div>
 <div class="verdict good"><h3>Reported. Only {q4_report:.0%} of employees do that.</h3>
 Reporting is the behaviour security teams want most: one report can protect everyone else who got the email.<br><button class="again" type="button">Try again</button></div>
</div>
<p class="hint">A simulated phishing email, like the ones in the study.</p>
</div></div></header>

<section id="experiment" class="alt"><div class="wrap">
<h2>Short lessons right after a click work. The annual video doesn't.</h2>
<div class="prose"><p>In July, every team was randomly assigned to keep doing nothing new, watch an annual training video, or get a short lesson the moment they clicked a simulated phish. Because the assignment was random, any difference afterwards was caused by the training.</p></div>
<div class="split">
<div>
<div class="big" style="color:var(--teal)">{n_click['relative_change_pct']:+.0f}%</div>
<p style="margin:8px 0 24px">clicks for nudge teams (95% confidence interval {n_click['rel_ci_low_pct']:+.0f}% to {n_click['rel_ci_high_pct']:+.0f}%), and <b>{n_rep['relative_change_pct']:+.0f}%</b> reports.</p>
<p class="small">Difference-in-differences with month fixed effects; standard errors clustered by team, the unit that was randomised ({exp['clicks']['n_clusters']} teams). Before July, the three groups trended the same way (p = {exp['pre_trend']['p_value']:.2f}), which is what makes the comparison fair. The video's interval crosses zero: if it has an effect, it is smaller than the {exp['clicks']['video']['mde_pp']} points this design could detect.</p>
</div>
<figure>{svg_trend(exp['monthly'])}<figcaption>Share of simulated phishing emails clicked each month.</figcaption></figure>
</div>
<figure style="margin-top:48px;max-width:760px">{svg_forest(exp)}<figcaption>Change after July compared with teams that got no new training. Dots are the estimate, bars the 95% confidence interval; grey means no detectable effect.</figcaption></figure>
</div></section>

<section id="risk"><div class="wrap">
<h2>One score per team, and the reason behind it.</h2>
<div class="split">
<div class="prose"><p>The Human Risk Index combines seven signals into a single 0–100 score, where 50 is an average team. The weights are written down, so anyone can challenge them: click rate 30%, report rate 20%, MFA coverage 15%, time to report 10%, data-loss alerts 10%, culture survey 10%, overdue training 5%.</p>
<p>Every team also gets its top driver, so the score says what to fix, not just who to worry about.</p>
<div class="scroll"><table><tr><th>Riskiest teams, Q4</th><th>Where</th><th class="n">People</th><th class="n">Score</th><th>Top driver</th></tr>{teams}</table></div></div>
<figure>{svg_heatmap(r['dept_region_risk'])}<figcaption>Average score by department and region in Q4, weighted by team size. APAC stands out across almost every department.</figcaption></figure>
</div></div></section>

<section id="predict" class="alt"><div class="wrap">
<h2>Predicting the next click, and saying why.</h2>
<div class="split">
<div class="prose"><p>The model was trained on February to September and tested on October to December: {mod['n_test']:,} emails it had never seen. It only uses what was known before each email was sent.</p>
<div class="stat-row"><div><b>{gbm['top_decile_capture']:.0%}</b><span>of clicks come from the 10% of people it scores highest</span></div>
<div><b>{gbm['top_decile_capture'] / 0.1:.1f}×</b><span>better than picking people at random</span></div>
<div><b>{lr['roc_auc']:.2f}</b><span>ROC AUC on unseen months</span></div></div>
<p style="margin-top:24px">A simple logistic regression did as well as gradient boosting (AUC {lr['roc_auc']:.2f} vs {gbm['roc_auc']:.2f}), so the simple one is the one to use: it's easier to explain to the people it scores. Scores are for offering help first, never for discipline.</p></div>
<figure>{svg_drivers(mod['shap_importance'])}<figcaption>What moves the prediction most, from SHAP values on the test months. Red raises the chance of a click, teal lowers it.</figcaption></figure>
</div></div></section>

<section id="voices"><div class="wrap">
<h2>APAC isn't careless. Nobody told them how to report.</h2>
<div class="split">
<div>
<p class="quote">“I honestly don't know where to send a suspicious email, is it IT or the security team?”<small>Survey comment, APAC</small></p>
<p class="quote">“Not clear what happens after I report something, nobody ever replies.”<small>Survey comment, APAC</small></p>
<div class="prose"><p class="small">{org['comments']:,} comments were sorted into seven themes by a classifier trained on 300 human-labelled examples (macro-F1 {f1:.2f} on held-out comments){f", and by Claude zero-shot (macro-F1 {claude['macro_f1']:.2f})" if claude else ""}. Names, emails and phone numbers are removed before any text reaches an AI model.</p></div>
</div>
<figure>{svg_themes(txt['region_theme_share'])}<figcaption>Share of comments in each region. Yellow: "I don't know how to report", {apac['reporting_unclear']:.0%} of APAC comments. The fix is a clearer process, not more training.</figcaption></figure>
</div></div></section>

<section class="alt"><div class="wrap">
<h2>Ask it a question in plain English.</h2>
<div class="split">
<div class="prose"><p>Leaders can ask questions directly. Claude explores the data, runs queries, draws a chart, and answers with the numbers it used, in under 200 words for a non-technical reader.</p>
<p class="small">Built as a manual agent loop on the Claude API, with four tools: list tables, describe a table, run SQL, and make a chart. Every step is logged.</p></div>
<div class="ask"><p class="q">“Which region got worse this quarter, and why?”</p>
<p class="a">Run it with <code>python -m hrl ask "…"</code>. The agent can only see team-level aggregates, so it can answer questions about groups and can't single out a person.</p></div>
</div></div></section>

<section id="privacy"><div class="wrap">
<h2>Privacy that doesn't depend on the AI behaving.</h2>
<div class="prose"><p>Prompts can be talked around, so every protection here is enforced in code and tested.</p></div>
<div class="guard">
<div><h3>No individuals in reach</h3><p>The agent opens a separate database that only holds team-level numbers. Employee rows are not in the file.</p></div>
<div><h3>No way back to the raw data</h3><p>Read-only, file access switched off in the database engine, settings locked. A test tries each escape; writing it caught a real hole.</p></div>
<div><h3>No small groups</h3><p>Any group under 10 people is dropped when tables are built, and again from every query result.</p></div>
<div><h3>No personal data to the model</h3><p>Names, emails, phone numbers and employee IDs are stripped before any text is sent.</p></div>
<div><h3>Every question on record</h3><p>Each question, query, refusal and answer is written to an audit log.</p></div>
<div><h3>An honest limit</h3><p>Subtracting one group from another can still reveal a smaller one. Adding noise (differential privacy) is the next step.</p></div>
</div></div></section>

<section class="alt"><div class="wrap">
<h2>Did the analysis find what was planted?</h2>
<div class="prose"><p>Real employee data can't tell you whether an analysis is right, because nobody knows the true answer. Simulated data can. These six effects were built into the data on purpose; every one was recovered.</p></div>
<div class="scroll" style="margin-top:28px"><table><tr><th>Planted in the data</th><th>What the analysis found</th><th></th></tr>{checks}</table></div>
</div></section>

<footer><div class="wrap">
<div><h4>Human Risk Lab</h4><p style="max-width:30em;margin:0">A portfolio project on human risk analytics. The organisation is simulated; the methods run unchanged on real data by swapping the loader.</p></div>
<div><h4>Read</h4><ul><li><a href="brief.html">One-page executive brief</a></li><li><a href="{REPO_URL}">Code and tests</a></li></ul></div>
<div><h4>Built with</h4><ul><li>Python, DuckDB, scikit-learn</li><li>statsmodels, SHAP</li><li>Claude API</li></ul></div>
</div></footer>
<script>{JS}</script></body></html>"""


def render_brief(r: dict) -> str:
    exp = r["experiment"]
    n, v, rep = exp["clicks"]["nudge"], exp["clicks"]["video"], exp["reports"]["nudge"]
    gbm = r["model"]["metrics"]["gradient_boosting"]
    top = r["risk_index_q4"][:3]
    get = lambda k: next(c for c in r["checks"] if k in c["planted"])["found"].replace("_", " ")
    css = CSS + """
.brief{max-width:720px;margin:0 auto;padding:56px 24px 80px}.brief h1{font-size:clamp(36px,5vw,54px)}
.brief h2{font-size:24px;margin:36px 0 10px;letter-spacing:-.02em}.brief p,.brief li{max-width:38em}.brief li{margin-bottom:8px}
.bl{font:650 22px/1.4 var(--display);letter-spacing:-.015em;background:linear-gradient(transparent 62%,var(--hi) 62%);display:inline}
@media print{nav{display:none}.brief{padding-top:0}}"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Human Risk Brief</title>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800&family=Instrument+Sans:wght@400..700&display=swap" rel="stylesheet">
<style>{css}</style></head><body>
<nav><div class="wrap"><a class="mark" href="index.html"><i></i>Human Risk Lab</a><a class="gh" href="index.html">Back to the project</a></div></nav>
<main class="brief">
<h1>Human Risk Brief, Q4</h1><p class="small">For the security culture leadership team. Simulated organisation of {r['org']['employees']:,} people.</p>
<h2>Bottom line</h2>
<p><span class="bl">Short lessons shown right after a simulated phish work; the annual video does not.</span></p>
<p>Nudge teams clicked {abs(n['relative_change_pct']):.0f}% less (95% CI {abs(n['rel_ci_high_pct']):.0f}–{abs(n['rel_ci_low_pct']):.0f}%) and reported {rep['relative_change_pct']:.0f}% more. The video's effect ({v['relative_change_pct']:+.0f}%) can't be told apart from zero.</p>
<h2>What changed this quarter</h2><ul>
<li><b>Finance</b> spiked during year-end close ({get('Finance')}). Comments point to deadline pressure.</li>
<li><b>APAC</b> reports half as often as other regions ({get('APAC')}). People there say they don't know how to report.</li>
<li><b>Executives</b> are most exposed to hard, CEO-fraud style lures ({get('Executives')}).</li>
<li>Highest-risk teams: {', '.join(f"{t['team_id']} ({t['risk_index']:.0f})" for t in top)}.</li></ul>
<h2>Recommendations</h2><ol>
<li><b>Replace the annual video with nudge lessons for all teams.</b> Roll out in waves and keep measuring.</li>
<li><b>Fix the APAC reporting path:</b> one report button in every mail client, and a reply to every report.</li>
<li><b>Brief Finance before year-end close,</b> and pause non-urgent simulations for them during close week.</li>
<li><b>Run targeted executive sessions</b> on payment-fraud lures.</li>
<li><b>Use the risk model to target help, not to discipline.</b> Its top 10% of scores catch {gbm['top_decile_capture'] * 100:.0f}% of clicks ({gbm['top_decile_capture'] / 0.1:.1f}× random).</li></ol>
<h2>How confident are we?</h2>
<p>The training result comes from a randomised experiment across {exp['clicks']['n_clusters']} teams with team-clustered errors, and trends before July were parallel (p = {exp['pre_trend']['p_value']:.2f}). Every group shown has at least 10 people.</p>
</main></body></html>"""


def render(results: dict | None = None) -> Path:
    r = results or json.loads((DATA / "results.json").read_text())
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(render_site(r))
    (SITE / "brief.html").write_text(render_brief(r))
    return SITE / "index.html"
