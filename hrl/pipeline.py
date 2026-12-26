"""End-to-end run: simulate -> store -> measure -> model -> experiment -> text -> publish."""
from __future__ import annotations

import json
import time

import pandas as pd

from . import experiment, metrics, model, store, text
from .simulate import GROUND_TRUTH, simulate

RESULTS = store.DATA / "results.json"


def run(use_llm: bool = False, log=print) -> dict:
    t0 = time.time()
    log("1/6 simulating organisation")
    tables = simulate()
    store.write_raw(tables)
    con = store.raw_con()

    log("2/6 human risk index")
    q4 = metrics.human_risk_index(metrics.team_indicators(con, (10, 11, 12)))
    q2 = metrics.human_risk_index(metrics.team_indicators(con, (4, 5, 6)))
    dept_region = (q4.groupby(["dept", "region"])
                   .apply(lambda g: pd.Series({"risk_index": (g["risk_index"] * g["n_employees"]).sum() / g["n_employees"].sum(),
                                               "n_employees": g["n_employees"].sum()}), include_groups=False)
                   .reset_index())

    log("3/6 click prediction model + SHAP")
    m = model.train_and_explain(model.build_features(con))

    log("4/6 training experiment (difference-in-differences)")
    panel = experiment.load_panel(con)
    exp = {
        "clicks": experiment.did(panel, "clicked"),
        "reports": experiment.did(panel, "reported"),
        "pre_trend": experiment.pre_trend_test(panel),
        "nudge_bootstrap_ci_pp": experiment.team_bootstrap_ci(panel, "nudge"),
        "monthly": experiment.monthly_by_arm(panel).to_dict("records"),
    }

    log("5/6 survey comment themes")
    comments = tables["survey"].dropna(subset=["comment"]).reset_index(drop=True)
    labelled, held_out = text.split(comments)
    clf = text.train_baseline(labelled)
    held_pred = clf.predict(held_out["comment"])
    text_scores = {"tfidf_logreg": text.score(held_out["true_theme"], held_pred)}
    comments["pred_theme"] = clf.predict(comments["comment"])
    if use_llm:
        names = tables["employees"]["full_name"].tolist()
        llm_pred = text.classify_with_claude(held_out["comment"].tolist(), names)
        text_scores["claude"] = text.score(held_out["true_theme"], llm_pred)
    text_scores = {k: {kk: vv for kk, vv in v.items() if kk != "per_theme"} | {
        "per_theme_f1": {t: round(v["per_theme"][t]["f1-score"], 3) for t in text.THEMES if t in v["per_theme"]}}
        for k, v in text_scores.items()}
    region_themes = text.theme_share_by_region(comments, tables["employees"])

    log("6/6 publishing aggregated, privacy-safe tables for the agent")
    team_cols = ["team_id", "dept", "region", "arm", "n_employees", "risk_index", "risk_band", "top_driver",
                 *metrics.INDICATORS]
    store.build_analytics(
        theme_counts=text.theme_counts(comments, tables["employees"]),
        extra={"team_risk_q4": q4[team_cols], "team_risk_q2": q2[team_cols],
               "experiment_results": pd.DataFrame([{"outcome": o, "arm": a, **exp[k][a]}
                                                   for k, o in (("clicks", "clicked"), ("reports", "reported"))
                                                   for a in ("video", "nudge")]),
               "click_model_drivers": m["shap_importance"]},
    )
    checks = recovery_checks(con, exp, region_themes)
    con.close()

    results = {
        "checks": checks,
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "ground_truth": GROUND_TRUTH,
        "org": {"employees": len(tables["employees"]), "teams": int(tables["employees"]["team_id"].nunique()),
                "phishing_emails": len(tables["phishing"]), "survey_responses": len(tables["survey"]),
                "comments": len(comments)},
        "risk_index_q4": q4[team_cols].to_dict("records"),
        "risk_index_q2_mean_by_arm": q2.groupby("arm")["risk_index"].mean().round(1).to_dict(),
        "risk_index_q4_mean_by_arm": q4.groupby("arm")["risk_index"].mean().round(1).to_dict(),
        "dept_region_risk": dept_region.round(1).to_dict("records"),
        "model": {"metrics": m["metrics"], "n_train": m["n_train"], "n_test": m["n_test"],
                  "shap_importance": m["shap_importance"].head(15).to_dict("records"),
                  "team_forecast": m["team_forecast"].head(10).round(3).to_dict("records")},
        "experiment": exp,
        "text": {"scores": text_scores, "n_labelled": text.N_LABELLED, "n_held_out": len(held_out),
                 "region_theme_share": region_themes.reset_index().to_dict("records")},
        "runtime_s": round(time.time() - t0, 1),
    }
    RESULTS.write_text(json.dumps(results, indent=2, default=float))
    log(f"done in {results['runtime_s']}s -> {RESULTS}")
    return results


