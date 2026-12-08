# tables

Result tables, written by the scripts in `preprocessing/scripts/`. Each table is a `.csv` with the data and a `.md` with
notes. Gitignored; rerun the scripts to recreate them.

- `final_table`: fitness, precision, generalization and simplicity for the 8 nets (the main table). `late_courses`: per plan course, students who did not pass it in semesters 1–2 and how many passed it in semesters 3–4 (E2018–E2019).
- `real_dates_table`: the same 8 nets on real exam dates. `two_semester_table`: log selection (E17-18, E19-20, merged).
- `filter_effect`: the main model (IMf 0.2) on logs with fewer filters. `reference_net_table`: the reference net on the final logs.
- `semester_patterns`: semester patterns per student. `offplan_courses`: courses outside the plan.
- `declare_plan_rules`: Declare precedence and response rules between the plan courses.
- `failed_followup`, `failed_followup_by_type`: outcome of each failed plan attempt.
- `exam_inactivity`, `inactive_last_failed`: exam inactivity for E2018-E2019 and the last failed exam per course.
