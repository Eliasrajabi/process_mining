"""How much does the filtering of the final log flatter the main model?

The main model is IMf noise 0.2 on the final log (results/nets/swt2_E18-20_imf_0.2.pnml). It is evaluated with
alignments on four logs. Each row adds one kind of data to the row above:
  1. semester_shuffled  the final log (one passed attempt per plan course, order within a semester shuffled)
  2. passes_dates       the same passes with real exam dates
  3. attempts           all attempts, failed ones included (10 plan labels, one activity per course)
  4. attempts_all       every exam in semesters 1-2, incl. off-plan courses and students with no plan course
Off-plan labels are not in the net, so they show up as log moves in the alignments.

Run:  python preprocessing/scripts/filter_effect.py   (from the project root)
Out:  results/tables/filter_effect.csv|md
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import os
import warnings

import pandas as pd
import pm4py

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LOGS = os.path.join(ROOT, "preprocessing", "logs")
TABLES = os.path.join(ROOT, "results", "tables")
NET = os.path.join(ROOT, "results", "nets", "swt2_E18-20_imf_0.2.pnml")
BASELINE_FITNESS = 0.913  # fitness of the main model on the final (shuffled) log, as in final_table.md

LOG_SPECS = [
    ("semester_shuffled", "swt2_E18-20_semester_shuffled.xes",
     "Baseline: the final log (10 plan courses, one passed attempt per course, order within a semester shuffled)."),
    ("passes_dates", "swt2_E18-20_passes_dates.xes",
     "Real exam dates instead of the shuffled order within a semester (same students and events)."),
    ("attempts", "swt2_E18-20_attempts.xes",
     "All attempts, failed ones included (10 plan labels, one activity per course, so a failed exam looks like a pass). "
     "Adds repeated courses and students with only failed plan attempts."),
    ("attempts_all", "swt2_E18-20_attempts_all.xes",
     "Every exam in semesters 1-2, incl. off-plan courses (log moves for the net) and students with no plan course."),
]


def evaluate(path, net, im, fm):
    log = pm4py.read_xes(path, show_progress_bar=False)
    fit = pm4py.fitness_alignments(log, net, im, fm)
    return {
        "students": int(log["case:concept:name"].nunique()),
        "events": int(len(log)),
        "fitness": float(fit["log_fitness"]),
        "pct": float(fit["percFitTraces"]),
    }


def describe(desc, row, above):
    if above is None:
        return desc
    return (f"{desc} vs row above: students {row['students'] - above['students']:+d}, "
            f"events {row['events'] - above['events']:+d}, fitness {row['fitness'] - above['fitness']:+.3f}, "
            f"% fitting traces {row['pct'] - above['pct']:+.1f} pp.")


def main():
    net, im, fm = pm4py.read_pnml(NET)
    rows, above = [], None
    for name, fname, desc in LOG_SPECS:
        path = os.path.join(LOGS, fname)
        r = evaluate(path, net, im, fm)
        print(f"{name:18s} students={r['students']} events={r['events']} "
              f"fitness={r['fitness']:.3f} % fitting={r['pct']:.1f}")
        rows.append({
            "log": name,
            "students": r["students"],
            "events": r["events"],
            "fitness": round(r["fitness"], 3),
            "% fitting traces": round(r["pct"], 1),
            "adds compared with the row above": describe(desc, r, above),
        })
        above = r

    baseline = rows[0]["fitness"]
    if abs(baseline - BASELINE_FITNESS) > 1e-9:
        raise SystemExit(f"baseline fitness {baseline} != expected {BASELINE_FITNESS}")

    table = pd.DataFrame(rows)
    os.makedirs(TABLES, exist_ok=True)
    table.to_csv(os.path.join(TABLES, "filter_effect.csv"), index=False)

    cols = list(table.columns)
    md = table.copy()
    md["fitness"] = md["fitness"].map(lambda v: f"{v:.3f}")
    md["% fitting traces"] = md["% fitting traces"].map(lambda v: f"{v:.1f}")
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |\n"
                   for r in md.itertuples(index=False))
    header = [
        "# How much does the filtering flatter the model?",
        "",
        "- Model: IMf noise 0.2 on the final log (`results/nets/swt2_E18-20_imf_0.2.pnml`), the same net in every row.",
        "- Logs: `preprocessing/logs/swt2_E18-20_{semester_shuffled,passes_dates,attempts,attempts_all}.xes`.",
        "- Fitness is alignment-based (`pm4py.fitness_alignments`); % fitting traces is the share of traces that fit fully.",
        "- Each row adds one kind of data to the row above. Off-plan labels are not in the net, so they count as log moves.",
        "",
    ]
    text = "\n".join(header) + "\n" + head + body
    with open(os.path.join(TABLES, "filter_effect.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
