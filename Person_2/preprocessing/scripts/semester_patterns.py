"""Most common semester patterns of the 10 plan courses, Softwareteknologi ing.prof.bach, E2018-E2020.

A pattern is which plan courses each student passed in which semester (1 or 2, relative to the student's first
semester). The order within a semester is ignored, so the pattern measures variation without the noise from
the order of exams.

Per student: P1 = plan labels passed in semester 1, P2 = plan labels passed in semester 2.
  late    = semester-1 labels passed in semester 2 (and not passed in semester 1)
  early   = semester-2 labels passed in semester 1 (and not passed in semester 2); expected empty
  missing = plan labels passed in neither semester
Pattern = "on plan" if all three are empty, else the non-empty parts joined with " | ".

Run:  python preprocessing/scripts/semester_patterns.py [path/to/swt2_E18-20_attempts.xes]   (from the project root)
Out:  results/tables/semester_patterns.csv|md
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os
import warnings
from collections import Counter

import pandas as pd
import pm4py

import two_semester_plans as tsp

warnings.filterwarnings("ignore")

DEFAULT_INPUT = os.path.join(tsp.VIEWS, "swt2_E18-20_attempts.xes")
TOP_N = 15
PLAN = {
    1: ["01901 Basismat", "01904 Diskret matematik", "02312 Indledende programmering",
        "02315/62532 Versionsstyring og testmetoder", "02313/62531 Udviklingsmetoder til IT-systemer"],
    2: ["62577 Datakommunikation", "02324 Videregående programmering", "02327 Indledende databaser",
        "02326 Algoritmer og datastrukturer", "62409/02322 C / Maskinnær programmering"],
}
PLAN_SEM = {label: sem for sem, labels in PLAN.items() for label in labels}
PLAN_LABELS = [label for sem in PLAN for label in PLAN[sem]]  # plan order: semester 1, then semester 2
N_PLAN = len(PLAN_LABELS)


def short(label):
    return label.split(" ", 1)[0]


def to_bool(v):
    if isinstance(v, str):
        return v.strip().lower() == "true"
    return bool(v)


def pattern_of(late, early, missing):
    parts = []
    if late:
        parts.append("late: " + ", ".join(sorted(short(x) for x in late)))
    if early:
        parts.append("early: " + ", ".join(sorted(short(x) for x in early)))
    if missing:
        parts.append("missing: " + ", ".join(sorted(short(x) for x in missing)))
    return " | ".join(parts) if parts else "on plan"


def main():
    ap = argparse.ArgumentParser(description="Semester patterns of the 10 plan courses (SWT, E2018-E2020).")
    ap.add_argument("input", nargs="?", default=DEFAULT_INPUT,
                    help="attempts log .xes (default: preprocessing/logs/swt2_E18-20_attempts.xes)")
    args = ap.parse_args()

    log = pm4py.read_xes(args.input, show_progress_bar=False)
    df = pd.DataFrame(log)
    df["passed_b"] = df["passed"].map(to_bool)
    df["sem"] = df["semester_no"].astype(int)
    df["label"] = df["concept:name"].astype(str)

    unknown = sorted(set(df["label"]) - set(PLAN_LABELS))
    if unknown:
        raise ValueError(f"labels not in the 10-course plan: {unknown}")

    df["student"] = df["case:concept:name"].astype(str)
    students = sorted(df["student"].unique())
    passed = df[df["passed_b"]]
    passed_by = {
        s: {sem: set(grp["label"]) for sem, grp in g.groupby("sem")}
        for s, g in passed.groupby("student")
    }

    s1 = {l for l, sem in PLAN_SEM.items() if sem == 1}
    s2 = {l for l, sem in PLAN_SEM.items() if sem == 2}
    records = []
    for s in students:
        p1 = passed_by.get(s, {}).get(1, set())
        p2 = passed_by.get(s, {}).get(2, set())
        late = (s1 & p2) - p1
        early = (s2 & p1) - p2
        missing = set(PLAN_LABELS) - p1 - p2
        records.append({
            "student": s,
            "pattern": pattern_of(late, early, missing),
            "n_missing": len(missing),
            "n_late": len(late),
            "n_early": len(early),
            "missing": missing,
            "passed_all": len(missing) == 0,
        })
    rec = pd.DataFrame(records)
    n_pop = len(rec)

    patterns = Counter(rec["pattern"])
    n_distinct = len(patterns)
    n_on_plan = int((rec["pattern"] == "on plan").sum())
    n_all10 = int(rec["passed_all"].sum())
    n_early = int((rec["n_early"] > 0).sum())

    all_rows = sorted(patterns.items(), key=lambda kv: (-kv[1], kv[0]))
    csv = pd.DataFrame(all_rows, columns=["pattern", "students"])
    csv["pct"] = (csv["students"] / n_pop * 100).round(1)
    csv.to_csv(os.path.join(tsp.TABLES, "semester_patterns.csv"), index=False)

    header_lines = [
        f"Population: {n_pop} students",
        f"Distinct patterns: {n_distinct}",
        f"Students on plan: {n_on_plan}",
        f"Students who passed all 10 within semesters 1-2 in any semester: {n_all10}",
        f"Students with an early pass (semester-2 course passed in semester 1): {n_early}",
        f"Log: {os.path.relpath(os.path.abspath(args.input), tsp.ROOT)}",
    ]
    print("\n".join(header_lines))

    by_missing = rec["n_missing"].value_counts()
    miss_tab = pd.DataFrame({"missing": range(N_PLAN + 1)})
    miss_tab["students"] = miss_tab["missing"].map(lambda k: int(by_missing.get(k, 0)))
    miss_tab["pct"] = (miss_tab["students"] / n_pop * 100).round(1)

    per_course = []
    for label in PLAN_LABELS:
        n = int(rec["missing"].map(lambda m: label in m).sum())
        per_course.append({"course": label, "short": short(label), "students": n,
                           "pct": round(n / n_pop * 100, 1)})
    per_course = pd.DataFrame(per_course)
    print("\nMissing count per course (not passed in semesters 1-2):")
    for r in per_course.itertuples(index=False):
        print(f"  {r.short:14s} {r.students:5d}   {r.course}")

    top = csv.head(TOP_N)

    def md_tab(cols, df_):
        head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
        body = "".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |\n"
                       for r in df_.itertuples(index=False))
        return head + body

    md_header = [
        "# Semester patterns: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        f"- Population: {n_pop} students (all students in the log)",
        f"- Log: `{os.path.relpath(os.path.abspath(args.input), tsp.ROOT).replace(os.sep, '/')}`",
        f"- Distinct patterns: {n_distinct}",
        f"- Students `on plan`: {n_on_plan}",
        f"- Students who passed all 10 within semesters 1-2 in any semester: {n_all10}",
        f"- Students with an early pass (semester-2 course passed in semester 1): {n_early}",
        "- Pattern: `on plan`, or the non-empty parts of late (semester-1 course passed in semester 2), early "
        "(semester-2 course passed in semester 1) and missing (plan course passed in neither semester).",
        "- The order of exams within a semester is ignored.",
        "",
        "## Students by number of missing plan courses",
        "",
        md_tab(["missing courses", "students", "% of population"],
               miss_tab.assign(missing=miss_tab["missing"].astype(str),
                               pct=miss_tab["pct"].map(lambda v: f"{v:.1f}"))),
        "## Missing count per course",
        "",
        md_tab(["course", "missing (students)", "% of population"],
               per_course.assign(course=per_course["course"],
                                 students=per_course["students"].astype(str),
                                 pct=per_course["pct"].map(lambda v: f"{v:.1f}"))[["course", "students", "pct"]]),
        f"## Top {TOP_N} patterns",
        "",
        md_tab(["pattern", "students", "% of population"],
               top.assign(students=top["students"].astype(str),
                          pct=top["pct"].map(lambda v: f"{v:.1f}"))),
    ]
    with open(os.path.join(tsp.TABLES, "semester_patterns.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_header))
    print("\nWritten: results/tables/semester_patterns.csv, results/tables/semester_patterns.md")


if __name__ == "__main__":
    main()
