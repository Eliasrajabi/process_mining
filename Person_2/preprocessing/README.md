# preprocessing

Everything that produces the results in `results/`: the scripts, the raw data (not in the repo), the generated
event logs and the reference net.

- `scripts/`: the pipeline. Run from the `Person_2/` folder; see the README in `scripts/` and the Rerun section of the
  root README.
- `data/`: the raw exam data, placed here by hand. Never committed or edited.
- `logs/`: generated `.xes` event logs, written by the scripts. Gitignored (student-level records).
- `reference_net/`: hand-made Petri net of the two-semester study plan, a read-only input.
