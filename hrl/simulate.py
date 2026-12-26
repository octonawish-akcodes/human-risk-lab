"""Simulate a 5,000-person organisation's security behaviour for one year.

The data is synthetic, but the effects in it are planted on purpose (see
GROUND_TRUTH). That lets every model and test in this repo check that it
recovers the truth, which real data can never tell you.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEED = 7
N_EMPLOYEES = 5000
MONTHS = list(range(1, 13))  # Jan..Dec 2026
INTERVENTION_MONTH = 7  # training arms start in July

DEPTS = {  # dept -> (share of headcount, click log-odds effect)
    "Sales": (0.20, 0.55),
    "Marketing": (0.10, 0.35),
    "Finance": (0.12, 0.10),
    "HR": (0.06, 0.25),
    "Operations": (0.17, 0.20),
    "Engineering": (0.22, -0.45),
    "IT": (0.07, -0.70),
    "Legal": (0.06, -0.10),
}
REGIONS = {"EMEA": 0.32, "Americas": 0.30, "APAC": 0.18, "India": 0.20}
ARMS = ["control", "video", "nudge"]

# Planted effects, in log-odds of clicking a simulated phishing email.
GROUND_TRUTH = {
    "nudge_effect": -0.50,  # just-in-time micro-lessons work
    "video_effect": -0.05,  # annual video does almost nothing
    "finance_q4_effect": 0.60,  # year-end close workload, Oct-Dec
    "exec_hard_email_effect": 0.70,  # execs fall for hard (CEO-fraud) lures
    "new_joiner_effect": 0.45,  # tenure < 6 months
    "apac_report_effect": -0.80,  # APAC reports less (unclear process)
}

THEMES = [
    "reporting_unclear",
    "workload_pressure",
    "tool_friction",
    "training_positive",
    "training_fatigue",
    "phishing_confusion",
    "leadership_signal",
]

_COMMENTS = {
    "reporting_unclear": [
        "Last time I reported an email I got no answer so I stopped bothering",
        "who do we even tell when an email looks off? the training never said",
        "I forwarded a weird email to my manager, not sure that was right",
        "I honestly don't know where to send a suspicious email, is it IT or the security team?",
        "the report button isnt in my mail client so I just delete things",
        "Not clear what happens after I report something, nobody ever replies",
        "We were never told how to report phishing in our office",
        "Is there a hotline? I couldn't find the reporting process on the intranet",
        "reporting process is confusing, three different pages say three different things",
    ],
    "workload_pressure": [
        "Year end is chaos, I open invoices from anyone just to get them paid",
        "I would check links more if I wasn't answering 200 emails a day",
        "Speed is what gets measured in my team, not caution",
        "When we're closing the quarter I click through emails fast, no time to check every link",
        "Too many deadlines, security checks feel like one more thing",
        "During busy season I just approve things to keep up",
        "honestly with my workload I skim emails, I know that's bad",
        "Targets come first here, nobody gets praised for slowing down",
    ],
    "tool_friction": [
        "I lose 20 minutes a day to MFA and VPN problems",
        "the security software blocks tools we need so people find workarounds",
        "Every new rule makes my email slower, it's exhausting",
        "MFA prompts every hour are driving me mad",
        "The VPN drops constantly so people use personal devices",
        "Password rules are so strict everyone writes them down",
        "the file sharing tool is blocked so we use WhatsApp instead",
        "Security tools slow my laptop down so much",
    ],
    "training_positive": [
        "The quick tip after I clicked the test email made me finally get it",
        "I actually enjoyed this year's security lessons",
        "short training, real examples, more of this please",
        "The short tips right after a test email were actually helpful",
        "I liked the two-minute lessons, much better than the long course",
        "Training this year was practical and I learned to check sender domains",
        "Good examples in the training, I spotted a real phish last week",
    ],
    "training_fatigue": [
        "Another mandatory module about phishing, I skipped through it",
        "The course was way too long for what it taught",
        "I can't face another hour of security training slides",
        "The annual video is 45 minutes of things I already know",
        "Same training every year, I just click next",
        "Too many mandatory courses, I don't remember any of them",
        "training feels like a box ticking exercise",
    ],
    "phishing_confusion": [
        "The fake emails are so realistic I don't trust any email now",
        "I reported a real supplier email as phishing, how was I meant to know",
        "Honestly can't spot the difference between a test and a real invoice",
        "Real vendor emails look exactly like the fake ones, I can't tell the difference",
        "Some internal HR emails look like phishing, very confusing",
        "I can't tell which invoices are real anymore",
        "The test emails are tricky, I'm not sure what I'm supposed to look for",
    ],
    "leadership_signal": [
        "Our VP shares passwords in the team chat",
        "Managers tell us to just get it done and ignore the warnings",
        "Nobody senior has ever mentioned security in a meeting",
        "My manager forwards random links so I assume it's fine",
        "Leadership never talks about security, so it doesn't feel important",
        "Our director asked us to skip MFA setup to save time",
        "When senior people ignore the rules, why would we follow them",
    ],
}
_POS_THEMES = {"training_positive"}
_FIRST = ["priya", "rahul", "anna", "tom", "li", "carlos", "fatima", "james", "mei", "olu"]
_LAST = ["sharma", "kumar", "smith", "nguyen", "garcia", "khan", "brown", "tan", "okafor", "lee"]


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def simulate(n_employees: int = N_EMPLOYEES, seed: int = SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dept_names = list(DEPTS)
    dept = rng.choice(dept_names, size=n_employees, p=[DEPTS[d][0] for d in dept_names])
    region = rng.choice(list(REGIONS), size=n_employees, p=list(REGIONS.values()))
    level = rng.choice(["IC", "Manager", "Executive"], size=n_employees, p=[0.82, 0.15, 0.03])
    tenure0 = np.round(rng.exponential(36, n_employees)).astype(int)  # months, at Jan
    remote = rng.random(n_employees) < 0.35
    latent = rng.normal(0, 0.8, n_employees)  # individual propensity, unobserved

    first = rng.choice(_FIRST, n_employees)
    last = rng.choice(_LAST, n_employees)
    emp = pd.DataFrame({
        "employee_id": [f"E{i:05d}" for i in range(n_employees)],
        "full_name": [f"{f.title()} {l.title()}" for f, l in zip(first, last)],
        "email": [f"{f}.{l}{i}@corp.example" for i, (f, l) in enumerate(zip(first, last))],
        "dept": dept, "region": region, "level": level,
        "tenure_months_jan": tenure0, "remote": remote,
    })

    # Teams: ~12-20 people sharing dept + region. Teams are the randomisation unit.
    team = np.empty(n_employees, dtype=object)
    for (d, r), idx in emp.groupby(["dept", "region"]).groups.items():
        idx = rng.permutation(np.asarray(idx))
        n_teams = max(1, round(len(idx) / 16))
        for k, chunk in enumerate(np.array_split(idx, n_teams)):
            team[chunk] = f"{d[:3].upper()}-{r[:3].upper()}-{k + 1:02d}"
    emp["team_id"] = team

    # Cluster-randomise teams to arms, stratified by department.
    teams = emp[["team_id", "dept"]].drop_duplicates()
    arm_of = {}
    for _, g in teams.groupby("dept"):
        ids = rng.permutation(g["team_id"].to_numpy())
        for j, t in enumerate(ids):
            arm_of[t] = ARMS[j % 3]
    emp["arm"] = emp["team_id"].map(arm_of)

    gt = GROUND_TRUTH
    dept_eff = emp["dept"].map({d: v[1] for d, v in DEPTS.items()}).to_numpy()
    is_exec = (emp["level"] == "Executive").to_numpy()
    is_fin = (emp["dept"] == "Finance").to_numpy()
    is_apac = (emp["region"] == "APAC").to_numpy()
    arm_eff = emp["arm"].map({"control": 0.0, "video": gt["video_effect"], "nudge": gt["nudge_effect"]}).to_numpy()

    phish_rows, mfa_rows, dlp_rows = [], [], []
    mfa_on = rng.random(n_employees) < np.where(emp["dept"].isin(["IT", "Engineering"]), 0.7, 0.35)
    for m in MONTHS:
        tenure = emp["tenure_months_jan"].to_numpy() + (m - 1)
        difficulty = rng.choice([1, 2, 3], size=n_employees, p=[0.3, 0.45, 0.25])
        post = m >= INTERVENTION_MONTH
        logit = (
            -2.4 + dept_eff + latent
            + 0.55 * (difficulty - 2)
            + gt["exec_hard_email_effect"] * (is_exec & (difficulty == 3))
            + gt["new_joiner_effect"] * (tenure < 6)
            + gt["finance_q4_effect"] * (is_fin & (m >= 10))
            + 0.15 * remote
            + (arm_eff if post else 0.0)
            + rng.normal(0, 0.15)  # month-level shock shared by all
        )
        clicked = rng.random(n_employees) < _sigmoid(logit)
        trained = (emp["arm"] != "control").to_numpy() & post
        rep_logit = (-1.3 + gt["apac_report_effect"] * is_apac - 0.4 * latent
                     + 0.5 * (trained & (emp["arm"] == "nudge").to_numpy()) - 1.2 * clicked)
        reported = rng.random(n_employees) < _sigmoid(rep_logit)
        minutes = np.where(reported, np.round(rng.lognormal(3.0 - 0.3 * trained, 0.9)), np.nan)
        phish_rows.append(pd.DataFrame({
            "employee_id": emp["employee_id"], "month": m, "difficulty": difficulty,
            "clicked": clicked, "reported": reported, "minutes_to_report": minutes,
        }))

        mfa_on = mfa_on | (rng.random(n_employees) < (0.04 + 0.03 * trained))
        mfa_rows.append(pd.DataFrame({"employee_id": emp["employee_id"], "month": m, "mfa_enabled": mfa_on}))

        lam = np.exp(-3.2 + 0.5 * latent + 0.4 * (emp["dept"].isin(["Sales", "Marketing"])).to_numpy())
        dlp_rows.append(pd.DataFrame({"employee_id": emp["employee_id"], "month": m,
                                      "dlp_alerts": rng.poisson(lam)}))

    phishing = pd.concat(phish_rows, ignore_index=True)
    mfa = pd.concat(mfa_rows, ignore_index=True)
    dlp = pd.concat(dlp_rows, ignore_index=True)

    # Annual training completion: month completed, or NaN if overdue at year end.
    p_done = np.where(emp["arm"] == "control", 0.78, 0.9)
    done = rng.random(n_employees) < p_done
    training = pd.DataFrame({
        "employee_id": emp["employee_id"],
        "completed_month": np.where(done, rng.integers(1, 13, n_employees), np.nan),
    })

    survey = _simulate_survey(emp, latent, rng)
    return {"employees": emp, "phishing": phishing, "mfa": mfa, "dlp": dlp,
            "training": training, "survey": survey}


def _theme_weights(dept: str, region: str, arm: str, month: int) -> np.ndarray:
    w = np.ones(len(THEMES))
    ix = {t: i for i, t in enumerate(THEMES)}
    if region == "APAC":
        w[ix["reporting_unclear"]] += 4
    if dept == "Finance" and month >= 10:
        w[ix["workload_pressure"]] += 4
    if dept in ("Sales", "Marketing"):
        w[ix["workload_pressure"]] += 1.5
        w[ix["leadership_signal"]] += 1
    if dept in ("Engineering", "IT"):
        w[ix["tool_friction"]] += 3
    if arm == "nudge" and month >= INTERVENTION_MONTH:
        w[ix["training_positive"]] += 3
    if arm == "video" and month >= INTERVENTION_MONTH:
        w[ix["training_fatigue"]] += 3
    return w / w.sum()


def _noisy(text: str, rng) -> str:
    """Small realistic noise: case, trailing punctuation, typos, filler."""
    if rng.random() < 0.3:
        text = text.lower()
    if rng.random() < 0.15 and len(text) > 20:
        i = int(rng.integers(5, len(text) - 5))
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    if rng.random() < 0.2:
        text = rng.choice(["tbh ", "Honestly, ", "", "Feedback: "]) + text
    if rng.random() < 0.25:
        text += rng.choice([" Thanks.", " :(", "!!", " Please fix."])
    return text


def _simulate_survey(emp: pd.DataFrame, latent: np.ndarray, rng) -> pd.DataFrame:
    rows = []
    for m in (3, 6, 9, 12):
        responds = rng.random(len(emp)) < 0.6
        for i in np.flatnonzero(responds):
            e = emp.iloc[i]
            post_nudge = e["arm"] == "nudge" and m >= INTERVENTION_MONTH
            base = 3.3 - 0.35 * latent[i] + (0.35 if post_nudge else 0.0)
            q_report = base + (-0.8 if e["region"] == "APAC" else 0.0)
            q_sense = base + (-0.3 if e["dept"] in ("Engineering", "IT") else 0.2)
            q_safe = base + (-0.4 if e["level"] == "IC" and e["dept"] == "Sales" else 0.0)
            q_slow = 2.6 + (0.9 if e["dept"] in ("Engineering", "IT") else 0.0)
            vals = [int(np.clip(np.rint(v + rng.normal(0, 0.8)), 1, 5))
                    for v in (q_report, q_sense, q_safe, q_slow)]
            comment = theme = None
            if rng.random() < 0.3:
                theme = str(rng.choice(THEMES, p=_theme_weights(e["dept"], e["region"], e["arm"], m)))
                comment = str(rng.choice(_COMMENTS[theme]))
                if rng.random() < 0.2:  # real comments often touch a second topic
                    other = str(rng.choice([t for t in THEMES if t != theme]))
                    second = str(rng.choice(_COMMENTS[other]))
                    comment = comment.rstrip(".!") + str(rng.choice([". Also ", ". And ", "; plus "])) + \
                        second[0].lower() + second[1:]
                comment = _noisy(comment, rng)
                if rng.random() < 0.08:  # people paste names and emails into surveys
                    comment += f" Ask {e['full_name']} ({e['email']}) or call +44 20 7946 0{rng.integers(100, 999)}."
            rows.append({
                "employee_id": e["employee_id"], "month": m,
                "q_know_how_to_report": vals[0], "q_policies_make_sense": vals[1],
                "q_safe_to_admit_mistakes": vals[2], "q_security_slows_me": vals[3],
                # human_label = what a person labelling it said (6% disagreement)
                "comment": comment, "true_theme": theme,
                "human_label": None if theme is None else (str(rng.choice(THEMES)) if rng.random() < 0.06 else theme),
                "true_sentiment": None if theme is None else ("positive" if theme in _POS_THEMES else "negative"),
            })
    return pd.DataFrame(rows)
