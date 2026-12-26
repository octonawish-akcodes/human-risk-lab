"""Render results.json into a static dashboard (site/index.html) and a
one-page executive brief (site/brief.html). No server needed; deployable as-is."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .store import DATA, ROOT

SITE = ROOT / "site"
CHART_JS = "https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#16181d;--muted:#5d6470;--line:#e4e4e0;--accent:#2f5bea;
--good:#1f8a4c;--bad:#c2410c;--c1:#8a8f98;--c2:#d97706;--c3:#2f5bea;--heat0:#eef3ff;--heat1:#c2410c}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111316;--card:#191c21;--ink:#eceef1;
--muted:#9aa1ab;--line:#2a2f36;--accent:#7c9cff;--good:#4ade80;--bad:#fb923c;--c1:#7d838c;--c2:#fbbf24;--c3:#7c9cff;--heat0:#1d2533;--heat1:#fb923c}}
*{box-sizing:border-box}html,body{overflow-x:hidden}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 Inter,system-ui,-apple-system,sans-serif}
main{max-width:1120px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:28px;margin:0 0 4px;letter-spacing:-.02em}h2{font-size:18px;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 20px}.note{color:var(--muted);font-size:13px;margin:6px 0 0}
.banner{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);padding:10px 14px;border-radius:8px;margin:0 0 24px;font-size:14px}
.grid{display:grid;gap:16px}.kpis{grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));margin-bottom:16px}
.two{grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;min-width:0}
.kpi .v{font-size:28px;font-weight:650;letter-spacing:-.02em}.kpi .l{color:var(--muted);font-size:13px}
.good{color:var(--good)}.bad{color:var(--bad)}
table{width:100%;border-collapse:collapse;font-size:13.5px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}.heat td.n{font-weight:600}
.ci{position:relative;height:18px;background:transparent;border-left:1px dashed var(--muted)}
.bar{position:absolute;top:7px;height:4px;background:var(--accent);border-radius:2px}
.dot{position:absolute;top:3px;width:12px;height:12px;border-radius:50%;background:var(--accent);margin-left:-6px}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
.ok{color:var(--good)}.nw{white-space:nowrap}canvas{max-width:100%}
a{color:var(--accent)}ul{padding-left:18px}
"""


DRIVER = {"click_rate": "clicks", "report_rate": "low reporting", "median_minutes_to_report": "slow reporting",
          "mfa_coverage": "low MFA", "dlp_alerts_per_100": "data-loss alerts", "training_overdue_rate": "overdue training",
          "culture_score": "weak culture"}


def _pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def _heat(v, lo, hi):
    t = 0 if hi == lo else (v - lo) / (hi - lo)
    return f"background:color-mix(in srgb,var(--heat1) {round(t * 70)}%,var(--heat0))"


def _ci_row(label, e, lo_all, hi_all):
    span = hi_all - lo_all
    pos = lambda x: (x - lo_all) / span * 100
    zero = pos(0)
    pv = "p&lt;0.001" if e["p_value"] < 0.001 else f"p={e['p_value']:.2f}"
    return (f"<tr><td>{label}</td><td class=n>{e['relative_change_pct']:+.1f}%</td>"
            f"<td class=n>{e['rel_ci_low_pct']:+.1f}% to {e['rel_ci_high_pct']:+.1f}%</td>"
            f"<td style='width:38%'><div class=ci style='border-left:none'>"
            f"<div style='position:absolute;left:{zero}%;top:0;bottom:0;border-left:1px dashed var(--muted)'></div>"
            f"<div class=bar style='left:{pos(e['rel_ci_low_pct'])}%;width:{pos(e['rel_ci_high_pct']) - pos(e['rel_ci_low_pct'])}%'></div>"
            f"<div class=dot style='left:{pos(e['relative_change_pct'])}%'></div></div></td>"
            f"<td class=n>{pv}</td></tr>")


