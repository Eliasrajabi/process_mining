"""All exam attempts of Softwareteknologi ing.prof.bach in semesters 1-2, cohorts E2018-E2020, incl. off-plan courses.

Same rows and plan labels as preprocessing/logs/swt2_E18-20_attempts.xes (the 10 plan labels of final_table.py), plus every
other course of these students under its own name (KURSNAVN from the source CSV; the code is prefixed when the
name does not already start with it). Every student of the cohorts with at least one exam in semesters 1-2 is
kept, including students with no plan course at all. Nothing is filtered on behaviour. Off-plan labels show up
as named deviations when the log is checked against a plan net.

Three logs are written:
  preprocessing/logs/swt2_E18-20_attempts_all.xes     all rows, one activity per course (concept:name = course)
  preprocessing/logs/swt2_E18-20_attempts_pf.xes      plan rows only, activity = course + " (passed)" / " (failed)"
  preprocessing/logs/swt2_E18-20_attempts_all_pf.xes  all rows, activity = course + " (passed)" / " (failed)"

Columns in every log: case:concept:name, concept:name, time:timestamp, code, semester_no, passed, cohort,
plan_course (bool, True for the 10 plan labels), grade (KARAKTER as str, e.g. EM, S, 0, -3, IB, IG, 7),
course (activity label without the passed/failed suffix; equals concept:name in the non-split logs).
In the _pf logs every row with passed == False gets " (failed)", including no-shows (EM) and sick (S).

Also writes results/tables/offplan_courses.csv|md (one row per off-plan course: students, exams, passed_exams,
exams_sem1, exams_sem2; the md has a header with the counts; no student IDs).

Run:  python preprocessing/scripts/attempts_all_log.py [--source path/to/dtu_enriched_dansk.csv]   (from the project root)
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os
import warnings

import pandas as pd
import pm4py

import final_table as ft
import two_semester_plans as tsp

warnings.filterwarnings("ignore")

LOG_ALL = "swt2_E18-20_attempts_all.xes"
LOG_PF = "swt2_E18-20_attempts_pf.xes"
LOG_ALL_PF = "swt2_E18-20_attempts_all_pf.xes"
OFFPLAN_CSV = "offplan_courses.csv"
OFFPLAN_MD = "offplan_courses.md"
COLS = ["case:concept:name", "concept:name", "time:timestamp", "code", "semester_no", "passed",
        "cohort", "plan_course", "grade", "course"]


def course_names():
    """code -> KURSNAVN from the source CSV (one name per code)."""
    df = pd.read_csv(tsp.SOURCE, encoding="utf-8-sig", usecols=["KURSKODE", "KURSNAVN"])
    df["code"] = df["KURSKODE"].astype(str).str.zfill(5)
    df = df.dropna(subset=["KURSNAVN"]).drop_duplicates("code")
    return dict(zip(df["code"], df["KURSNAVN"].astype(str)))


def course_label(code, names):
    if code in ft.CODES:
        return ft.LABEL_MAP[code]
    name = names.get(code)
    if name is None:
        return code
    return name if name.startswith(code) else f"{code} {name}"


def build_log(src, names):
    g = src[src["cohort"].isin(ft.COHORTS) & (src["semester_no"] <= ft.SEM_MAX)].copy()
    g["plan_course"] = g["code"].isin(ft.CODES)
    g["course"] = [course_label(c, names) for c in g["code"]]
    g["grade"] = g["KARAKTER"].astype(str)
    log = g.rename(columns={"STUDIENUMMER": "case:concept:name"})
    log["concept:name"] = log["course"]
    return log[COLS].sort_values(["case:concept:name", "time:timestamp"])


def with_outcome(log):
    """Same rows; concept:name = course + ' (passed)' or ' (failed)'."""
    out = log.copy()
    out["concept:name"] = out["course"] + out["passed"].map(lambda p: " (passed)" if p else " (failed)")
    return out


def offplan_table(log):
    off = log[~log["plan_course"]]
    rows = []
    for label, g in off.groupby("course"):
        rows.append({
            "course": label,
            "students": g["case:concept:name"].nunique(),
            "exams": len(g),
            "passed_exams": int(g["passed"].sum()),
            "exams_sem1": int((g["semester_no"] == 1).sum()),
            "exams_sem2": int((g["semester_no"] == 2).sum()),
        })
    cols = ["course", "students", "exams", "passed_exams", "exams_sem1", "exams_sem2"]
    table = pd.DataFrame(rows, columns=cols)
    return table.sort_values(["students", "course"], ascending=[False, True]).reset_index(drop=True)


def stats(log):
    plan = log["plan_course"]
    all_students = set(log["case:concept:name"])
    plan_students = set(log.loc[plan, "case:concept:name"])
    off_students = set(log.loc[~plan, "case:concept:name"])
    no_plan = all_students - plan_students
    return {
        "students": len(all_students),
        "events": len(log),
        "plan_events": int(plan.sum()),
        "offplan_events": int((~plan).sum()),
        "offplan_students": len(off_students),
        "no_plan_students": len(no_plan),
        "no_plan_exams": int(log["case:concept:name"].isin(no_plan).sum()),
    }


def main():
    ap = argparse.ArgumentParser(description="Attempts logs incl. off-plan courses (SWT first two semesters, E2018-E2020).")
    ap.add_argument("--source", default=tsp.SOURCE,
                    help="dtu_enriched_dansk.csv (default: two_semester_plans.SOURCE)")
    args = ap.parse_args()
    tsp.SOURCE = args.source  # load_source() and course_names() read this module global

    src = tsp.load_source()
    names = course_names()
    log = build_log(src, names)
    log_plan = log[log["plan_course"]]
    log_pf = with_outcome(log_plan)
    log_all_pf = with_outcome(log)

    os.makedirs(tsp.VIEWS, exist_ok=True)
    pm4py.write_xes(log, os.path.join(tsp.VIEWS, LOG_ALL))
    pm4py.write_xes(log_pf, os.path.join(tsp.VIEWS, LOG_PF))
    pm4py.write_xes(log_all_pf, os.path.join(tsp.VIEWS, LOG_ALL_PF))

    s = stats(log)
    table = offplan_table(log)
    table.to_csv(os.path.join(ft.RESULTS, OFFPLAN_CSV), index=False)

    header = [
        "# Attempts log incl. off-plan courses: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        f"- Logs: `preprocessing/logs/{LOG_ALL}` (all rows, activity = course); `preprocessing/logs/{LOG_PF}` (plan rows only, "
        f"activity = course + passed/failed); `preprocessing/logs/{LOG_ALL_PF}` (all rows, activity = course + passed/failed).",
        f"- Cohorts: {', '.join(ft.COHORTS)}. Window: semesters 1-2 (semester_no <= {ft.SEM_MAX}).",
        f"- Students in log: {s['students']} (= all students of these cohorts in the programme; "
        "each has an exam in their first semester by definition of the cohort)",
        f"- Students with >=1 off-plan exam: {s['offplan_students']}",
        f"- Students with no plan course in semesters 1-2: {s['no_plan_students']} "
        f"(they have {s['no_plan_exams']} exams in total, all off-plan)",
        f"- Events: {s['events']} in total, {s['plan_events']} plan, {s['offplan_events']} off-plan",
        "- Plan events use the 10 plan labels of final_table.py (E17-20 mapping). All other courses are listed "
        "below under their own name (KURSNAVN; the code is prefixed when the name does not start with it).",
        "- Labels starting with `DE` are not courses: the name is an institute (e.g. \"Institut for ...\"); what these records mean is not documented in the source. `PRA01-30` is Ingeniørpraktik.",
        "- Extra columns: grade = KARAKTER as text (EM = no-show, S = sick, 0 / -3 / IB / IG = not passed); "
        "course = label without passed/failed suffix; plan_course = True for the 10 plan labels. "
        "In the _pf logs every row that is not passed, incl. EM and S, gets the suffix \" (failed)\".",
        "- students = unique students; exams = all registrations incl. failed, no-show (EM) and sick (S); passed_exams = passed attempts; "
        "exams_sem1 / exams_sem2 = attempts per semester.",
        "- Sorted by students (descending), then course.",
        "",
    ]
    md = table.copy()
    md["course"] = md["course"].map(lambda v: str(v).replace("|", "/"))
    text = "\n".join(header) + "\n" + ft.md_table(list(table.columns), md)
    with open(os.path.join(ft.RESULTS, OFFPLAN_MD), "w", encoding="utf-8") as f:
        f.write(text)

    print(f"students {s['students']}")
    print(f"events {s['events']}")
    print(f"plan events {s['plan_events']}")
    print(f"off-plan events {s['offplan_events']}")
    print(f"students with ≥1 off-plan exam {s['offplan_students']}")
    print(f"students with no plan course {s['no_plan_students']}")
    print(f"exams of students with no plan course {s['no_plan_exams']}")


if __name__ == "__main__":
    main()
