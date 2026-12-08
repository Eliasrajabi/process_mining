# logs

Generated `.xes` event logs. They are written by the scripts, not by hand, and they are gitignored because they hold
student-level records. Rerun the scripts to recreate them.

- `swt2_E17-18_*`, `swt2_E19-20_*`, `swt2_E17-20_*`: `attempts` and `semester_shuffled` logs per group, made by
  `two_semester_plans.py` for choosing the log.
- `swt2_E18-20_attempts.xes`, `swt2_E18-20_semester_shuffled.xes`: the final log, made by `final_table.py`.
- `swt2_E18-20_passes_dates.xes`: the final log with real exam dates, made by `real_dates_check.py`.
- `swt2_E18-20_attempts_all.xes`, `swt2_E18-20_attempts_pf.xes`, `swt2_E18-20_attempts_all_pf.xes`: made by `attempts_all_log.py`.