def render(results: dict | None = None) -> Path:
    r = results or json.loads((DATA / "results.json").read_text())
    SITE.mkdir(exist_ok=True)
    exp, mod, txt = r["experiment"], r["model"], r["text"]
    monthly = exp["monthly"]
    months = sorted({m["month"] for m in monthly})
    by_arm = {a: [next(x["click_rate"] for x in monthly if x["month"] == m and x["arm"] == a) for m in months]
              for a in ("control", "video", "nudge")}
    q4_click = sum(by_arm[a][-3:][i] for a in by_arm for i in range(3)) / 9
    gbm = mod["metrics"]["gradient_boosting"]
    lr = mod["metrics"]["logistic_regression"]
    teams = r["risk_index_q4"]
    nudge = exp["clicks"]["nudge"]
    apac_c = next(c for c in r["checks"] if "APAC" in c["planted"])["found"]
    apac_rep = " vs ".join(f"{float(x.strip('%')):.0f}%" for x in apac_c.split("report rate ")[1].split(";")[0].split(" vs "))

    # dept x region heatmap
    depts = sorted({d["dept"] for d in r["dept_region_risk"]})
    regions = sorted({d["region"] for d in r["dept_region_risk"]})
    cell = {(d["dept"], d["region"]): d["risk_index"] for d in r["dept_region_risk"]}
    vals = list(cell.values())
    heat = "".join(
        f"<tr><td>{d}</td>" + "".join(
            f"<td class=n style='{_heat(cell[(d, g)], min(vals), max(vals))}'>{cell[(d, g)]:.0f}</td>" if (d, g) in cell else "<td class=n>–</td>"
            for g in regions) + "</tr>" for d in depts)

    lo_all = min(e["rel_ci_low_pct"] for k in ("clicks", "reports") for e in (exp[k]["video"], exp[k]["nudge"])) - 5
    hi_all = max(e["rel_ci_high_pct"] for k in ("clicks", "reports") for e in (exp[k]["video"], exp[k]["nudge"])) + 5
    ci_rows = "".join(_ci_row(f"{arm.title()} → {lab}", exp[k][arm], lo_all, hi_all)
                      for k, lab in (("clicks", "clicks"), ("reports", "reports")) for arm in ("video", "nudge"))

    top_teams = "".join(
        f"<tr><td class=nw>{t['team_id']}</td><td>{t['dept']}</td><td>{t['region']}</td>"
        f"<td class=n>{t['n_employees']}</td><td class=n><b>{t['risk_index']:.0f}</b></td>"
        f"<td class=n>{_pct(t['click_rate'])}</td><td>{DRIVER[t['top_driver']]}</td></tr>"
        for t in teams[:10])

    shap_rows = mod["shap_importance"][:10]
    checks = "".join(f"<tr><td>{c['planted']}</td><td>{html.escape(c['found'])}</td>"
                     f"<td>{'<span class=ok>✓ found</span>' if c['recovered'] else '<span class=bad>✗ missed</span>'}</td></tr>"
                     for c in r["checks"])
    themes = [k for k in txt["region_theme_share"][0] if k != "region"]
    tscores = txt["scores"]
    trows = "".join(f"<tr><td>{'TF-IDF + logistic regression' if k == 'tfidf_logreg' else 'Claude (zero-shot, redacted input)'}</td>"
                    f"<td class=n>{v['macro_f1']:.2f}</td><td class=n>{_pct(v['accuracy'])}</td></tr>" for k, v in tscores.items())

    charts = {
        "trend": {"type": "line", "data": {"labels": [f"M{m}" for m in months], "datasets": [
            {"label": a, "data": [round(v * 100, 2) for v in by_arm[a]]} for a in ("control", "video", "nudge")]}},
        "shap": {"type": "bar", "data": {"labels": [s["feature"].replace("_", " ") for s in shap_rows],
                                          "datasets": [{"label": "mean |SHAP|", "data": [round(s["mean_abs_shap"], 4) for s in shap_rows]}]},
                 "options": {"indexAxis": "y"}},
        "themes": {"type": "bar", "data": {"labels": [x["region"] for x in txt["region_theme_share"]], "datasets": [
            {"label": t.replace("_", " "), "data": [round(x[t] * 100, 1) for x in txt["region_theme_share"]]} for t in themes]},
                   "options": {"scales": {"x": {"stacked": True}, "y": {"stacked": True, "max": 100}}}},
    }

    page = f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Human Risk Lab</title><style>{CSS}</style></head><body><main>
<h1>Human Risk Lab</h1>
<p class=sub>Measuring, predicting and changing security behaviour across a {r['org']['employees']:,}-person organisation · {r['org']['teams']} teams · 12 months</p>
<div class=banner><b>Synthetic data, planted effects.</b> The organisation is simulated, and six behaviours were built into it on purpose.
The last section checks that every method here finds them. <a href="brief.html">Read the one-page executive brief →</a></div>

<div class="grid kpis">
 <div class="card kpi"><div class=l>Phishing click rate, Q4</div><div class=v>{_pct(q4_click)}</div><div class=note>{r['org']['phishing_emails']:,} simulated emails in the year</div></div>
 <div class="card kpi"><div class=l>Nudge training effect on clicks</div><div class="v good">{nudge['relative_change_pct']:+.0f}%</div><div class=note>95% CI {nudge['rel_ci_low_pct']:+.0f}% to {nudge['rel_ci_high_pct']:+.0f}%</div></div>
 <div class="card kpi"><div class=l>Clicks caught by top 10% risk scores</div><div class=v>{_pct(gbm['top_decile_capture'], 0)}</div><div class=note>{gbm['top_decile_capture'] / 0.1:.1f}x better than random targeting</div></div>
 <div class="card kpi"><div class=l>APAC report rate vs rest</div><div class="v bad">{apac_rep}</div><div class=note>Top APAC comment theme: unclear reporting process</div></div>
