#!/usr/bin/env bash
# Runs the whole pipeline: the 10 analysis scripts, then the RQ2 notebook as one HTML report.
# Run from anywhere: bash run_all.sh  (or inside the Docker container via docker compose up).
set -euo pipefail

cd "$(dirname "$0")"

DATA="preprocessing/data/dtu_enriched_dansk.csv"
if [ ! -f "$DATA" ]; then
    echo "ERROR: raw data file not found: $DATA"
    echo "Put dtu_enriched_dansk.csv (from the group drive) in preprocessing/data/ and run again."
    exit 1
fi

SCRIPTS=(
    "preprocessing/scripts/two_semester_plans.py"
    "preprocessing/scripts/final_table.py"
    "preprocessing/scripts/real_dates_check.py"
    "preprocessing/scripts/semester_patterns.py"
    "preprocessing/scripts/attempts_all_log.py"
    "preprocessing/scripts/filter_effect.py"
    "preprocessing/scripts/reference_net_eval.py"
    "preprocessing/scripts/declare_plan_check.py"
    "preprocessing/scripts/failed_followup.py"
    "preprocessing/scripts/exam_inactivity.py"
)

step=0
total=$(( ${#SCRIPTS[@]} + 1 ))
for script in "${SCRIPTS[@]}"; do
    step=$(( step + 1 ))
    echo "=============================================================="
    echo "[$step/$total] python $script"
    echo "=============================================================="
    python "$script"
done

step=$(( step + 1 ))
echo "=============================================================="
echo "[$step/$total] RQ2 notebook -> results/rq2_results.html"
echo "=============================================================="
cd results
python -m jupyter nbconvert --to html --execute rq2_results.ipynb --output rq2_results.html
cd ..

echo "=============================================================="
echo "Done. Outputs:"
echo "  results/rq2_results.html   (report: charts, final table, nets)"
echo "  results/tables/            (result tables, .csv and .md)"
echo "  results/nets/              (discovered Petri nets, .pnml and .png)"
echo "  results/figures/           (charts and process trees)"
echo "  preprocessing/logs/        (generated event logs, .xes)"
echo "=============================================================="
