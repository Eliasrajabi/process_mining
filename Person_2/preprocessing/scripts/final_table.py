"""Final model-quality table for the Softwareteknologi first-two-semesters log, cohorts E2018-E2020.

Builds two logs from the 10-label E17-20 course set, semesters 1-2 only: attempts (all attempts,
incl. failed; keeps the passed column) and passes (one passed attempt per student and label, semester
order shuffled with a fixed seed). Discovers Inductive Miner (IMf, noise 0.0-0.4) and Heuristics Miner
(dependency 0.5-0.9) on the passes log and evaluates each of the 8 nets on it: alignment fitness and %
fitting traces, alignment precision, token-based generalization, simplicity and net size. Also writes a
table of courses passed late (semester 3-4) for E2018 and E2019.

Run:  python preprocessing/scripts/final_table.py [--source path/to/dtu_enriched_dansk.csv]   (from the project root)
Out:  preprocessing/logs/swt2_E18-20_attempts.xes, preprocessing/logs/swt2_E18-20_semester_shuffled.xes,
      results/tables/final_table.csv|md, results/tables/late_courses.csv|md,
      results/nets/swt2_E18-20_imf_<t>.pnml|png, results/nets/swt2_E18-20_hm_<t>.pnml|png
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
from pm4py.algo.evaluation.generalization import algorithm as generalization_evaluator
from pm4py.algo.evaluation.simplicity import algorithm as simplicity_evaluator

import two_semester_plans as tsp

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = tsp.TABLES
os.makedirs(RESULTS, exist_ok=True)

COHORTS = ["E2018", "E2019", "E2020"]
LATE_COHORTS = ["E2018", "E2019"]  # E2020: data ends 2021-09-30, only 8 semester-3 rows, so semesters 3-4 are not observable
SEM_MAX = 2
CODES = tsp.GROUPS["E17-20"][1]
LABEL_MAP = {**tsp.LABELS, **tsp.GROUP_LABELS["E17-20"]}
IMF_NOISE = [0.0, 0.1, 0.2, 0.3, 0.4]
HM_DEPENDENCY = [0.5, 0.7, 0.9]
METRICS = ["fitness", "% fitting traces", "precision", "generalization", "simplicity"]
ATTEMPTS_NAME = "swt2_E18-20_attempts.xes"
PASSES_NAME = "swt2_E18-20_semester_shuffled.xes"


def fmt(v):
    return "NaN" if pd.isna(v) else f"{v:.3f}"


def md_table(cols, df):
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(str(v) for v in r) + " |\n" for r in df.itertuples(index=False))
    return head + body


def net_size(net):
    visible = [t for t in net.transitions if t.label is not None]
    return {
        "places": len(net.places),
        "transitions": len(net.transitions),
        "silent": len(net.transitions) - len(visible),
        "arcs": len(net.arcs),
    }


def save_net(net, im, fm, stem):
    os.makedirs(tsp.NETS, exist_ok=True)
    pm4py.write_pnml(net, im, fm, os.path.join(tsp.NETS, stem + ".pnml"))
    if tsp.HAS_GRAPHVIZ:
        pm4py.save_vis_petri_net(net, im, fm, os.path.join(tsp.NETS, stem + ".png"))


def evaluate(passes, net, im, fm):
    fit = pm4py.fitness_alignments(passes, net, im, fm)
    prec = pm4py.precision_alignments(passes, net, im, fm)
    gen = generalization_evaluator.apply(passes, net, im, fm)
    simp = simplicity_evaluator.apply(net)
    sound = bool(pm4py.check_soundness(net, im, fm)[0])
    return {
        "fitness": fit["log_fitness"],
        "% fitting traces": fit["percFitTraces"],
        "precision": prec,
        "generalization": gen,
        "simplicity": simp,
        "sound": sound,
    }


def late_courses(src, attempts):
    """Per label: students (cohort group) not passing it in sem 1-2 and how many passed it in sem 3-4."""
    labels = sorted({LABEL_MAP[c] for c in CODES})
    rows = src[src["code"].isin(CODES)].copy()
    rows["label"] = rows["code"].map(LABEL_MAP)
    early_pass = set(zip(*[rows.loc[(rows["semester_no"] <= SEM_MAX) & rows["passed"], c]
                           for c in ["STUDIENUMMER", "label"]]))
    late_pass = set(zip(*[rows.loc[rows["semester_no"].isin([3, 4]) & rows["passed"], c]
                          for c in ["STUDIENUMMER", "label"]]))

    cohort_of = (attempts[attempts["cohort"].isin(LATE_COHORTS)]
                 .drop_duplicates("case:concept:name").set_index("case:concept:name")["cohort"])
    groups = {
        "E2018-19": set(cohort_of.index),
        "E2018": set(cohort_of[cohort_of == "E2018"].index),
        "E2019": set(cohort_of[cohort_of == "E2019"].index),
    }

    table = []
    for label in labels:
        row = {"course": label}
        for gname, members in groups.items():
            not_passed = [s for s in members if (s, label) not in early_pass]
            passed_late = sum((s, label) in late_pass for s in not_passed)
            n = len(not_passed)
            row[f"{gname} not_passed_sem1_2"] = n
            row[f"{gname} passed_sem3_4"] = passed_late
            row[f"{gname} pct_passed_late"] = round(passed_late / n * 100, 1) if n else np.nan
        table.append(row)
    return pd.DataFrame(table), {g: len(m) for g, m in groups.items()}


def main():
    ap = argparse.ArgumentParser(description="Final model-quality table (SWT first two semesters, E2018-E2020).")
    ap.add_argument("--source", default=tsp.SOURCE,
                    help="dtu_enriched_dansk.csv (default: two_semester_plans.SOURCE)")
    args = ap.parse_args()
    tsp.SOURCE = args.source  # load_source() reads this module global

    src = tsp.load_source()
    n_programme = src.loc[src["cohort"].isin(COHORTS), "STUDIENUMMER"].nunique()

    g = src[src["cohort"].isin(COHORTS) & src["code"].isin(CODES) & (src["semester_no"] <= SEM_MAX)]
    attempts = tsp.to_log(g, tsp.GROUP_LABELS["E17-20"])
    passes = tsp.shuffled(attempts[attempts["passed"]].drop_duplicates(["case:concept:name", "concept:name"]),
                          tsp.SEED)

    os.makedirs(tsp.VIEWS, exist_ok=True)
    pm4py.write_xes(attempts, os.path.join(tsp.VIEWS, ATTEMPTS_NAME))
    pm4py.write_xes(passes, os.path.join(tsp.VIEWS, PASSES_NAME))

    n_att = attempts["case:concept:name"].nunique()
    n_pass = passes["case:concept:name"].nunique()
    n_events = len(passes)
    n_variants = len(pm4py.get_variants(passes))
    n_labels = passes["concept:name"].nunique()
    counts = [
        f"Students in cohorts E2018-E2020 of the programme: {n_programme}",
        f"Students in attempts log: {n_att}",
        f"Students in passes log: {n_pass}",
        f"Passes log: {n_events} events, {n_variants} variants, {n_labels} activity labels",
    ]
    print("\n".join(counts))

    configs = [("IMf (noise)", t, f"swt2_E18-20_imf_{t:.1f}",
                lambda t=t: pm4py.discover_petri_net_inductive(passes, noise_threshold=t))
               for t in IMF_NOISE]
    configs += [("HM (dependency)", t, f"swt2_E18-20_hm_{t:.1f}",
                 lambda t=t: pm4py.discover_petri_net_heuristics(passes, dependency_threshold=t))
                for t in HM_DEPENDENCY]

    rows = []
    for miner, t, stem, discover in configs:
        net, im, fm = discover()
        save_net(net, im, fm, stem)
        row = {"miner": miner, "threshold": t}
        row.update(net_size(net))
        t0 = time.time()
        try:
            row.update(evaluate(passes, net, im, fm))
            note = ""
        except Exception as exc:
            row.update({m: np.nan for m in METRICS + ["sound"]})
            note = f"{type(exc).__name__}: {exc}"
        row["eval_sec"] = round(time.time() - t0, 1)
        row["note"] = note
        rows.append(row)
        print(f"  {miner:18s} {t:.1f}: fit={fmt(row['fitness'])} fitting={fmt(row['% fitting traces'])} "
              f"prec={fmt(row['precision'])} gen={fmt(row['generalization'])} simp={fmt(row['simplicity'])} "
              f"({row['eval_sec']}s) {note}")

    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(RESULTS, "final_table.csv"), index=False)

    cols = ["miner", "threshold", *METRICS, "sound", "places", "transitions", "silent", "arcs", "note"]
    md = table[cols].copy()
    for c in METRICS:
        md[c] = md[c].map(fmt)
    md["threshold"] = md["threshold"].map(lambda v: f"{v:.1f}")
    md["note"] = md["note"].map(lambda s: str(s).replace("|", "/").replace("\n", " "))
    header = [
        "# Final model-quality table: Softwareteknologi ing.prof.bach, semesters 1-2, cohorts E2018-E2020",
        "",
        f"- Log: `preprocessing/logs/{PASSES_NAME}` (passes log; all models discovered and evaluated on it)",
        f"- Attempts log: `preprocessing/logs/{ATTEMPTS_NAME}`",
        f"- Students in cohorts E2018-E2020 of the programme: {n_programme}",
        f"- Students in attempts log: {n_att}",
        f"- Students in passes log: {n_pass}",
        f"- Passes log: {n_events} events, {n_variants} variants, {n_labels} activity labels",
        f"- Seed: {tsp.SEED}",
        "- Fitness and precision are alignment-based; generalization is token-based.",
        "- Threshold: noise_threshold for IMf, dependency_threshold for HM.",
        "- sound = WF-net soundness (pm4py.check_soundness)",
        "",
    ]
    text = "\n".join(header) + "\n" + md_table(cols, md)
    with open(os.path.join(RESULTS, "final_table.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)

    late, pop_sizes = late_courses(src, attempts)
    late.to_csv(os.path.join(RESULTS, "late_courses.csv"), index=False)
    late_cols = list(late.columns)
    late_md = late.copy()
    for c in late_cols[1:]:
        late_md[c] = late_md[c].map(lambda v: "NaN" if pd.isna(v) else (f"{v:.1f}" if "pct_" in c else f"{int(v)}"))
    late_header = [
        "# Courses passed late: Softwareteknologi ing.prof.bach, E2018-E2019",
        "",
        f"- Population: students of E2018 and E2019 in the attempts log (E2018-19: {pop_sizes['E2018-19']}, "
        f"E2018: {pop_sizes['E2018']}, E2019: {pop_sizes['E2019']}). E2020 excluded: the data ends 2021-09-30, so it has only 8 semester-3 rows and semesters 3-4 cannot be observed.",
        "- not_passed_sem1_2: students with no passed attempt of the course in semesters 1-2 "
        "(includes students who never took it in semesters 1-2).",
        "- passed_sem3_4: of those, students with a passed attempt of the course in semester 3 or 4.",
        "- pct_passed_late = passed_sem3_4 / not_passed_sem1_2 * 100.",
        "- Labels follow the E17-20 mapping (62409 and 02322 share one label; 02315/62532 and 02313/62531 too).",
        "",
    ]
    late_text = "\n".join(late_header) + "\n" + md_table(late_cols, late_md)
    with open(os.path.join(RESULTS, "late_courses.md"), "w", encoding="utf-8") as f:
        f.write(late_text)
    print("\n" + late_text)


if __name__ == "__main__":
    main()