</div>

<div class="grid two">
 <div class=card><h2>Did the training work?</h2><p class=note>Teams were randomly assigned to three arms in July. Difference-in-differences, standard errors clustered by team ({exp['clicks']['n_clusters']} clusters). Pre-period trends parallel: p={exp['pre_trend']['p_value']:.2f}.</p>
  <div class=scroll><table><tr><th>Arm → outcome</th><th class=n>Change</th><th class=n>95% CI</th><th></th><th class=n>p</th></tr>{ci_rows}</table></div>
  <p class=note>The annual video's interval crosses zero: no detectable effect (smallest effect this design could detect: {exp['clicks']['video']['mde_pp']} pp).
  Team-bootstrap check on the nudge effect: {exp['nudge_bootstrap_ci_pp'][0]} to {exp['nudge_bootstrap_ci_pp'][1]} pp.</p></div>
 <div class=card><h2>Click rate by training arm</h2><p class=note>Percent of simulated phishing emails clicked each month. Training started in month 7.</p><canvas id=trend height=210></canvas></div>
</div>

<div class="grid two" style="margin-top:16px">
 <div class=card><h2>Human Risk Index, Q4</h2><p class=note>0–100, 50 = average team. Weighted from 7 indicators: click rate 30%, report rate 20%, MFA coverage 15%, time to report 10%, DLP alerts 10%, culture survey 10%, overdue training 5%.</p>
  <div class=scroll><table class=heat><tr><th>Dept</th>{''.join(f'<th class=n>{g}</th>' for g in regions)}</tr>{heat}</table></div></div>
 <div class=card><h2>Riskiest teams</h2><p class=note>The indicator that pushes each team's score up the most is its top driver.</p>
  <div class=scroll><table><tr><th>Team</th><th>Dept</th><th>Region</th><th class=n>n</th><th class=n>Index</th><th class=n>Click</th><th>Top driver</th></tr>{top_teams}</table></div></div>
</div>

<div class="grid two" style="margin-top:16px">
 <div class=card><h2>Predicting the next click</h2><p class=note>Trained on Feb–Sep, tested on Oct–Dec ({mod['n_test']:,} emails it never saw). Features use only what was known before each email was sent.</p>
  <table><tr><th>Model</th><th class=n>ROC AUC</th><th class=n>PR AUC</th><th class=n>Top-10% capture</th><th class=n>Brier</th></tr>
  <tr><td>Logistic regression</td><td class=n>{lr['roc_auc']}</td><td class=n>{lr['pr_auc']}</td><td class=n>{_pct(lr['top_decile_capture'])}</td><td class=n>{lr['brier']}</td></tr>
  <tr><td>Gradient boosting</td><td class=n>{gbm['roc_auc']}</td><td class=n>{gbm['pr_auc']}</td><td class=n>{_pct(gbm['top_decile_capture'])}</td><td class=n>{gbm['brier']}</td></tr></table>
  <p class=note>Base click rate {_pct(gbm['base_rate'])}. The simpler model is as good here, so it is the one to ship: easier to explain to the people it scores.</p></div>
 <div class=card><h2>Why people click (SHAP)</h2><p class=note>Average impact of each feature on the gradient-boosting prediction.</p><canvas id=shap height=230></canvas></div>
</div>

<div class="grid two" style="margin-top:16px">
 <div class=card><h2>What employees say</h2><p class=note>{r['org']['comments']:,} survey comments sorted into 7 themes. Share of comments per region.</p><canvas id=themes height=230></canvas></div>
 <div class=card><h2>How well the theme labels hold up</h2><p class=note>Scored on {txt['n_held_out']:,} held-out comments. The baseline learned from {txt['n_labelled']} human-labelled comments (6% of those labels disagree with the truth, as real labels do).</p>
  <table><tr><th>Classifier</th><th class=n>Macro F1</th><th class=n>Accuracy</th></tr>{trows}</table>
  <p class=note>Names, emails, phone numbers and employee IDs are removed before any comment is sent to an LLM.</p></div>
</div>

<div class=card style="margin-top:16px"><h2>Did the analysis find what was planted?</h2>
 <div class=scroll><table><tr><th>Planted in the simulation</th><th>What the analysis found</th><th></th></tr>{checks}</table></div></div>

