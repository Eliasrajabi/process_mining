# nets

Discovered Petri nets (`.pnml` for the model, `.png` for the picture), written by the scripts and read by
`rq2_results.ipynb`. Gitignored; rerun the scripts to recreate them.

- `swt2_E18-20_imf_<t>` and `swt2_E18-20_hm_<t>`: the 8 nets of the final table (Inductive Miner with noise threshold
  t, Heuristics Miner with dependency threshold t), written by `final_table.py`.
- `swt2_E18-20_dates_*`: the same discoveries on real exam dates, written by `real_dates_check.py`.
- `log_selection/`: nets for choosing the log (E17-18, E19-20, merged), created by `two_semester_plans.py`.
