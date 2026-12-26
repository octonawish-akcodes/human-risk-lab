"""Human Risk Index: a documented, weighted measurement framework.

Each indicator is turned into a z-score across teams (higher = riskier), the
weighted sum is mapped to 0-100 with the normal CDF. 50 = an average team.
"""
from __future__ import annotations

import pandas as pd
from scipy.stats import norm

from .privacy import MIN_GROUP

# indicator -> (weight, +1 if a higher value means more risk, -1 if less)
INDICATORS = {
    "click_rate": (0.30, +1),
    "report_rate": (0.20, -1),
    "median_minutes_to_report": (0.10, +1),
    "mfa_coverage": (0.15, -1),
    "dlp_alerts_per_100": (0.10, +1),
    "training_overdue_rate": (0.05, +1),
    "culture_score": (0.10, -1),
}
assert abs(sum(w for w, _ in INDICATORS.values()) - 1) < 1e-9


def team_indicators(con, months: tuple[int, ...]) -> pd.DataFrame:
    m = ",".join(map(str, months))
    df = con.execute(f"""
        WITH ph AS (
            SELECT e.team_id, e.dept, e.region, e.arm,
                   COUNT(DISTINCT e.employee_id) AS n_employees,
                   AVG(p.clicked::INT) AS click_rate,
                   AVG(p.reported::INT) AS report_rate,
                   MEDIAN(p.minutes_to_report) AS median_minutes_to_report
            FROM phishing p JOIN employees e USING (employee_id)
            WHERE p.month IN ({m}) GROUP BY ALL),
        mf AS (SELECT e.team_id, AVG(mfa_enabled::INT) AS mfa_coverage
               FROM mfa JOIN employees e USING (employee_id)
               WHERE month = {max(months)} GROUP BY 1),
        dl AS (SELECT e.team_id, SUM(dlp_alerts) * 100.0 / COUNT(DISTINCT e.employee_id) / {len(months)} AS dlp_alerts_per_100
               FROM dlp JOIN employees e USING (employee_id)
               WHERE month IN ({m}) GROUP BY 1),
        tr AS (SELECT e.team_id, AVG((t.completed_month IS NULL OR t.completed_month > {max(months)})::INT) AS training_overdue_rate
               FROM training t JOIN employees e USING (employee_id) GROUP BY 1),
        cu AS (SELECT e.dept, e.region,
                      AVG((q_know_how_to_report + q_policies_make_sense + q_safe_to_admit_mistakes + (6 - q_security_slows_me)) / 4.0) AS culture_score
               FROM survey s JOIN employees e USING (employee_id)
               WHERE s.month <= {max(months)} AND s.month >= {max(months) - 5} GROUP BY ALL)
        SELECT ph.*, mf.mfa_coverage, dl.dlp_alerts_per_100, tr.training_overdue_rate, cu.culture_score
        FROM ph JOIN mf USING (team_id) JOIN dl USING (team_id) JOIN tr USING (team_id)
        LEFT JOIN cu USING (dept, region)
    """).df()
    return df[df["n_employees"] >= MIN_GROUP].reset_index(drop=True)


def human_risk_index(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    score = 0.0
    for col, (w, sign) in INDICATORS.items():
        x = out[col].fillna(out[col].median())
        z = sign * (x - x.mean()) / (x.std(ddof=0) or 1.0)
        out[f"z_{col}"] = z
        score = score + w * z
    sd = score.std(ddof=0) or 1.0
    out["risk_index"] = (norm.cdf(score / sd) * 100).round(1)
    out["risk_band"] = pd.cut(out["risk_index"], [-1, 33, 66, 101], labels=["low", "medium", "high"]).astype(str)
    # The single indicator pushing each team's risk up the most
    zc = [f"z_{c}" for c in INDICATORS]
    weighted = out[zc] * [w for w, _ in INDICATORS.values()]
    out["top_driver"] = weighted.idxmax(axis=1).str.removeprefix("z_")
    return out.sort_values("risk_index", ascending=False).reset_index(drop=True)
