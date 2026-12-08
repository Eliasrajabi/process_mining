"""What happens after a failed attempt at the 10 plan courses (Softwareteknologi ing.prof.bach).

Population: failed attempts (passed == False) at the 10 plan courses in semesters 1-2, cohorts E2018-E2020,
from dtu_enriched_dansk.csv via two_semester_plans.load_source. Labels are the merged E17-20 labels.
Outcome of each failed attempt: the next attempt by the same student at the same label with a strictly later
date, looked up in all plan rows up to 2021-09-30 (any semester). Retake passed / retake failed / no retake.

Run:  python preprocessing/scripts/failed_followup.py [--source path/to/dtu_enriched_dansk.csv]   (from the project root)
Out:  results/tables/failed_followup.csv|md, results/tables/failed_followup_by_type.csv
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os
import warnings

import numpy as np
import pandas as pd

import two_semester_plans as tsp
import final_table as ft

warnings.filterwarnings("ignore")

DATA_END_EXCL = pd.Timestamp("2021-10-01")  # data ends 2021-09-30
EARLY_COHORTS = ["E2018", "E2019"]         # >= 1.5 years of follow-up; used for the ranking
LATE_COHORT = "E2020"                      # only the August 2021 re-exam is observable
FAIL_TYPES = ["EM", "S", "0", "-3", "IB", "IG"]
# Plan semester of each merged label (the semester each course is taken in; the course lists per semester are in GROUPS in two_semester_plans.py)
PLAN_SEMESTER = {
    "01901 Basismat": "1",
    "01904 Diskret matematik": "1",
    "02312 Indledende programmering": "1",
    "02315/62532 Versionsstyring og testmetoder": "1",
    "02313/62531 Udviklingsmetoder til IT-systemer": "1",
    "62577 Datakommunikation": "2",
    "02324 Videregående programmering": "2",
    "02327 Indledende databaser": "2",
    "02326 Algoritmer og datastrukturer": "2",
    "62409/02322 C / Maskinnær programmering": "2",
}
T1_COLS = ["course", "plan_semester", "failed_attempts", "no_shows_EM", "retake_passed", "retake_failed",
           "no_retake", "failed_E18_19", "no_retake_E18_19", "no_retake_pct_E18_19", "failed_E20",
           "no_retake_E20", "no_retake_pct_E20", "students_failed", "students_passed_later",
           "students_passed_later_pct"]
T2_COLS = ["fail_type", "attempts", "retake_passed", "retake_failed", "no_retake", "no_retake_pct"]


def pct(a, b):
    return round(100 * a / b, 1) if b else np.nan


def summarize_course(fo, pp, label, semester):
    d = fo if label is None else fo[fo["label"] == label]
    p = pp if label is None else pp[pp["label"] == label]
    e1 = d[d["cohort"].isin(EARLY_COHORTS)]
    e2 = d[d["cohort"] == LATE_COHORT]
    nr1 = int((e1["outcome"] == "no_retake").sum())
    nr2 = int((e2["outcome"] == "no_retake").sum())
    spl = int(p["passed_later"].sum())
    return {
        "course": "Total" if label is None else label,
        "plan_semester": semester,
        "failed_attempts": len(d),
        "no_shows_EM": int((d["ktype"] == "EM").sum()),
        "retake_passed": int((d["outcome"] == "retake_passed").sum()),
        "retake_failed": int((d["outcome"] == "retake_failed").sum()),
        "no_retake": int((d["outcome"] == "no_retake").sum()),
        "failed_E18_19": len(e1),
        "no_retake_E18_19": nr1,
        "no_retake_pct_E18_19": pct(nr1, len(e1)),
        "failed_E20": len(e2),
        "no_retake_E20": nr2,
        "no_retake_pct_E20": pct(nr2, len(e2)),
        "students_failed": len(p),
        "students_passed_later": spl,
        "students_passed_later_pct": pct(spl, len(p)),
    }


def fmt_cell(col, v):
    if pd.isna(v):
        return "NaN"
    if "pct" in col:
        return f"{v:.1f}"
    return str(int(v)) if isinstance(v, (int, np.integer, float, np.floating)) else str(v)


def md_table(cols, df):
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(fmt_cell(c, r[c]) for c in cols) + " |\n" for _, r in df.iterrows())
    return head + body


def main():
    ap = argparse.ArgumentParser(description="Follow-up after failed plan attempts (SWT, E2018-E2020, semesters 1-2).")
    ap.add_argument("--source", default=tsp.SOURCE,
                    help="dtu_enriched_dansk.csv (default: two_semester_plans.SOURCE)")
    args = ap.parse_args()
    tsp.SOURCE = args.source  # load_source() reads this module global

    src = tsp.load_source()
    plan = src[src["code"].isin(ft.CODES)].copy()
    plan["label"] = plan["code"].map(ft.LABEL_MAP)
    plan["sid"] = plan["STUDIENUMMER"]
    plan["ts"] = plan["time:timestamp"]
    plan["ktype"] = plan["KARAKTER"].astype(str)
    plan = plan[plan["ts"] < DATA_END_EXCL]
    if set(plan["label"].unique()) != set(PLAN_SEMESTER):
        raise ValueError(f"labels differ from PLAN_SEMESTER: {sorted(plan['label'].unique())}")

    failed = plan[plan["cohort"].isin(ft.COHORTS) & (plan["semester_no"] <= 2) & ~plan["passed"]]
    unknown = set(failed["ktype"]) - set(FAIL_TYPES)
    if unknown:
        raise ValueError(f"unexpected KARAKTER values among failed attempts: {sorted(unknown)}")

    by_key = {k: g for k, g in plan.groupby(["sid", "label"])}
    rows = []
    for idx, r in failed.iterrows():
        g = by_key[(r["sid"], r["label"])]
        same = g[(g["ts"] == r["ts"]) & (g.index != idx)]
        later = g[g["ts"] > r["ts"]]
        if len(later):
            nxt = later[later["ts"] == later["ts"].min()]
            outcome = "retake_passed" if nxt["passed"].any() else "retake_failed"
        else:
            outcome = "no_retake"
        rows.append({"sid": r["sid"], "label": r["label"], "cohort": r["cohort"], "ktype": r["ktype"],
                     "ts": r["ts"], "outcome": outcome, "same_ts": len(same) > 0})
    fo = pd.DataFrame(rows)
    n_same = int(fo["same_ts"].sum())

    # Student x course pairs with a failed attempt: passed attempt dated after the first failed attempt
    pairs = []
    for (sid, label), first in fo.groupby(["sid", "label"])["ts"].min().items():
        g = by_key[(sid, label)]
        pairs.append({"label": label, "passed_later": bool((g["passed"] & (g["ts"] > first)).any())})
    pp = pd.DataFrame(pairs)

    print(f"Total failed attempts: {len(fo)}")
    print(f"EM (no-show) attempts: {int((fo['ktype'] == 'EM').sum())}")
    print(f"Failed attempts with another attempt at the same label on the same timestamp: {n_same}")

    # Table 1
    t1 = [summarize_course(fo, pp, label, PLAN_SEMESTER[label]) for label in PLAN_SEMESTER]
    t1 = pd.DataFrame(t1).sort_values("no_retake_pct_E18_19", ascending=False, kind="mergesort")
    total = pd.DataFrame([summarize_course(fo, pp, None, "")])
    t1 = pd.concat([t1, total], ignore_index=True)[T1_COLS]
    t1.to_csv(os.path.join(ft.RESULTS, "failed_followup.csv"), index=False)

    # Table 2
    t2 = []
    for t in FAIL_TYPES + [None]:
        d = fo if t is None else fo[fo["ktype"] == t]
        nr = int((d["outcome"] == "no_retake").sum())
        t2.append({"fail_type": "Total" if t is None else t, "attempts": len(d),
                   "retake_passed": int((d["outcome"] == "retake_passed").sum()),
                   "retake_failed": int((d["outcome"] == "retake_failed").sum()),
                   "no_retake": nr, "no_retake_pct": pct(nr, len(d))})
    t2 = pd.DataFrame(t2)[T2_COLS]
    t2.to_csv(os.path.join(ft.RESULTS, "failed_followup_by_type.csv"), index=False)

    header = [
        "# Follow-up after failed plan attempts: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        "- Population: failed attempts (passed = False) at the 10 plan courses in semesters 1-2 of students in "
        "cohorts E2018-E2020, from `dtu_enriched_dansk.csv` via `two_semester_plans.load_source` "
        "(Softwareteknologi rows only). "
        f"Total: {len(fo)} failed attempts, of which {int((fo['ktype'] == 'EM').sum())} are EM (no-show).",
        "- Retake: the next attempt by the same student at the same course label, at any later date up to "
        "2021-09-30 (all semesters). Labels are merged (02315 = 62532, 02313 = 62531, 62409 = 02322), so one "
        "label covers both codes.",
        f"- Attempts on the same timestamp as the failed attempt are not retakes. Failed attempts with such an "
        f"attempt: {n_same} (expected 0).",
        "- Follow-up: E2018-E2019 failures have at least 1.5 years of follow-up. E2020 semester-2 failures "
        "(June 2021) have only the August 2021 re-exam, so the ranking uses E2018-E2019 "
        "(`no_retake_pct_E18_19`).",
        "- Fail types (`KARAKTER`): EM = no-show (counted as a failed attempt, reported separately); S = sick; "
        "0 and -3 = graded fail; IB and IG = not passed (pass/fail course).",
        "- Outcomes are per attempt: a student who fails twice counts twice. `students_*` counts student x course "
        "pairs; `students_passed_later` = pairs with a passed attempt dated after the first failed attempt at that course.",
        "- `no_retake_pct_*` = no_retake / failed_attempts in the cohort group * 100. Rows sorted by "
        "`no_retake_pct_E18_19`, descending.",
        "- No student IDs in this file.",
        "",
    ]
    text = ("\n".join(header)
            + "\n## Table 1: outcome of each failed attempt, by course\n\n"
            + md_table(T1_COLS, t1)
            + "\n## Table 2: outcome by fail type\n\n"
            + md_table(T2_COLS, t2))
    with open(os.path.join(ft.RESULTS, "failed_followup.md"), "w", encoding="utf-8") as f:
        f.write(text)

    print("\nTable 1")
    print(t1.to_string(index=False))
    print("\nTable 2")
    print(t2.to_string(index=False))


if __name__ == "__main__":
    main()
