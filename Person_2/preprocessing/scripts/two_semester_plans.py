"""First two semesters of Softwareteknologi (ing.prof.bach.), one plan per cohort group.

The courses per group are the five most common first-attempt courses per semester
in dtu_enriched_dansk.csv (each followed by a drop to <= 9%). Old and new codes of
the same course share one label.

Per group: passed exams in relative semesters 1-2, timestamps coarsened to the
semester with random tie-breaking (seed SEED), then IMf 0.2 / IMf 0.4 / HM 0.9 with
alignment fitness and precision, and cross-conformance (each group's log on the
other group's IMf 0.2 model).

Run:  python preprocessing/scripts/two_semester_plans.py   (from the project root)
Out:  preprocessing/logs/swt2_<group>_{attempts,semester_shuffled}.xes,
      results/tables/two_semester_table.md, results/nets/log_selection/swt2_*.png|pnml
"""
import os
import shutil
import warnings

import numpy as np
import pandas as pd
import pm4py

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REPORT = os.path.join(ROOT, "results")           # outputs for the report and slides
TABLES = os.path.join(REPORT, "tables")
SOURCE = os.path.join(ROOT, "preprocessing", "data", "dtu_enriched_dansk.csv")
VIEWS = os.path.join(ROOT, "preprocessing", "logs")  # generated .xes logs
NETS = os.path.join(REPORT, "nets")
os.makedirs(VIEWS, exist_ok=True)
os.makedirs(NETS, exist_ok=True)

PORTABLE_GV = os.path.expanduser(r"~\tools\Graphviz-16.1.0-win64\bin")
if os.path.isdir(PORTABLE_GV):
    os.environ["PATH"] = PORTABLE_GV + os.pathsep + os.environ["PATH"]
HAS_GRAPHVIZ = shutil.which("dot") is not None

SEED = 42
PASSING = {"2", "4", "7", "10", "12", "BE", "02"}
LABELS = {
    "01901": "01901 Basismat", "01904": "01904 Diskret matematik",
    "02312": "02312 Indledende programmering",
    "02315": "02315/62532 Versionsstyring og testmetoder",
    "62532": "02315/62532 Versionsstyring og testmetoder",
    "02313": "02313/62531 Udviklingsmetoder til IT-systemer",
    "62531": "02313/62531 Udviklingsmetoder til IT-systemer",
    "62577": "62577 Datakommunikation", "02324": "02324 Videregående programmering",
    "02327": "02327 Indledende databaser", "02326": "02326 Algoritmer og datastrukturer",
    "62409": "62409 C programmering for Java programmører",
    "02322": "02322 Maskinnær programmering",
}
GROUPS = {
    "E17-18": (["E2017", "E2018"], ["01901", "01904", "02312", "02315", "02313",
                                    "62577", "02324", "02327", "02326", "62409"]),
    "E19-20": (["E2019", "E2020"], ["01901", "01904", "02312", "02315", "62532", "02313", "62531",
                                    "62577", "02324", "02327", "02326", "02322"]),
    # All four cohorts in one log: 02322 replaced 62409 in the same semester-2 slot.
    "E17-20": (["E2017", "E2018", "E2019", "E2020"],
               ["01901", "01904", "02312", "02315", "62532", "02313", "62531",
                "62577", "02324", "02327", "02326", "62409", "02322"]),
}
# Per-group relabelling; kept out of LABELS so the separate groups stay distinct for cross-conformance.
GROUP_LABELS = {
    "E17-20": {"62409": "62409/02322 C / Maskinnær programmering",
               "02322": "62409/02322 C / Maskinnær programmering"},
}
MINERS = {
    "IMf noise=0.2": lambda log: pm4py.discover_petri_net_inductive(log, noise_threshold=0.2),
    "IMf noise=0.4": lambda log: pm4py.discover_petri_net_inductive(log, noise_threshold=0.4),
    "HM dep=0.9": lambda log: pm4py.discover_petri_net_heuristics(log, dependency_threshold=0.9),
}


