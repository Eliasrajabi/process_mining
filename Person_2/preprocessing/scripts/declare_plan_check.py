"""Declare precedence and response rules between the 10 plan courses (SWT first two semesters, E2018-E2020).

Checks how far students' passes follow the plan's semester order. Only the 10 plan labels are used, so this
is a check of the plan, not discovery. A pair passed in the same semester is a tie (neither satisfied nor violated).
"Absent" means not passed within semesters 1-2 (the log ends after semester 2).

Run:  python declare_plan_check.py [--log path/to/swt2_E18-20_passes_dates.xes]   (from preprocessing/scripts)
Out:  results/tables/declare_plan_rules.csv, results/tables/declare_plan_rules.md
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os

import numpy as np
import pandas as pd
import pm4py

import two_semester_plans as tsp
import final_table as ft

PLAN_SEM = {
    "01901 Basismat": 1,
    "01904 Diskret matematik": 1,
    "02312 Indledende programmering": 1,
    "02315/62532 Versionsstyring og testmetoder": 1,
    "02313/62531 Udviklingsmetoder til IT-systemer": 1,
    "62577 Datakommunikation": 2,
    "02324 Videregående programmering": 2,
    "02327 Indledende databaser": 2,
    "02326 Algoritmer og datastrukturer": 2,
    "62409/02322 C / Maskinnær programmering": 2,
}
SEM1 = [lab for lab, s in PLAN_SEM.items() if s == 1]
SEM2 = [lab for lab, s in PLAN_SEM.items() if s == 2]
SUPPORT_MIN = 0.10
THRESHOLDS = [0.8, 0.9, 0.95]
TEMPLATES = ["precedence", "response"]
COLS = ["template", "A", "B", "plan_rule", "activated", "satisfied", "violated",
        "violated_absent", "violated_order", "ties", "support", "confidence"]


def code(label):
    return label.split(" ")[0]


def student_semesters(log):
    """Per student: label -> semester_no of their pass of that label."""
    sems = {}
    for case, lab, sem in zip(log["case:concept:name"], log["concept:name"], log["semester_no"]):
        sems.setdefault(case, {}).setdefault(lab, int(sem))
    return list(sems.values())


def count_rules(students, n_students):
    rows = []
    for template in TEMPLATES:
        for A in PLAN_SEM:
            for B in PLAN_SEM:
                if A == B:
                    continue
                c = {"template": template, "A": A, "B": B,
                     "plan_rule": PLAN_SEM[A] == 1 and PLAN_SEM[B] == 2,
                     "activated": 0, "satisfied": 0, "violated_absent": 0, "violated_order": 0, "ties": 0}
                for s in students:
                    if template == "precedence":
                        if B not in s:
                            continue
                        c["activated"] += 1
                        if A not in s:
                            c["violated_absent"] += 1
                        elif s[A] < s[B]:
                            c["satisfied"] += 1
                        elif s[A] == s[B]:
                            c["ties"] += 1
                        else:
                            c["violated_order"] += 1
                    else:
                        if A not in s:
                            continue
                        c["activated"] += 1
                        if B not in s:
                            c["violated_absent"] += 1
                        elif s[B] > s[A]:
                            c["satisfied"] += 1
                        elif s[B] == s[A]:
                            c["ties"] += 1
                        else:
                            c["violated_order"] += 1
                c["violated"] = c["violated_absent"] + c["violated_order"]
                denom = c["satisfied"] + c["violated"]
                c["support"] = denom / n_students
                c["confidence"] = c["satisfied"] / denom if denom else np.nan
                rows.append(c)
    return pd.DataFrame(rows)[COLS]


def confidence_matrix(df, template):
    conf = {(r.A, r.B): r.confidence for r in df[df["template"] == template].itertuples(index=False)}
    cols = ["sem-1 course (A) \\ sem-2 course (B)"] + [code(B) for B in SEM2]
    rows = [[code(A)] + [ft.fmt(conf[(A, B)]) for B in SEM2] for A in SEM1]
    return ft.md_table(cols, pd.DataFrame(rows, columns=cols))


def main():
    ap = argparse.ArgumentParser(description="Declare precedence/response check of the 10 plan courses.")
    ap.add_argument("--log", default=os.path.join(tsp.VIEWS, "swt2_E18-20_passes_dates.xes"),
                    help="passes log with real dates (default: preprocessing/logs/swt2_E18-20_passes_dates.xes)")
    args = ap.parse_args()

    log = pm4py.read_xes(args.log)
    labels = set(log["concept:name"].unique())
    assert labels == set(PLAN_SEM), f"log labels differ from PLAN_SEM: {sorted(labels ^ set(PLAN_SEM))}"
    students = student_semesters(log)
    n_students = len(students)
    print(f"students={n_students}")

    df = count_rules(students, n_students)
    os.makedirs(tsp.TABLES, exist_ok=True)
    df.to_csv(os.path.join(tsp.TABLES, "declare_plan_rules.csv"), index=False)

    summary = []
    for thr in THRESHOLDS:
        for template in TEMPLATES:
            sub = df[(df["template"] == template) & (df["support"] >= SUPPORT_MIN) & (df["confidence"] >= thr)]
            summary.append({"threshold": f"{thr:.2f}", "template": template,
                            "plan rules kept (of 25)": int(sub["plan_rule"].sum()),
                            "non-plan pairs kept (of 65)": int((~sub["plan_rule"]).sum())})
    summary = pd.DataFrame(summary)
    print(summary.to_string(index=False))

    kept = df[(~df["plan_rule"]) & (df["support"] >= SUPPORT_MIN) & (df["confidence"] >= 0.8)]
    nonplan_cols = ["template", "A", "B", "confidence", "support", "ties"]
    nonplan = kept[nonplan_cols].copy()
    nonplan["confidence"] = nonplan["confidence"].map(ft.fmt)
    nonplan["support"] = nonplan["support"].map(ft.fmt)
    nonplan["ties"] = nonplan["ties"].astype(int).astype(str)
    nonplan_md = ft.md_table(nonplan_cols, nonplan) if len(nonplan) else "none\n"

    legend = "; ".join(f"`{code(lab)}` = {lab}" for lab in PLAN_SEM)
    header = [
        "# Declare plan check: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        f"- Log: `{os.path.relpath(args.log, tsp.ROOT)}`",
        f"- Students: {n_students}; cohorts E2018-E2020; semesters 1-2; passes only; real exam dates.",
        "- Only the 10 plan labels are used. This is a check of the plan, not discovery.",
        "- A tie = both courses passed in the same semester. Ties are counted separately and are neither satisfied nor violated.",
        "- confidence = satisfied / (satisfied + violated), NaN if that is 0.",
        "- support = (satisfied + violated) / number of students.",
        "- absent = not passed within semesters 1-2 (the log ends after semester 2). So a response violation can also mean the course was passed later.",
        "- precedence(A,B) is activated in traces that contain B; response(A,B) in traces that contain A.",
        "- Threshold summary and non-plan list: support >= 0.10 and confidence >= threshold.",
        f"- Plan rule = A in semester 1 and B in semester 2 (25 pairs per template).",
        "",
        "## Precedence: confidence (rows = semester-1 course A, columns = semester-2 course B)",
        "",
        confidence_matrix(df, "precedence"),
        "## Response: confidence (rows = semester-1 course A, columns = semester-2 course B)",
        "",
        confidence_matrix(df, "response"),
        f"Legend (code = full label): {legend}",
        "",
        "## Threshold summary (support >= 0.10)",
        "",
        ft.md_table(list(summary.columns), summary),
        "## Non-plan pairs kept at confidence 0.8 (support >= 0.10)",
        "",
        nonplan_md,
    ]
    with open(os.path.join(tsp.TABLES, "declare_plan_rules.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(header) + "\n")


if __name__ == "__main__":
    main()
