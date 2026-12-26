"""Survey free text -> themes.

Two classifiers, scored on the same held-out comments:
- a TF-IDF + logistic regression baseline trained on 300 labelled comments
- Claude, zero-shot, with a JSON schema (only when ANTHROPIC_API_KEY or another
  Anthropic credential is available)
Comments are redacted before they are sent to the LLM.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.pipeline import make_pipeline, make_union

from .privacy import redact
from .simulate import THEMES

N_LABELLED = 300
MODEL = os.environ.get("HRL_MODEL", "claude-opus-5-5")

THEME_GUIDE = {
    "reporting_unclear": "doesn't know how or where to report suspicious emails, or what happens after",
    "workload_pressure": "deadlines and busy periods make people rush and skip checks",
    "tool_friction": "security tools (MFA, VPN, passwords, blocked apps) get in the way of work",
    "training_positive": "training was useful, short or practical",
    "training_fatigue": "training is long, repetitive or box-ticking",
    "phishing_confusion": "can't tell real emails from phishing or tests",
    "leadership_signal": "managers or leaders set a bad example or don't care about security",
}


def split(comments: pd.DataFrame, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    c = comments.sample(frac=1, random_state=seed).reset_index(drop=True)
    return c.iloc[:N_LABELLED], c.iloc[N_LABELLED:]


def train_baseline(labelled: pd.DataFrame):
    feats = make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True),
                       TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True))
    clf = make_pipeline(feats, LogisticRegression(max_iter=3000, alpha=0.2))
    return clf.fit(labelled["comment"], labelled["human_label"])


def score(y_true, y_pred) -> dict:
    return {"macro_f1": round(f1_score(y_true, y_pred, average="macro"), 3),
            "accuracy": round(float(np.mean(np.asarray(y_true) == np.asarray(y_pred))), 3),
            "per_theme": classification_report(y_true, y_pred, output_dict=True, zero_division=0)}


def classify_with_claude(texts: list[str], names: list[str], batch: int = 40) -> list[str]:
    import anthropic

    client = anthropic.Anthropic()
    guide = "\n".join(f"- {k}: {v}" for k, v in THEME_GUIDE.items())
    schema = {"type": "object", "additionalProperties": False, "required": ["labels"],
              "properties": {"labels": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["i", "theme"],
                  "properties": {"i": {"type": "integer"}, "theme": {"type": "string", "enum": THEMES}}}}}}
    out: list[str] = []
    for start in range(0, len(texts), batch):
        chunk = [redact(t, names) for t in texts[start:start + batch]]
        numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(chunk))
        resp = client.messages.create(
            model=MODEL, max_tokens=8000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            system="You label employee survey comments about workplace security. Pick the single best theme for each.",
            messages=[{"role": "user", "content": f"Themes:\n{guide}\n\nComments:\n{numbered}\n\nReturn one label per comment, using its number as i."}],
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("Claude declined to label a batch")
        data = json.loads(next(b.text for b in resp.content if b.type == "text"))
        by_i = {d["i"]: d["theme"] for d in data["labels"]}
        out.extend(by_i.get(i, "phishing_confusion") for i in range(len(chunk)))
    return out


def theme_counts(comments: pd.DataFrame, employees: pd.DataFrame, col: str = "pred_theme") -> pd.DataFrame:
    c = comments.merge(employees[["employee_id", "dept", "region"]], on="employee_id")
    g = c.groupby(["region", "dept", "month", col]).size().rename("n_comments").reset_index()
    return g.rename(columns={col: "theme"})


def theme_share_by_region(comments: pd.DataFrame, employees: pd.DataFrame, col: str = "pred_theme") -> pd.DataFrame:
    c = comments.merge(employees[["employee_id", "region"]], on="employee_id")
    t = pd.crosstab(c["region"], c[col], normalize="index").round(3)
    return t.reindex(columns=THEMES, fill_value=0)
