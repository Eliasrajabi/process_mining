"""Evaluate the reference net (hand-made study-plan net) on the same logs as final_table.
The reference net is read from 'preprocessing/reference_net/petrinet.pnml' and not changed.
The three milestones (Start, Semester 1/2 completed) have no event in the log, so they are made silent
in a copy. Writes tables/reference_net_table.md/.csv."""
import os, sys, copy
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pandas as pd, pm4py
import final_table as ft, two_semester_plans as tsp

PNML = os.path.join(tsp.ROOT, "preprocessing", "reference_net", "petrinet.pnml")
MILESTONES = {"Start", "Semester 1 completed", "Semester 2 completed"}
LOGS = {"shuffled (final table)": "swt2_E18-20_semester_shuffled.xes",
        "real exam dates": "swt2_E18-20_passes_dates.xes"}

net, im, fm = pm4py.read_pnml(PNML)
net_s, im_s, fm_s = copy.deepcopy((net, im, fm))
for t in net_s.transitions:
    if t.label in MILESTONES: t.label = None
model_labels = {t.label for t in net_s.transitions if t.label}

rows = []
for name, f in LOGS.items():
    log = pm4py.read_xes(os.path.join(tsp.VIEWS, f))
    missing = sorted(set(log["concept:name"]) - model_labels)
    print(f"{name}: {log['case:concept:name'].nunique()} cases; log labels not in model: {missing}")
    rows.append({"log": name, **ft.evaluate(log, net_s, im_s, fm_s), **ft.net_size(net_s)})
df = pd.DataFrame(rows)
df.to_csv(os.path.join(tsp.TABLES, "reference_net_table.csv"), index=False)
cols = [c for c in df.columns]
md = ["# Reference net (hand-made study-plan net) on the final-table logs",
      "", "Net: `preprocessing/reference_net/petrinet.pnml`, milestones made silent. Logs: passes, 10 plan labels, "
      "E2018-E2020, 248 students. Fitness and precision alignment-based; generalization token-based.", "",
      ft.md_table(cols, df)]
open(os.path.join(tsp.TABLES, "reference_net_table.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print(df.to_string(index=False))
