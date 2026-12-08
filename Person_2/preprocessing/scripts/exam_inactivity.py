"""Exam inactivity: Softwareteknologi ing.prof.bach, cohorts E2018 and E2019 (E2020 not classified).

A student is exam-inactive if no Softwareteknologi exam record (any course, any grade) is dated on or after
2020-09-01, i.e. no exam in the last two observed semesters (autumn 2020, spring 2021). Records from the partial
autumn 2021 count as activity. Inactive is not the same as dropped out: the data has no column for leave,
exchange or transfer. Programme switches are visible only as rows in another programme of the same CSV.

Table 1: per cohort, students, inactive students, inactive students with an exam in another DTU programme since
2020-09-01, and the semester of their latest SWT exam.
Table 2: for inactive students, the courses failed on their latest date with a failed attempt, per course label.
No student IDs are written.

Run:  python preprocessing/scripts/exam_inactivity.py [--source path/to/dtu_enriched_dansk.csv]   (from the project root)
Out:  results/tables/exam_inactivity.csv|md, results/tables/inactive_last_failed.csv|md
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os
import warnings

import pandas as pd

import attempts_all_log as aal
import final_table as ft
import two_semester_plans as tsp

warnings.filterwarnings("ignore")

SWT = "Softwareteknologi, ing.prof.bach."
SID = "STUDIENUMMER"
DATE = "time:timestamp"
CUTOFF = pd.Timestamp("2020-09-01")
COHORTS = ["E2018", "E2019"]
NOT_CLASSIFIED = "E2020"
OBSERVED = {"E2018": 6, "E2019": 4}
SEMESTERS = [1, 2, 3, 4]
T1_NAME = "exam_inactivity"
T2_NAME = "inactive_last_failed"
T1_COLS = ["cohort", "students", "observed_semesters", "inactive", "inactive_pct", "inactive_other_programme",
           *[f"last_exam_sem{m}" for m in SEMESTERS]]
T2_COLS = ["course", "inactive_students", "no_show_EM", "never_passed", "no_other_programme"]


def load_other_programme(path, inactive_ids):
    """Rows of inactive students in another programme, dated on or after CUTOFF (raw CSV, read separately)."""
    raw = pd.read_csv(path, encoding="utf-8-sig", usecols=["STUDIENUMMER", "UDDANNELSE", "BEDOEMMELSESDATO"])
    date = pd.to_datetime(raw["BEDOEMMELSESDATO"])
    mask = (raw["UDDANNELSE"].notna() & (raw["UDDANNELSE"] != SWT) & (date >= CUTOFF)
            & raw[SID].isin(list(inactive_ids)))
    return raw.loc[mask, [SID, "UDDANNELSE"]]


def md_cells(df):
    return df.fillna("").astype(str).map(lambda s: s.replace("|", "/"))


def header_lines(n18, n19, n20):
    return [
        "# Exam inactivity: Softwareteknologi ing.prof.bach, cohorts E2018 and E2019",
        "",
        f"- Population: cohort E2018 ({n18} students) and cohort E2019 ({n19} students), {n18 + n19} in total. "
        f"Cohort E2020 ({n20} students) is reported as not classified: its whole observation is only 2 semesters, "
        "so a missing retake there does not show that a student gave up.",
        "- Inactivity rule: no Softwareteknologi exam record (any course, any grade) dated on or after 2020-09-01, "
        "i.e. no exam in the last 2 observed semesters (autumn 2020, spring 2021). Records from the partial autumn 2021 "
        "count as activity. The data ends 2021-09-30.",
        "- Inactive is not the same as dropped out. These are students without exams in the data (a correlation, not a cause).",
        "- The data has no column for leave, exchange or transfer. Programme switches are visible only as rows in "
        "another programme of the same CSV.",
        "- The bachelor takes 7 semesters, so these cohorts cannot normally finish it within the window. "
        "Still, 2 inactive students have master's exams (Informationsteknologi, cand.polyt.) since autumn 2020; "
        "the data does not show how (e.g. credit transfer).",
        "- Other programme: a row in the raw CSV with another UDDANNELSE, dated on or after 2020-09-01.",
        "- Last SWT exam semester = semester_no of the student's latest Softwareteknologi record (sem1 = first observed "
        "semester of the cohort).",
        "",
    ]


def main():
    ap = argparse.ArgumentParser(description="Exam inactivity, Softwareteknologi E2018-E2019 (E2020 not classified).")
    ap.add_argument("--source", default=tsp.SOURCE,
                    help="dtu_enriched_dansk.csv (default: two_semester_plans.SOURCE)")
    args = ap.parse_args()
    tsp.SOURCE = args.source  # load_source() and course_names() read this module global

    src = tsp.load_source()
    names = aal.course_names()
    src["course"] = [aal.course_label(c, names) for c in src["code"]]

    stud = src.groupby(SID)["cohort"].first()
    last_date = src.groupby(SID)[DATE].max()
    latest_sem = src.sort_values(DATE).groupby(SID).tail(1).set_index(SID)["semester_no"].astype(int)
    active = set(src.loc[src[DATE] >= CUTOFF, SID])

    inactive_set = {s for s in stud.index[stud.isin(COHORTS)] if s not in active}
    other = load_other_programme(args.source, inactive_set)
    other_ids = set(other[SID])
    n_inact = len(inactive_set)

    # Table 1
    t1 = []
    for c in COHORTS:
        members = stud.index[stud == c]
        inact = [s for s in members if s in inactive_set]
        n, k = len(members), len(inact)
        ls = latest_sem.reindex(inact)
        row = {"cohort": c, "students": n, "observed_semesters": OBSERVED[c], "inactive": k,
               "inactive_pct": f"{100 * k / n:.1f}",
               "inactive_other_programme": sum(s in other_ids for s in inact)}
        for m in SEMESTERS:
            row[f"last_exam_sem{m}"] = int((ls == m).sum())
        t1.append(row)
    total = {"cohort": "total E2018–E2019", "observed_semesters": None}
    for key in ["students", "inactive", "inactive_other_programme"] + [f"last_exam_sem{m}" for m in SEMESTERS]:
        total[key] = sum(r[key] for r in t1)
    total["inactive_pct"] = f"{100 * total['inactive'] / total['students']:.1f}"
    n20 = int((stud == NOT_CLASSIFIED).sum())
    e20 = {"cohort": NOT_CLASSIFIED, "students": n20, "inactive": "not classified"}
    t1_rows = t1 + [total, e20]
    t1df = pd.DataFrame(t1_rows, columns=T1_COLS, dtype=object)  # keeps ints as ints next to the E2020 blanks
    t1df.to_csv(os.path.join(ft.RESULTS, T1_NAME + ".csv"), index=False)

    # Table 2
    failed = src[~src["passed"]]
    fl = failed[failed[SID].isin(inactive_set)].copy()
    fl["last_fail"] = fl[SID].map(fl.groupby(SID)[DATE].max())
    lr = fl[fl[DATE] == fl["last_fail"]]
    last = (lr.groupby([SID, "course"])
            .agg(no_show=("KARAKTER", lambda g: bool((g.astype(str) == "EM").all())))
            .reset_index())
    passed = src[src["passed"]]
    passed_pairs = set(zip(passed[SID], passed["course"]))
    t2 = []
    for course, g in last.groupby("course"):
        ids = list(g[SID])
        t2.append({"course": course, "inactive_students": len(ids),
                   "no_show_EM": int(g["no_show"].sum()),
                   "never_passed": sum((s, course) not in passed_pairs for s in ids),
                   "no_other_programme": sum(s not in other_ids for s in ids)})
    t2df = (pd.DataFrame(t2, columns=T2_COLS)
            .sort_values(["inactive_students", "course"], ascending=[False, True])
            .reset_index(drop=True))
    t2df.to_csv(os.path.join(ft.RESULTS, T2_NAME + ".csv"), index=False)

    # Summary lines under Table 2
    no_fail = n_inact - fl[SID].nunique()
    multi = int((last.groupby(SID).size() > 1).sum())
    fl_on_last = fl[fl[DATE] == fl[SID].map(last_date)]
    last_fail_on_last = fl_on_last[SID].nunique()
    oth = other.groupby("UDDANNELSE")[SID].nunique().sort_values(ascending=False)
    other_txt = "; ".join(f"{p}: {n} students" for p, n in oth.items()) or "none"
    summary = [
        f"- Inactive students with no failed exam at all: {no_fail} (they appear in no row of Table 2).",
        f"- Inactive students counted in more than one row of Table 2 (several courses failed on their last failed date): {multi}.",
        f"- Inactive students whose very last Softwareteknologi exam date includes a failed attempt: {last_fail_on_last} of {n_inact}.",
        f"- Other programmes with exams since 2020-09-01 (inactive students per programme): {other_txt}.",
    ]
    t2_notes = [
        "- Table 2: for each inactive student, the courses with a failed attempt (passed = False) on their latest date "
        "with a failed attempt. Each course counts once per student.",
        "- inactive_students: inactive students whose last failed exam included the course. no_show_EM: that attempt "
        "has KARAKTER EM (no-show). never_passed: no passed attempt at the course label anywhere in the "
        "Softwareteknologi data. no_other_programme: no exam in another programme since 2020-09-01.",
        "",
    ]

    n18, n19 = t1[0]["students"], t1[1]["students"]
    header = header_lines(n18, n19, n20)
    md1 = md_cells(t1df)
    md2 = md_cells(t2df)
    table1_md = ft.md_table(T1_COLS, md1)
    table2_md = ft.md_table(T2_COLS, md2)
    text1 = ("\n".join(header) + "\n## Table 1: inactivity per cohort\n\n" + table1_md + "\n"
             + "## Table 2: last failed exam of inactive students, per course\n\n" + "\n".join(t2_notes) + "\n"
             + table2_md + "\n" + "\n".join(summary) + "\n")
    text2 = ("\n".join(header) + "\n## Table 2: last failed exam of inactive students, per course\n\n"
             + "\n".join(t2_notes) + "\n" + table2_md + "\n" + "\n".join(summary) + "\n")
    with open(os.path.join(ft.RESULTS, T1_NAME + ".md"), "w", encoding="utf-8") as f:
        f.write(text1)
    with open(os.path.join(ft.RESULTS, T2_NAME + ".md"), "w", encoding="utf-8") as f:
        f.write(text2)

    # Console summary (no student IDs)
    print(f"Students: E2018 {n18} / E2019 {n19} / E2020 {n20} (not classified); E2018-E2019 total {n18 + n19}")
    print(f"Inactive: E2018 {t1[0]['inactive']} / E2019 {t1[1]['inactive']} / total E2018-E2019 {n_inact}")
    print("\n".join(summary))
    print(f"Written: {T1_NAME}.csv|md, {T2_NAME}.csv|md in {ft.RESULTS}")


if __name__ == "__main__":
    main()
