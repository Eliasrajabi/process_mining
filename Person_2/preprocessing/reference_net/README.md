# reference_net

`petrinet.pnml`: a hand-made Petri net of the two-semester study plan of Softwareteknologi ing.prof.bach., made by a
teammate. It is a read-only input: do not edit it.

- Read by `preprocessing/scripts/reference_net_eval.py`, which evaluates it on the final logs. Its three milestone transitions
  (Start, Semester 1 completed, Semester 2 completed) have no events in the log, so the script makes them silent in a copy.
- Read by the notebook `results/rq2_results.ipynb` (the reference net's picture and metrics).
