# scripts

Run from `Person_2/` in the order given in the root README (Rerun section): later scripts read logs that earlier
ones write. `two_semester_plans.py`, `final_table.py`, `real_dates_check.py`, `attempts_all_log.py`,
`failed_followup.py` and `exam_inactivity.py` read the raw `preprocessing/data/dtu_enriched_dansk.csv` (all but the
first take `--source` for another path); `semester_patterns.py`, `filter_effect.py`, `reference_net_eval.py` and
`declare_plan_check.py` read generated logs from `preprocessing/logs/`. All paths are set in `two_semester_plans.py`
relative to the script location, so outputs always land in `preprocessing/logs/` and `results/`.

- `two_semester_plans.py`: log selection (E17-18, E19-20, merged E17-20). Also holds the shared paths and course
  definitions imported by the other scripts. Writes `logs/swt2_<group>_*.xes`, `tables/two_semester_table.md`, `nets/log_selection/`.
- `final_table.py`: final log and the 8 discovered nets (IMf 0.0-0.4, HM 0.5-0.9); the table of fitness, precision,
  generalization and simplicity. Writes `logs/swt2_E18-20_attempts.xes`, `logs/swt2_E18-20_semester_shuffled.xes`,
  `tables/final_table`, `tables/late_courses`, `nets/swt2_E18-20_*`.
- `real_dates_check.py`: the same 8 discoveries on real exam dates (no shuffle). Writes `logs/swt2_E18-20_passes_dates.xes`,
  `tables/real_dates_table`, `nets/swt2_E18-20_dates_*`.
- `semester_patterns.py`: which plan courses each student passed in which semester. Writes `tables/semester_patterns`.
- `attempts_all_log.py`: attempts logs, with and without off-plan courses. Writes `logs/swt2_E18-20_attempts_*.xes`,
  `tables/offplan_courses`.
- `filter_effect.py`: the main model on four logs with progressively fewer filters. Writes `tables/filter_effect`.
- `reference_net_eval.py`: the reference net (hand-made study-plan net) on the final logs. Writes `tables/reference_net_table`.
- `declare_plan_check.py`: Declare precedence and response rules between the plan courses. Writes `tables/declare_plan_rules`.
- `failed_followup.py`: what happens after each failed plan attempt. Writes `tables/failed_followup`, `tables/failed_followup_by_type.csv`.
- `exam_inactivity.py`: exam inactivity for E2018-E2019 and the last failed exam per course. Writes `tables/exam_inactivity`,
  `tables/inactive_last_failed`.