def recovery_checks(con, exp: dict, region_themes: pd.DataFrame) -> list[dict]:
    """Did the analysis find each effect that was planted in the simulation?"""
    q = lambda sql: con.execute(sql).fetchone()
    fin = q("""SELECT AVG(clicked::INT) FILTER (WHERE month >= 10) / AVG(clicked::INT) FILTER (WHERE month BETWEEN 7 AND 9)
               FROM phishing JOIN employees USING (employee_id) WHERE dept = 'Finance'""")[0]
    oth = q("""SELECT AVG(clicked::INT) FILTER (WHERE month >= 10) / AVG(clicked::INT) FILTER (WHERE month BETWEEN 7 AND 9)
               FROM phishing JOIN employees USING (employee_id) WHERE dept <> 'Finance'""")[0]
    ex, ic = q("""SELECT AVG(clicked::INT) FILTER (WHERE level = 'Executive'), AVG(clicked::INT) FILTER (WHERE level = 'IC')
                  FROM phishing JOIN employees USING (employee_id) WHERE difficulty = 3""")
    nj, vet = q("""SELECT AVG(clicked::INT) FILTER (WHERE tenure_months_jan + month - 1 < 6),
                          AVG(clicked::INT) FILTER (WHERE tenure_months_jan + month - 1 >= 6)
                   FROM phishing JOIN employees USING (employee_id)""")
    apac, rest = q("""SELECT AVG(reported::INT) FILTER (WHERE region = 'APAC'), AVG(reported::INT) FILTER (WHERE region <> 'APAC')
                      FROM phishing JOIN employees USING (employee_id)""")
    top_apac_theme = region_themes.loc["APAC"].idxmax()
    n, v = exp["clicks"]["nudge"], exp["clicks"]["video"]
    return [
        {"planted": "Nudge lessons cut clicks", "found": f"{n['relative_change_pct']}% clicks (95% CI {n['rel_ci_low_pct']} to {n['rel_ci_high_pct']}%)",
         "recovered": bool(n["ci_high_pp"] < 0)},
        {"planted": "Annual video has ~no effect", "found": f"{v['relative_change_pct']}% (95% CI {v['rel_ci_low_pct']} to {v['rel_ci_high_pct']}%), p={v['p_value']:.2f}",
         "recovered": bool(v["ci_low_pp"] < 0 < v["ci_high_pp"])},
        {"planted": "Finance clicks more at year-end close", "found": f"Finance Q4 vs Q3: x{fin:.2f}; other depts x{oth:.2f}",
         "recovered": fin > oth * 1.25},
        {"planted": "Executives fall for hard lures", "found": f"hard-email click rate: execs {ex:.1%} vs ICs {ic:.1%}",
         "recovered": ex > ic * 1.3},
        {"planted": "New joiners click more", "found": f"<6 months tenure {nj:.1%} vs {vet:.1%}", "recovered": nj > vet * 1.2},
        {"planted": "APAC under-reports (unclear process)",
         "found": f"APAC report rate {apac:.1%} vs {rest:.1%}; top APAC comment theme: {top_apac_theme}",
         "recovered": apac < rest * 0.8 and top_apac_theme == "reporting_unclear"},
    ]