<div class=card style="margin-top:16px"><h2>Responsible AI by design</h2><ul>
 <li>The AI agent opens a separate database that holds only aggregates. Employee-level rows are not in it, so no prompt can leak them.</li>
 <li>That database is opened read-only with file access switched off at the engine level (it cannot attach the raw database or read files), and every query is also checked: one SELECT, no writes.</li>
 <li>No result for a group under 10 people is ever shown, in the tables, the dashboard or the agent's answers.</li>
 <li>Every question, query and answer is written to an audit log.</li>
 <li>Risk scores describe teams, not individuals; they are for targeting help, not for discipline.</li></ul></div>
<p class=note>Generated {r['generated']} · pipeline runtime {r['runtime_s']}s</p>
</main>
<script src="{CHART_JS}"></script>
<script>
const css=getComputedStyle(document.documentElement),c=v=>css.getPropertyValue(v).trim();
Chart.defaults.color=c('--muted');Chart.defaults.borderColor=c('--line');Chart.defaults.font.family='Inter,system-ui,sans-serif';
const pal=[c('--c1'),c('--c2'),c('--c3'),'#0f766e','#9333ea','#db2777','#65a30d'];
const cfg={json.dumps(charts)};
for(const [id,conf] of Object.entries(cfg)){{conf.data.datasets.forEach((d,i)=>{{const col=id==='shap'?c('--c3'):pal[i%pal.length];d.backgroundColor=col;d.borderColor=col;d.tension=.25}});
conf.options=Object.assign({{responsive:true,plugins:{{legend:{{display:id!=='shap'}}}}}},conf.options||{{}});new Chart(document.getElementById(id),conf)}}
</script></body></html>"""
    (SITE / "index.html").write_text(page)
    (SITE / "brief.html").write_text(brief(r))
    return SITE / "index.html"


def brief(r: dict) -> str:
    exp = r["experiment"]
    n, v, rep = exp["clicks"]["nudge"], exp["clicks"]["video"], exp["reports"]["nudge"]
    gbm = r["model"]["metrics"]["gradient_boosting"]
    top = r["risk_index_q4"][:3]
    apac = next(c for c in r["checks"] if "APAC" in c["planted"])["found"].replace("_", " ")
    fin = next(c for c in r["checks"] if "Finance" in c["planted"])["found"]
    exe = next(c for c in r["checks"] if "Executives" in c["planted"])["found"]
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Human Risk Brief</title><style>{CSS} main{{max-width:760px}} h2{{margin-top:22px}} @media print{{body{{background:#fff}} .banner{{display:none}}}}</style></head><body><main>
<h1>Human Risk Brief · Q4</h1><p class=sub>For the Security Culture leadership team · synthetic organisation of {r['org']['employees']:,} people</p>
<div class=banner>Built from simulated data. <a href="index.html">Back to the dashboard</a></div>
<h2>Bottom line</h2>
<p><b>Short lessons shown right after a simulated phish work; the annual video does not.</b> Nudge teams clicked {abs(n['relative_change_pct']):.0f}% less
(95% CI {abs(n['rel_ci_high_pct']):.0f}–{abs(n['rel_ci_low_pct']):.0f}%) and reported {rep['relative_change_pct']:.0f}% more. The video's effect ({v['relative_change_pct']:+.0f}%) is indistinguishable from zero.</p>
<h2>What changed this quarter</h2><ul>
<li><b>Finance</b> spiked during year-end close ({fin}). Comments point to deadline pressure.</li>
<li><b>APAC</b> reports half as often as other regions ({apac}). People there say they don't know how to report.</li>
<li><b>Executives</b> are the most exposed to hard, CEO-fraud style lures ({exe}).</li>
<li>Highest-risk teams: {', '.join(f"{t['team_id']} ({t['risk_index']:.0f})" for t in top)}.</li></ul>
<h2>Recommendations</h2><ol>
<li><b>Replace the annual video with nudge lessons for all teams.</b> Same evidence standard: roll out in waves and keep measuring.</li>
<li><b>Fix the APAC reporting path</b>: one report button in every mail client, and a reply to every report.</li>
<li><b>Brief Finance before year-end close</b> and pause non-urgent simulations for them during close week.</li>
<li><b>Run targeted executive sessions</b> on payment-fraud lures.</li>
<li><b>Use the risk model to target help, not to discipline.</b> Its top 10% of scores catch {gbm['top_decile_capture'] * 100:.0f}% of clicks ({gbm['top_decile_capture'] / 0.1:.1f}x random).</li></ol>
<h2>How confident are we?</h2>
<p>The training result comes from a randomised experiment across {exp['clicks']['n_clusters']} teams with team-clustered errors, and pre-period trends were parallel
(p={exp['pre_trend']['p_value']:.2f}). Every group shown has at least 10 people.</p>
</main></body></html>"""
