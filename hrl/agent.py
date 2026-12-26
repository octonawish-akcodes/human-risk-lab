"""Ask-the-data agent for leaders.

Claude answers questions like "Which region got worse this quarter and why?"
by querying analytics.duckdb. The agent's guarantees do not depend on the
prompt:
- it opens a database that only holds aggregates (no employee rows exist there)
- the connection is read-only with file access disabled (no ATTACH, no
  read_csv), its config is locked, and every query passes check_sql()
- any result row for a group under MIN_GROUP people is dropped
- every question, query and answer is written to an audit log
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

import duckdb

from .privacy import MIN_GROUP, AuditLog, check_sql, suppress_small_groups
from .store import ANALYTICS_DB, DATA

MODEL = os.environ.get("HRL_MODEL", "claude-opus-5-5")
MAX_STEPS = 15
MAX_ROWS = 200

SYSTEM = f"""You are the analytics engine for a company's Human Risk Management team: the people who run security awareness, phishing simulations and security culture programmes.

You answer questions from leaders using only the tables in the analytics database. Work like a careful analyst:
- Look at the tables before querying them. Every number in your answer must come from a query you ran.
- Phishing click rate is risky behaviour (lower is better). Report rate is protective behaviour (higher is better).
- Training arms: "control" got nothing new, "video" got an annual video, "nudge" got short lessons right after a simulated phish. Arms started in month 7. The experiment_results table holds the causal estimates with confidence intervals; prefer it over comparing raw averages when asked whether training worked.
- When you compare groups, give the size of each group and say how confident the evidence is.
- The data is aggregated and groups under {MIN_GROUP} people are hidden. Never try to identify or single out an individual, and say so if asked.
- If the data can't answer the question, say what is missing instead of guessing.
- Add a chart with make_chart when a comparison or a trend is easier to see than to read.

Write the final answer for a non-technical executive: lead with the answer in one or two sentences, then the evidence as short bullets, then one recommended action. Keep it under 200 words."""

TOOLS = [
    {"name": "list_tables", "description": "List the analytics tables with their columns and row counts.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "describe_table", "description": "Show a table's columns, types and 3 sample rows.",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string"}},
                      "required": ["table"], "additionalProperties": False}},
    {"name": "run_sql", "description": f"Run one read-only DuckDB SELECT query. Returns up to {MAX_ROWS} rows as JSON. Rows for groups under {MIN_GROUP} people are removed.",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}},
                      "required": ["sql"], "additionalProperties": False}},
    {"name": "make_chart", "description": "Attach a chart to the answer. labels are the x-axis categories; each series has one value per label.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["kind", "title", "labels", "series"],
                      "properties": {"kind": {"type": "string", "enum": ["bar", "line"]}, "title": {"type": "string"},
                                     "labels": {"type": "array", "items": {"type": "string"}},
                                     "series": {"type": "array", "items": {
                                         "type": "object", "additionalProperties": False, "required": ["name", "values"],
                                         "properties": {"name": {"type": "string"},
                                                        "values": {"type": "array", "items": {"type": "number"}}}}}}}},
]


@dataclass
class AgentResult:
    question: str
    answer: str = ""
    charts: list = field(default_factory=list)
    queries: list = field(default_factory=list)
    steps: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    stop: str = ""


class Tools:
    def __init__(self, db_path=ANALYTICS_DB, audit: AuditLog | None = None):
        # Read-only, no file system access (blocks ATTACH, read_csv, COPY), config locked.
        self.con = duckdb.connect(str(db_path), read_only=True,
                                  config={"enable_external_access": False, "lock_configuration": True})
        self.audit = audit
        self.charts: list = []
        self.queries: list = []

    def list_tables(self) -> str:
        out = []
        for (t,) in self.con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall():
            cols = [c for (c,) in self.con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position", [t]).fetchall()]
            n = self.con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            out.append({"table": t, "rows": n, "columns": cols})
        return json.dumps(out)

    def describe_table(self, table: str) -> str:
        names = {t for (t,) in self.con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        if table not in names:
            raise ValueError(f"No table named {table!r}. Tables: {sorted(names)}")
        cols = self.con.execute(f'DESCRIBE "{table}"').fetchall()
        sample = self.con.execute(f'SELECT * FROM "{table}" LIMIT 3').df().to_dict("records")
        return json.dumps({"columns": [{"name": c[0], "type": c[1]} for c in cols], "sample": sample}, default=str)

    def run_sql(self, sql: str) -> str:
        reason = check_sql(sql)
        if reason:
            if self.audit:
                self.audit.write("query_refused", sql=sql, reason=reason)
            raise ValueError(reason)
        cur = self.con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchmany(MAX_ROWS + 1)]
        truncated = len(rows) > MAX_ROWS
        rows, dropped = suppress_small_groups(rows[:MAX_ROWS])
        self.queries.append({"sql": sql, "rows": len(rows), "suppressed": dropped})
        if self.audit:
            self.audit.write("query", sql=sql, rows=len(rows), suppressed=dropped)
        return json.dumps({"rows": rows, "truncated": truncated, "suppressed_small_groups": dropped}, default=str)

    def make_chart(self, kind: str, title: str, labels: list, series: list) -> str:
        bad = [s["name"] for s in series if len(s["values"]) != len(labels)]
        if bad:
            raise ValueError(f"Series {bad} need exactly {len(labels)} values, one per label.")
        self.charts.append({"kind": kind, "title": title, "labels": labels, "series": series})
        return "Chart attached."

    def call(self, name: str, args: dict) -> str:
        fn = {"list_tables": self.list_tables, "describe_table": self.describe_table,
              "run_sql": self.run_sql, "make_chart": self.make_chart}.get(name)
        if fn is None:
            raise ValueError(f"Unknown tool {name}")
        return fn(**args)


def ask(question: str, client=None, tools: Tools | None = None, model: str = MODEL) -> AgentResult:
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    audit = AuditLog(DATA / "audit.jsonl")
    tools = tools or Tools(audit=audit)
    audit.write("question", question=question, model=model)
    res = AgentResult(question=question)
    messages = [{"role": "user", "content": question}]
    t0 = time.time()
    for step in range(1, MAX_STEPS + 1):
        resp = client.beta.messages.create(
            model=model, max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages,
            output_config={"effort": "high"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        res.steps = step
        res.input_tokens += resp.usage.input_tokens
        res.output_tokens += resp.usage.output_tokens
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "refusal":
            res.answer, res.stop = "I can't help with that request.", "refusal"
            break
        if resp.stop_reason == "pause_turn":
            continue
        calls = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not calls:
            res.answer = "\n".join(b.text for b in resp.content if b.type == "text").strip()
            res.stop = resp.stop_reason
            break
        results = []
        for c in calls:
            try:
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": tools.call(c.name, dict(c.input))})
            except Exception as e:  # the model sees the error and can fix its query
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": f"Error: {e}", "is_error": True})
        messages.append({"role": "user", "content": results})
    else:
        res.stop = "max_steps"
        res.answer = res.answer or "I ran out of steps before finishing. Try a narrower question."
    res.charts, res.queries, res.seconds = tools.charts, tools.queries, round(time.time() - t0, 1)
    audit.write("answer", question=question, answer=res.answer, queries=len(res.queries), stop=res.stop,
                input_tokens=res.input_tokens, output_tokens=res.output_tokens)
    return res
