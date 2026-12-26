"""Predict who clicks the next simulated phishing email, and explain why.

Time-based split: train on Feb-Sep, test on Oct-Dec, so the model is always
predicting a month it has never seen. Features only use information from
before the email is sent.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .simulate import INTERVENTION_MONTH

CATS = ["dept", "region", "level"]
NUMS = ["difficulty", "tenure_months", "new_joiner", "remote", "month", "prior_click_rate",
        "prior_clicks", "clicked_last_month", "prior_report_rate", "mfa_enabled_last_month",
        "dlp_alerts_prior", "nudge_post", "video_post"]
TRAIN_MONTHS = range(2, 10)
TEST_MONTHS = range(10, 13)


def build_features(con) -> pd.DataFrame:
    df = con.execute("""
        SELECT p.employee_id, p.month, p.difficulty, p.clicked::INT AS clicked, p.reported::INT AS reported,
               e.dept, e.region, e.level, e.remote::INT AS remote, e.team_id, e.arm,
               e.tenure_months_jan + p.month - 1 AS tenure_months,
               m.mfa_enabled::INT AS mfa_enabled, d.dlp_alerts
        FROM phishing p JOIN employees e USING (employee_id)
        JOIN mfa m USING (employee_id, month) JOIN dlp d USING (employee_id, month)
        ORDER BY p.employee_id, p.month
    """).df()
    g = df.groupby("employee_id", sort=False)
    df["prior_clicks"] = g["clicked"].cumsum() - df["clicked"]
    n_prior = g.cumcount()
    df["prior_click_rate"] = (df["prior_clicks"] / n_prior.replace(0, np.nan)).fillna(0)
    df["prior_report_rate"] = ((g["reported"].cumsum() - df["reported"]) / n_prior.replace(0, np.nan)).fillna(0)
    df["clicked_last_month"] = g["clicked"].shift(1).fillna(0)
    df["mfa_enabled_last_month"] = g["mfa_enabled"].shift(1).fillna(0)
    df["dlp_alerts_prior"] = g["dlp_alerts"].cumsum() - df["dlp_alerts"]
    df["new_joiner"] = (df["tenure_months"] < 6).astype(int)
    post = (df["month"] >= INTERVENTION_MONTH).astype(int)
    df["nudge_post"] = (df["arm"] == "nudge").astype(int) * post
    df["video_post"] = (df["arm"] == "video").astype(int) * post
    return df[df["month"] >= 2].reset_index(drop=True)


def _top_decile_capture(y, p) -> float:
    k = max(1, int(len(p) * 0.1))
    top = np.argsort(-p)[:k]
    return float(y[top].sum() / max(1, y.sum()))


def _scores(y, p) -> dict:
    return {"roc_auc": round(roc_auc_score(y, p), 3), "pr_auc": round(average_precision_score(y, p), 3),
            "brier": round(brier_score_loss(y, p), 4), "top_decile_capture": round(_top_decile_capture(y, p), 3),
            "base_rate": round(float(y.mean()), 4)}


def train_and_explain(feats: pd.DataFrame, seed: int = 0) -> dict:
    tr = feats[feats["month"].isin(TRAIN_MONTHS)]
    te = feats[feats["month"].isin(TEST_MONTHS)]
    X_tr, X_te = tr[CATS + NUMS], te[CATS + NUMS]
    y_tr, y_te = tr["clicked"].to_numpy(), te["clicked"].to_numpy()

    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATS),
                             ("num", StandardScaler(), NUMS)])
    logit = make_pipeline(pre, LogisticRegression(max_iter=2000)).fit(X_tr, y_tr)

    enc = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATS),
                             ("num", "passthrough", NUMS)], verbose_feature_names_out=False)
    Z_tr, Z_te = enc.fit_transform(X_tr), enc.transform(X_te)
    names = list(enc.get_feature_names_out())
    gbm = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                         l2_regularization=1.0, early_stopping=True, random_state=seed)
    gbm.fit(Z_tr, y_tr)

    p_logit = logit.predict_proba(X_te)[:, 1]
    p_gbm = gbm.predict_proba(Z_te)[:, 1]

    # SHAP on a sample of the test set
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(Z_te), size=min(3000, len(Z_te)), replace=False)
    explainer = shap.TreeExplainer(gbm)
    sv = explainer.shap_values(Z_te[idx])
    sv = sv[1] if isinstance(sv, list) else sv
    imp = (pd.DataFrame({"feature": names, "mean_abs_shap": np.abs(sv).mean(axis=0)})
           .sort_values("mean_abs_shap", ascending=False).reset_index(drop=True))
    # Direction: correlation between feature value and its SHAP value
    direction = []
    for j, n in enumerate(names):
        x = Z_te[idx][:, j].astype(float)
        direction.append(float(np.corrcoef(x, sv[:, j])[0, 1]) if x.std() > 0 else 0.0)
    imp["direction"] = imp["feature"].map(dict(zip(names, direction))).round(2)

    te = te.assign(p_click=p_gbm)
    next_month = (te[te["month"] == 12].groupby(["team_id", "dept", "region"])
                  .agg(n_employees=("employee_id", "nunique"), expected_click_rate=("p_click", "mean"),
                       actual_click_rate=("clicked", "mean"))
                  .reset_index().sort_values("expected_click_rate", ascending=False))
    return {
        "metrics": {"logistic_regression": _scores(y_te, p_logit), "gradient_boosting": _scores(y_te, p_gbm)},
        "shap_importance": imp,
        "team_forecast": next_month,
        "n_train": int(len(tr)), "n_test": int(len(te)),
    }