def load_source():
    df = pd.read_csv(SOURCE, encoding="utf-8-sig",
                     usecols=["STUDIENUMMER", "UDDANNELSE", "KURSKODE", "KARAKTER", "BEDOEMMELSESDATO"])
    df = df[df["UDDANNELSE"] == "Softwareteknologi, ing.prof.bach."].drop_duplicates()
    date = pd.to_datetime(df["BEDOEMMELSESDATO"])
    autumn = (date.dt.month >= 9) | (date.dt.month <= 2)
    year = date.dt.year - (date.dt.month <= 2).astype(int)
    # Sep-Feb = autumn (E) of that academic year, Mar-Aug = spring (F)
    df["sem_idx"] = year * 2 + autumn.astype(int)
    first = df.groupby("STUDIENUMMER")["sem_idx"].transform("min")
    df["semester_no"] = df["sem_idx"] - first + 1
    df["cohort"] = first.map(lambda s: ("E" if s % 2 else "F") + str(s // 2))
    df["code"] = df["KURSKODE"].astype(str).str.zfill(5)
    df["passed"] = df["KARAKTER"].astype(str).isin(PASSING)
    df["time:timestamp"] = date
    return df


def to_log(df, labels=None):
    log = df.rename(columns={"STUDIENUMMER": "case:concept:name"})
    log["concept:name"] = log["code"].map({**LABELS, **(labels or {})})
    return log[["case:concept:name", "concept:name", "time:timestamp", "code",
                "semester_no", "passed", "cohort"]].sort_values(["case:concept:name", "time:timestamp"])


def shuffled(log, seed):
    log = log.copy()
    log["_tie"] = np.random.default_rng(seed).random(len(log))
    log = log.sort_values(["case:concept:name", "semester_no", "_tie"]).drop(columns="_tie")
    log["time:timestamp"] = pd.Timestamp("2017-01-01") + pd.to_timedelta(
        log.groupby("case:concept:name").cumcount(), unit="D")
    return log


def align(log, net, im, fm):
    fit = pm4py.fitness_alignments(log, net, im, fm)
    return fit["log_fitness"], fit["percFitTraces"], pm4py.precision_alignments(log, net, im, fm)


def main():
    src = load_source()
    rows, logs, models = [], {}, {}
    log_selection = os.path.join(NETS, "log_selection")
    os.makedirs(log_selection, exist_ok=True)
    for group, (cohorts, codes) in GROUPS.items():
        g = src[src["cohort"].isin(cohorts) & src["code"].isin(codes) & (src["semester_no"] <= 2)]
        attempts = to_log(g, GROUP_LABELS.get(group))
        passes = shuffled(attempts[attempts["passed"]].drop_duplicates(["case:concept:name", "concept:name"]), SEED)
        pm4py.write_xes(attempts, os.path.join(VIEWS, f"swt2_{group}_attempts.xes"))
        pm4py.write_xes(passes, os.path.join(VIEWS, f"swt2_{group}_semester_shuffled.xes"))
        logs[group] = passes
        print(f"\n== {group}: {passes['case:concept:name'].nunique()} students, "
              f"{len(passes)} events, {len(pm4py.get_variants(passes))} variants")
        for miner, discover in MINERS.items():
            net, im, fm = discover(passes)
            models[(group, miner)] = (net, im, fm)
            fit, perc, prec = align(passes, net, im, fm)
            rows.append({"log": group, "model": f"{group} {miner}", "fitness": fit,
                         "% fitting traces": perc, "precision": prec})
            print(f"  {miner:14s} fit={fit:.3f} fitting={perc:.1f}% prec={prec:.3f}")
            stem = f"swt2_{group}_{miner.split()[0].lower()}_{miner.split('=')[1]}"
            pm4py.write_pnml(net, im, fm, os.path.join(log_selection, stem + ".pnml"))
            if HAS_GRAPHVIZ:
                pm4py.save_vis_petri_net(net, im, fm, os.path.join(log_selection, stem + ".png"))

    # Cross-conformance: how well does one group's plan explain the other group's students?
    for log_group, model_group in [("E17-18", "E19-20"), ("E19-20", "E17-18")]:
        fit, perc, prec = align(logs[log_group], *models[(model_group, "IMf noise=0.2")])
        rows.append({"log": log_group, "model": f"{model_group} IMf noise=0.2 (cross)",
                     "fitness": fit, "% fitting traces": perc, "precision": prec})
        print(f"  cross: {log_group} log on {model_group} model: fit={fit:.3f} prec={prec:.3f}")

    table = pd.DataFrame(rows)
    md = table.copy()
    for c in ["fitness", "% fitting traces", "precision"]:
        md[c] = md[c].map("{:.3f}".format)
    text = ("| " + " | ".join(md.columns) + " |\n|" + "---|" * len(md.columns) + "\n"
            + "".join("| " + " | ".join(str(v) for v in r) + " |\n" for r in md.values))
    os.makedirs(TABLES, exist_ok=True)
    with open(os.path.join(TABLES, "two_semester_table.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)


if __name__ == "__main__":
    main()
