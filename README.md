# Human Risk Lab

Most security incidents start with a person: a click, a reused password, a file sent to the wrong place. This project shows the work a human risk analytics team needs to do about that. It measures which behaviours create risk, predicts where they will show up next, tests which training actually changes them, and lets leaders ask questions in plain English through a Claude agent that cannot leak personal data.

```
python -m hrl run        # simulate -> measure -> model -> experiment -> NLP -> dashboard   (~3 s)
python -m hrl ask "Which region got worse this quarter, and why?"
```

![Project site](docs/dashboard.png)

The project site (`site/index.html`, static, deployable anywhere) tells the story: an interactive phishing email in the hero, then the experiment, risk map, prediction model, survey voices and privacy guarantees, all with hand-built SVG charts.

## Why synthetic data, and why that's a strength

Real employee security data is confidential, and it can't tell you whether your analysis is right, because nobody knows the true answer. So the lab simulates a 5,000-person company (313 teams, 8 departments, 4 regions, 12 months, 60,000 phishing simulations, 12,000 survey responses, 3,500 free-text comments) and **plants six effects in it on purpose**. Every method is then checked against them:

| Planted in the simulation | What the analysis found | |
|---|---|---|
| Just-in-time nudge lessons cut clicks | −38% clicks (95% CI −48% to −29%) | ✓ |
| The annual training video does almost nothing | −6% (95% CI −18% to +5%), p = 0.26 | ✓ |
| Finance clicks more during year-end close | Finance Q4 vs Q3 ×1.81; other departments ×1.24 | ✓ |
| Executives fall for hard, CEO-fraud style lures | 28% vs 17% for individual contributors | ✓ |
| New joiners click more | 16% vs 11% | ✓ |
| APAC under-reports because the process is unclear | 11% vs 22% report rate; APAC's top comment theme is "reporting unclear" | ✓ |

The same code runs on real data by replacing `simulate.py` with a loader.

## What's inside

**1. Human Risk Index** (`metrics.py`): a documented framework that combines 7 indicators into one 0–100 score per team: click rate 30%, report rate 20%, MFA coverage 15%, time to report 10%, DLP alerts 10%, culture survey 10%, overdue training 5%. Each team also gets its *top driver*, so the score says what to fix.

**2. Did the training work?** (`experiment.py`): teams were randomly assigned to control, an annual video, or nudge lessons. The analysis is difference-in-differences with month fixed effects and standard errors clustered by team, the unit that was randomised. It includes:
- a parallel pre-trends test (p = 0.90)
- a team-bootstrap check on the confidence interval
- the minimum detectable effect, so a non-significant result is read correctly

Result: nudges cut clicks by 38% and raised reporting by 47%. The video's effect cannot be told apart from zero.

**3. Who clicks next?** (`model.py`): predicts the next simulated phishing click from information available before the email is sent. It trains on Feb–Sep and tests on Oct–Dec, 15,000 emails the model never saw.

| Model | ROC AUC | Clicks caught by top 10% of scores |
|---|---|---|
| Logistic regression | 0.70 | 24.8% (2.5× random) |
| Gradient boosting + SHAP | 0.69 | 24.2% |

The simple model is as good as the complex one, so it's the one to ship, because it's easier to explain to the people it scores. SHAP shows what drives clicks: email difficulty, past clicking, department, and whether the person got nudge training.

**4. What employees say** (`text.py`): sorts 3,500 survey comments into 7 themes.
- **Baseline:** TF-IDF + logistic regression, trained on 300 labelled comments (6% of those labels are deliberately wrong, as real human labels are). Macro-F1 is 0.90 on held-out comments.
- **Claude:** `python -m hrl run --llm` scores Claude zero-shot on the same held-out set, using a strict JSON schema.

Names, emails, phone numbers and employee IDs are removed before any text reaches an LLM.

**5. Ask-the-data agent** (`agent.py`): Claude with four tools (`list_tables`, `describe_table`, `run_sql`, `make_chart`) answers leadership questions, with charts and the numbers behind them. It is written as a manual agent loop, so every step can be logged and audited. It uses `claude-opus-5-5` with server-side refusal fallback; set `HRL_MODEL` to change the model.

**6. Executive brief** (`site/brief.html`): a one-page, printable summary with the bottom line, what changed, five recommendations and how confident we are.

## Responsible AI: guarantees that don't depend on the prompt

| Guarantee | How it's enforced |
|---|---|
| The agent can't see individuals | It opens `analytics.duckdb`, which only holds aggregates. Employee rows are not in the file. |
| The agent can't reach the raw data | The connection is read-only, file access is switched off in the engine (no `ATTACH`, no `read_csv`, no `COPY`), and the configuration is locked. A test tries each of these. |
| No small groups | Groups under 10 people are dropped when the tables are built *and* again from every query result. |
| No personal data to the LLM | `redact()` runs on all text before any API call. |
| Accountability | Every question, query, refusal and answer goes to `data/audit.jsonl`. |

Known limitation: someone could subtract one large group from another to infer a smaller one (a differencing attack). Adding noise to published numbers (differential privacy) is the next step.

## Tests

`pytest` runs 19 tests: every planted effect is found, the experiment's confidence interval excludes zero, the model beats random on unseen months, the agent database holds no personal columns, seven kinds of dangerous SQL are refused, the raw database is unreachable even if the SQL check were bypassed, redaction works, and the full agent loop runs against a scripted fake model, including recovering from a refused query.

Writing these tests caught a real bug: a read-only DuckDB connection can still `ATTACH` another database file. The fix turns off file access in the engine and locks the configuration.

## Run it

```
make setup && make run && make test && make open
export ANTHROPIC_API_KEY=...      # only for `ask` and `run --llm`
```

Stack: Python, DuckDB, pandas, scikit-learn, SHAP, statsmodels, the Anthropic SDK and Chart.js. The dashboard is static HTML and can be hosted anywhere.
