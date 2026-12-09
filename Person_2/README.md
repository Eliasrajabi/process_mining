# DTU study trajectories: discovery and model evaluation (RQ2/RQ4)

Inductive Miner and Heuristics Miner (pm4py) on the Softwareteknologi ing.prof.bach. log: cohorts E2018–E2020,
semesters 1–2, the 10 plan courses. Several noise thresholds, one table with fitness, precision, generalization and
simplicity.

## Quick start (Docker)

1. Put `dtu_enriched_dansk.csv` in `preprocessing/data/`.
2. From `Person_2/`, run `docker compose up --build`. It takes about 5–10 minutes; the first build downloads packages.
3. Open `results/rq2_results.html` (charts, the final table, nets). All tables are in `results/tables/`; the `.md`
   files are readable in any text editor or on GitHub.

Without Docker, follow "Rerun" below.

## Layout

```
Person_2/
├── README.md, requirements.txt, .gitignore
├── run_all.sh, Dockerfile, docker-compose.yml   one-command pipeline (see "Quick start" and "Rerun")
├── preprocessing/           HOW THE RESULTS ARE MADE
│   ├── scripts/             the pipeline (see "Rerun" below)
│   ├── data/                raw source data (not in the repo)
│   ├── logs/                generated event logs (.xes), gitignored
│   └── reference_net/       hand-made Petri net of the two-semester study plan (petrinet.pnml)
└── results/                 OUTPUTS FOR THE REPORT AND THE SLIDES
    ├── rq2_results.ipynb    charts of the final table, nets and process trees (writes figures/)
    ├── tables/              result tables (.csv, .md with notes), generated, gitignored
    ├── nets/                discovered Petri nets (.pnml + .png), generated, gitignored;
    │                        log_selection/ = nets for choosing the log
    └── figures/             charts (.png), process trees (.svg), generated, gitignored
```

## Not in this repo

- **Raw data.** Put `dtu_enriched_dansk.csv` from the group drive in `preprocessing/data/`. It holds student records
  (127 MB) and is never committed.
- **Generated outputs.** All logs, tables, nets and figures are made by the rerun below. They are gitignored because
  the logs hold student-level records. Only the README.md of each folder is tracked.

## Rerun

Run from `Person_2/`. Needs `preprocessing/data/dtu_enriched_dansk.csv` and the packages in `requirements.txt`.
Graphviz is needed for the net images.

One-command local alternative: `bash run_all.sh` from `Person_2/` runs the steps below in this order and writes
`results/rq2_results.html`. The Docker route above does the same inside a container.

```
python preprocessing/scripts/two_semester_plans.py   # log selection: E17-18 / E19-20 / merged (+ shared helpers and paths)
python preprocessing/scripts/final_table.py          # final log, 8 nets, final_table, late_courses
python preprocessing/scripts/real_dates_check.py     # same 8 discoveries on real exam dates
python preprocessing/scripts/semester_patterns.py    # semester patterns per student
python preprocessing/scripts/attempts_all_log.py     # attempts logs incl. off-plan courses + offplan_courses
python preprocessing/scripts/filter_effect.py        # IMf 0.2 on logs with fewer filters
python preprocessing/scripts/reference_net_eval.py   # reference net on the same logs
python preprocessing/scripts/declare_plan_check.py   # Declare precedence/response on the passes log (real dates)
python preprocessing/scripts/failed_followup.py      # outcome of each failed plan attempt
python preprocessing/scripts/exam_inactivity.py      # exam inactivity E2018-E2019 + last failed exam
cd results
python -m jupyter nbconvert --to notebook --execute --inplace rq2_results.ipynb
```

## Outputs

| Script / notebook | Writes (under `results/` unless stated) |
|---|---|
| `two_semester_plans.py` | `preprocessing/logs/swt2_<group>_*.xes`; `tables/two_semester_table.md`; `nets/log_selection/swt2_*` |
| `final_table.py` | `preprocessing/logs/swt2_E18-20_attempts.xes`, `swt2_E18-20_semester_shuffled.xes`; `tables/final_table.csv\|md`, `tables/late_courses.csv\|md`; `nets/swt2_E18-20_imf_<t>`, `nets/swt2_E18-20_hm_<t>` (.pnml, .png) |
| `real_dates_check.py` | `preprocessing/logs/swt2_E18-20_passes_dates.xes`; `tables/real_dates_table.csv\|md`; `nets/swt2_E18-20_dates_*` |
| `semester_patterns.py` | `tables/semester_patterns.csv\|md` |
| `attempts_all_log.py` | `preprocessing/logs/swt2_E18-20_attempts_all.xes`, `_attempts_pf.xes`, `_attempts_all_pf.xes`; `tables/offplan_courses.csv\|md` |
| `filter_effect.py` | `tables/filter_effect.csv\|md` |
| `reference_net_eval.py` | `tables/reference_net_table.csv\|md` |
| `declare_plan_check.py` | `tables/declare_plan_rules.csv\|md` |
| `failed_followup.py` | `tables/failed_followup.csv\|md`, `tables/failed_followup_by_type.csv` |
| `exam_inactivity.py` | `tables/exam_inactivity.csv\|md`, `tables/inactive_last_failed.csv\|md` |
| `rq2_results.ipynb` | `figures/fitness_vs_precision.png`, `figures/imf_threshold_sweep.png`, `figures/metrics_per_model.png`, `figures/shuffled_vs_real_dates.png`, `figures/tree_imf_*.svg` |

Seed 42 is fixed, so reruns give the same numbers. Fitness and precision are alignment-based.
We report correlations, not causes; a student who stops appearing in the data has not necessarily dropped out.
