"""Did the training work? A cluster-randomised trial, analysed with
difference-in-differences and standard errors clustered by team (the unit
that was randomised)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from .simulate import INTERVENTION_MONTH


def load_panel(con) -> pd.DataFrame:
    return con.execute("""
        SELECT p.employee_id, p.month, p.clicked::INT AS clicked, p.reported::INT AS reported,
               e.team_id, e.arm, e.dept
        FROM phishing p JOIN employees e USING (employee_id)
    """).df().assign(post=lambda d: (d["month"] >= INTERVENTION_MONTH).astype(int))


def did(panel: pd.DataFrame, outcome: str = "clicked") -> dict:
    """Linear probability DiD: outcome ~ arm*post + month FE, team-clustered SEs."""
    # post is absorbed by the month fixed effects, so only arm x post terms enter.
    d = panel.assign(video_post=(panel["arm"] == "video") * panel["post"],
                     nudge_post=(panel["arm"] == "nudge") * panel["post"])
    f = f"{outcome} ~ C(arm, Treatment('control')) + video_post + nudge_post + C(month)"
    fit = smf.ols(f, data=d).fit(cov_type="cluster", cov_kwds={"groups": d["team_id"]})
    ctrl_post = panel.query("arm == 'control' and post == 1")[outcome].mean()
    out = {}
    for arm in ("video", "nudge"):
        k = f"{arm}_post"
        est, se = fit.params[k], fit.bse[k]
        lo, hi = est - 1.96 * se, est + 1.96 * se
        out[arm] = {
            "effect_pp": round(float(est) * 100, 2), "ci_low_pp": round(lo * 100, 2), "ci_high_pp": round(hi * 100, 2),
            "relative_change_pct": round(est / ctrl_post * 100, 1),
            "rel_ci_low_pct": round(lo / ctrl_post * 100, 1), "rel_ci_high_pct": round(hi / ctrl_post * 100, 1),
            "p_value": round(float(fit.pvalues[k]), 6), "mde_pp": round(2.8 * se * 100, 2),
        }
    out["control_post_rate"] = round(float(ctrl_post), 4)
    out["n_obs"] = int(fit.nobs)
    out["n_clusters"] = int(panel["team_id"].nunique())
    return out


def pre_trend_test(panel: pd.DataFrame, outcome: str = "clicked") -> dict:
    """Parallel-trends check: in the pre-period, do arms trend differently?"""
    pre = panel[panel["post"] == 0]
    fit = smf.ols(f"{outcome} ~ C(arm, Treatment('control')) * month", data=pre).fit(
        cov_type="cluster", cov_kwds={"groups": pre["team_id"]})
    names = [n for n in fit.params.index if ":month" in n]
    test = fit.wald_test(" , ".join(f"{n} = 0" for n in names), scalar=True)
    return {"p_value": float(test.pvalue), "parallel_trends_plausible": bool(test.pvalue > 0.05)}


def monthly_by_arm(panel: pd.DataFrame) -> pd.DataFrame:
    return (panel.groupby(["month", "arm"])[["clicked", "reported"]].mean()
            .reset_index().rename(columns={"clicked": "click_rate", "reported": "report_rate"}))


def team_bootstrap_ci(panel: pd.DataFrame, arm: str = "nudge", n: int = 300, seed: int = 0) -> tuple[float, float]:
    """Simple DiD by resampling teams with replacement; a check on the model CI."""
    rng = np.random.default_rng(seed)
    t = (panel.groupby(["team_id", "arm", "post"])["clicked"].mean().unstack("post").reset_index())
    t["delta"] = t[1] - t[0]
    a, c = t[t["arm"] == arm]["delta"].to_numpy(), t[t["arm"] == "control"]["delta"].to_numpy()
    est = [rng.choice(a, len(a)).mean() - rng.choice(c, len(c)).mean() for _ in range(n)]
    lo, hi = np.percentile(est, [2.5, 97.5])
    return round(lo * 100, 2), round(hi * 100, 2)
