"""Fairness check for the miner comparison: the final table, rerun on real exam dates.

Same students, same events and same 8 discoveries/evaluations as final_table.py, but the passes log keeps the
real assessment dates (no shuffle of the order within a semester). Heuristics Miner builds on directly-follows
relations, which the random within-semester order destroys; this shows whether HM's result comes from the shuffle.
Same-day exams (same case and timestamp) are ordered by concept:name, so the log is fixed.

Run:  python preprocessing/scripts/real_dates_check.py [--source path/to/dtu_enriched_dansk.csv]   (from the project root)
Out:  preprocessing/logs/swt2_E18-20_passes_dates.xes,
      results/tables/real_dates_table.csv|md,
      results/nets/swt2_E18-20_dates_imf_<t>.pnml|png, results/nets/swt2_E18-20_dates_hm_<t>.pnml|png
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse
import os
import time
import warnings

import numpy as np
import pandas as pd
import pm4py

import final_table as ft
import two_semester_plans as tsp

warnings.filterwarnings("ignore")

DATES_NAME = "swt2_E18-20_passes_dates.xes"
TABLE_STEM = "real_dates_table"


def main():
    ap = argparse.ArgumentParser(description="Final model-quality table rerun on real exam dates (E2018-E2020).")
    ap.add_argument("--source", default=tsp.SOURCE,
                    help="dtu_enriched_dansk.csv (default: two_semester_plans.SOURCE)")
    args = ap.parse_args()
    tsp.SOURCE = args.source  # load_source() reads this module global

    src = tsp.load_source()

    # Same filters and construction as final_table.main(), but no tsp.shuffled: real time:timestamp is kept.
    g = src[src["cohort"].isin(ft.COHORTS) & src["code"].isin(ft.CODES) & (src["semester_no"] <= ft.SEM_MAX)]
    attempts = tsp.to_log(g, tsp.GROUP_LABELS["E17-20"])
    passes = attempts[attempts["passed"]].drop_duplicates(["case:concept:name", "concept:name"])
    passes = passes.sort_values(["case:concept:name", "time:timestamp", "concept:name"]).reset_index(drop=True)

    # Same-day ties: events that share a case and a timestamp with another event.
    tied = passes.duplicated(["case:concept:name", "time:timestamp"], keep=False)
    tie_events = int(tied.sum())
    tie_students = int(passes.loc[tied, "case:concept:name"].nunique())
    tie_pairs = int(passes.loc[tied].groupby(["case:concept:name", "time:timestamp"]).ngroups)

    n_students = passes["case:concept:name"].nunique()
    n_events = len(passes)
    n_variants = len(pm4py.get_variants(passes))
    n_labels = passes["concept:name"].nunique()

    os.makedirs(tsp.VIEWS, exist_ok=True)
    dates_path = os.path.join(tsp.VIEWS, DATES_NAME)
    pm4py.write_xes(passes, dates_path)

    counts = [
        f"Students in passes log (real dates): {n_students}",
        f"Passes log (real dates): {n_events} events, {n_variants} variants, {n_labels} activity labels",
        f"Same-day ties: {tie_events} events of {tie_students} students share a case and timestamp "
        f"({tie_pairs} student-day groups)",
    ]
    print("\n".join(counts))

    configs = [("IMf (noise)", t, f"swt2_E18-20_dates_imf_{t:.1f}",
                lambda t=t: pm4py.discover_petri_net_inductive(passes, noise_threshold=t))
               for t in ft.IMF_NOISE]
    configs += [("HM (dependency)", t, f"swt2_E18-20_dates_hm_{t:.1f}",
                 lambda t=t: pm4py.discover_petri_net_heuristics(passes, dependency_threshold=t))
                for t in ft.HM_DEPENDENCY]

    rows = []
    for miner, t, stem, discover in configs:
        net, im, fm = discover()
        ft.save_net(net, im, fm, stem)
        row = {"miner": miner, "threshold": t}
        row.update(ft.net_size(net))
        t0 = time.time()
        try:
            row.update(ft.evaluate(passes, net, im, fm))
            note = ""
        except Exception as exc:
            row.update({m: np.nan for m in ft.METRICS + ["sound"]})
            note = f"{type(exc).__name__}: {exc}"
        row["eval_sec"] = round(time.time() - t0, 1)
        row["note"] = note
        rows.append(row)
        print(f"  {miner:18s} {t:.1f}: fit={ft.fmt(row['fitness'])} fitting={ft.fmt(row['% fitting traces'])} "
              f"prec={ft.fmt(row['precision'])} gen={ft.fmt(row['generalization'])} simp={ft.fmt(row['simplicity'])} "
              f"({row['eval_sec']}s) {note}")

    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(tsp.TABLES, TABLE_STEM + ".csv"), index=False)

    cols = ["miner", "threshold", *ft.METRICS, "sound", "places", "transitions", "silent", "arcs", "note"]
    md = table[cols].copy()
    for c in ft.METRICS:
        md[c] = md[c].map(ft.fmt)
    md["threshold"] = md["threshold"].map(lambda v: f"{v:.1f}")
    md["note"] = md["note"].map(lambda s: str(s).replace("|", "/").replace("\n", " "))
    header = [
        "# Real exam dates check: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        f"- Log: `preprocessing/logs/{DATES_NAME}` (passes log with real exam dates; all models discovered and evaluated on it)",
        f"- Students in passes log: {n_students}",
        f"- Passes log: {n_events} events, {n_variants} variants, {n_labels} activity labels",
        f"- Same-day ties: {tie_events} events of {tie_students} students share a case and timestamp "
        f"({tie_pairs} student-day groups); tied events are ordered by concept:name",
        "- Same students and events as `final_table.md`; only the order within a semester differs "
        "(real exam dates instead of a random order).",
        "- Fitness and precision are alignment-based; generalization is token-based.",
        "- Threshold: noise_threshold for IMf, dependency_threshold for HM.",
        "- sound = WF-net soundness (pm4py.check_soundness)",
        "",
    ]
    text = "\n".join(header) + "\n" + ft.md_table(cols, md)
    with open(os.path.join(tsp.TABLES, TABLE_STEM + ".md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
