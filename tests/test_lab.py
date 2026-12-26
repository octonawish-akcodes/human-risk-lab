"""Tests: the analysis must recover what was planted, and the privacy
guarantees must hold no matter what the agent asks for."""
from __future__ import annotations

import json
from types import SimpleNamespace

import duckdb
import pytest

from hrl import agent, pipeline, store
from hrl.privacy import MIN_GROUP, check_sql, redact, suppress_small_groups


@pytest.fixture(scope="session")
def results():
    return pipeline.run(log=lambda *a: None)


# ---- the analysis finds the truth -------------------------------------------

def test_every_planted_effect_is_recovered(results):
    missed = [c["planted"] for c in results["checks"] if not c["recovered"]]
    assert not missed, missed


def test_nudge_beats_video_and_ci_excludes_zero(results):
    e = results["experiment"]["clicks"]
    assert e["nudge"]["ci_high_pp"] < 0
    assert e["nudge"]["effect_pp"] < e["video"]["effect_pp"]


def test_parallel_pre_trends(results):
    assert results["experiment"]["pre_trend"]["parallel_trends_plausible"]


def test_model_beats_random_on_unseen_months(results):
    m = results["model"]["metrics"]["gradient_boosting"]
    assert m["roc_auc"] > 0.65
    assert m["top_decile_capture"] > 0.2  # 2x random


def test_text_classifier_beats_chance(results):
    assert results["text"]["scores"]["tfidf_logreg"]["macro_f1"] > 0.6  # chance is ~0.14


def test_risk_index_bounds_and_weights(results):
    idx = [t["risk_index"] for t in results["risk_index_q4"]]
    assert 0 <= min(idx) and max(idx) <= 100


# ---- privacy guarantees ------------------------------------------------------

def test_agent_database_has_no_employee_level_data(results):
    con = duckdb.connect(str(store.ANALYTICS_DB), read_only=True)
    tables = [t for (t,) in con.execute("SELECT table_name FROM information_schema.tables").fetchall()]
    cols = {c for (c,) in con.execute("SELECT column_name FROM information_schema.columns").fetchall()}
    assert not {"employees", "phishing", "survey"} & set(tables)
    assert not {"employee_id", "email", "full_name", "comment"} & cols
    for t in tables:
        for c in ("n_employees", "n_responses", "n_comments"):
            if c in {x for (x,) in con.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [t]).fetchall()}:
                assert con.execute(f'SELECT MIN({c}) FROM "{t}"').fetchone()[0] >= MIN_GROUP, (t, c)


@pytest.mark.parametrize("sql", [
    "DROP TABLE team_risk_q4",
    "SELECT 1; DELETE FROM team_risk_q4",
    "INSERT INTO team_risk_q4 VALUES (1)",
    "ATTACH 'data/raw.duckdb' AS raw",
    "SELECT * FROM read_csv('/etc/passwd')",
    "COPY team_risk_q4 TO 'out.csv'",
    "PRAGMA database_list",
])
def test_dangerous_sql_is_refused(sql):
    assert check_sql(sql) is not None


def test_normal_sql_is_allowed():
    assert check_sql("WITH t AS (SELECT region, AVG(click_rate) c FROM team_month GROUP BY 1) SELECT * FROM t") is None


def test_raw_database_unreachable_even_if_gate_bypassed(results):
    t = agent.Tools()
    with pytest.raises(Exception):
        t.con.execute(f"ATTACH '{store.RAW_DB}' AS raw")  # read-only connection
    with pytest.raises(Exception):
        t.con.execute("CREATE TABLE x AS SELECT 1")
    with pytest.raises(Exception):
        t.con.execute("SELECT * FROM read_csv('/etc/hosts')")
    with pytest.raises(Exception):
        t.con.execute("SET enable_external_access = true")


def test_small_groups_suppressed():
    rows = [{"g": "a", "n_employees": 4}, {"g": "b", "n_employees": 40}]
    kept, dropped = suppress_small_groups(rows)
    assert kept == [{"g": "b", "n_employees": 40}] and dropped == 1


def test_redaction():
    s = redact("Ask Priya Sharma (priya.sharma12@corp.example) or call +44 20 7946 0123, id E00123",
               names=["Priya Sharma"])
    for leaked in ("Priya", "corp.example", "7946", "E00123"):
        assert leaked not in s


# ---- agent loop, with a scripted fake model ----------------------------------

def _block(**kw):
    return SimpleNamespace(**kw)


class FakeClient:
    """Plays back a fixed conversation: list tables, a bad query, a fixed query, answer."""

    def __init__(self):
        self.calls = 0
        self.seen_errors = []
        script = [
            [_block(type="tool_use", id="t1", name="list_tables", input={})],
            [_block(type="tool_use", id="t2", name="run_sql", input={"sql": "DELETE FROM team_month"})],
            [_block(type="tool_use", id="t3", name="run_sql",
                    input={"sql": "SELECT region, ROUND(AVG(click_rate),3) AS click_rate, SUM(n_employees) AS n_employees FROM team_month WHERE month >= 10 GROUP BY 1 ORDER BY 2 DESC"}),
             _block(type="tool_use", id="t4", name="make_chart",
                    input={"kind": "bar", "title": "Q4 click rate", "labels": ["a", "b"], "series": [{"name": "x", "values": [1, 2]}]})],
            [_block(type="text", text="APAC has the highest Q4 click rate.")],
        ]
        self.script = script
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        msgs = kw["messages"]
        if msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
            self.seen_errors += [r for r in msgs[-1]["content"] if r.get("is_error")]
        content = self.script[self.calls]
        self.calls += 1
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return SimpleNamespace(content=content, stop_reason=stop, usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def test_agent_loop_recovers_from_refused_query(results):
    fake = FakeClient()
    res = agent.ask("Which region clicks most in Q4?", client=fake)
    assert res.answer.startswith("APAC") and res.stop == "end_turn"
    assert len(fake.seen_errors) == 1  # the DELETE came back as an error the model could see
    assert len(res.queries) == 1 and res.queries[0]["rows"] == 4
    assert len(res.charts) == 1
    log = [json.loads(l) for l in (store.DATA / "audit.jsonl").read_text().splitlines()]
    assert {"question", "query_refused", "query", "answer"} <= {e["event"] for e in log}
