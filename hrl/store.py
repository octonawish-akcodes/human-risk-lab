"""Two databases, on purpose.

- raw.duckdb: employee-level data. Only the pipeline reads it.
- analytics.duckdb: aggregated views only, with small groups masked. This is
  the only database the AI agent can open, read-only. Employee-level rows are
  not in the file at all, so no prompt can leak them.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .privacy import MIN_GROUP

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW_DB = DATA / "raw.duckdb"
ANALYTICS_DB = DATA / "analytics.duckdb"


def write_raw(tables: dict[str, pd.DataFrame], path: Path = RAW_DB) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    for name, df in tables.items():
        con.register("_df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _df")
        con.unregister("_df")
    con.close()


AGG_SQL = {
    # One row per team per month. Teams under MIN_GROUP people are dropped.
    "team_month": f"""
        SELECT e.team_id, e.dept, e.region, e.arm, p.month,
               COUNT(*) AS n_employees,
               AVG(p.clicked::INT) AS click_rate,
               AVG(p.reported::INT) AS report_rate,
               MEDIAN(p.minutes_to_report) AS median_minutes_to_report,
               AVG(m.mfa_enabled::INT) AS mfa_coverage,
               SUM(d.dlp_alerts) * 100.0 / COUNT(*) AS dlp_alerts_per_100
        FROM phishing p
        JOIN employees e USING (employee_id)
        JOIN mfa m USING (employee_id, month)
        JOIN dlp d USING (employee_id, month)
        GROUP BY ALL
        HAVING COUNT(*) >= {MIN_GROUP}
    """,
    "dept_region_month": f"""
        SELECT e.dept, e.region, p.month, COUNT(*) AS n_employees,
               AVG(p.clicked::INT) AS click_rate, AVG(p.reported::INT) AS report_rate
        FROM phishing p JOIN employees e USING (employee_id)
        GROUP BY ALL HAVING COUNT(*) >= {MIN_GROUP}
    """,
    "survey_scores": f"""
        SELECT e.dept, e.region, e.arm, s.month, COUNT(*) AS n_responses,
               AVG(q_know_how_to_report) AS know_how_to_report,
               AVG(q_policies_make_sense) AS policies_make_sense,
               AVG(q_safe_to_admit_mistakes) AS safe_to_admit_mistakes,
               AVG(q_security_slows_me) AS security_slows_me
        FROM survey s JOIN employees e USING (employee_id)
        GROUP BY ALL HAVING COUNT(*) >= {MIN_GROUP}
    """,
}


def build_analytics(theme_counts: pd.DataFrame | None = None, extra: dict[str, pd.DataFrame] | None = None,
                    raw: Path = RAW_DB, out: Path = ANALYTICS_DB) -> None:
    out.unlink(missing_ok=True)
    src = duckdb.connect(str(raw), read_only=True)
    frames = {name: src.execute(sql).df() for name, sql in AGG_SQL.items()}
    src.close()
    if theme_counts is not None:
        frames["comment_themes"] = theme_counts[theme_counts["n_comments"] >= MIN_GROUP]
    frames.update(extra or {})
    con = duckdb.connect(str(out))
    for name, df in frames.items():
        con.register("_df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _df")
        con.unregister("_df")
    con.close()


def raw_con() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(RAW_DB), read_only=True)
