"""Responsible-AI guardrails: redaction before any LLM call, small-group
suppression, a read-only SQL gate for the agent, and an audit log."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

MIN_GROUP = 10  # never show a group smaller than this

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_EMP_ID = re.compile(r"\bE\d{5}\b")


def redact(text: str, names: list[str] | None = None) -> str:
    """Remove emails, phone numbers, employee IDs and known names."""
    if not text:
        return text
    text = _EMAIL.sub("[EMAIL]", text)
    text = _PHONE.sub("[PHONE]", text)
    text = _EMP_ID.sub("[EMPLOYEE_ID]", text)
    for name in names or []:
        if name:
            text = re.sub(rf"\b{re.escape(name)}\b", "[NAME]", text, flags=re.IGNORECASE)
    return text


_WRITE = re.compile(r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|install|load|pragma|call|set)\b", re.I)
_FILES = re.compile(r"read_(csv|parquet|json)|\b(glob|read_text|read_blob)\s*\(", re.I)


def check_sql(sql: str) -> str | None:
    """Return a reason the query is refused, or None if it is allowed.

    The agent's database is opened read-only and holds only aggregates, so this
    is defence in depth: one statement, SELECT/WITH only, no file access.
    """
    s = sql.strip().rstrip(";")
    if ";" in s:
        return "Only one statement is allowed."
    if not re.match(r"^\s*(select|with)\b", s, re.I):
        return "Only SELECT queries are allowed."
    if _WRITE.search(s):
        return "Write or system statements are not allowed."
    if _FILES.search(s):
        return "Reading files is not allowed."
    return None


def suppress_small_groups(rows: list[dict], count_cols=("n_employees", "n_responses", "n_comments")) -> tuple[list[dict], int]:
    """Drop any result row whose group-size column is under MIN_GROUP."""
    kept, dropped = [], 0
    for r in rows:
        small = any(c in r and r[c] is not None and r[c] < MIN_GROUP for c in count_cols)
        dropped += small
        if not small:
            kept.append(r)
    return kept, dropped


class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields) -> None:
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
        with self.path.open("a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
