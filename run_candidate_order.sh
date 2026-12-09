#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$root_dir/runner_common.sh"

module_id=${1:?usage: bash run_candidate_order.sh <module_id> <version> <order_file> [label]}
version=${2:?usage: bash run_candidate_order.sh <module_id> <version> <order_file> [label]}
order_file=${3:?usage: bash run_candidate_order.sh <module_id> <version> <order_file> [label]}
label=${4:-$(basename "$order_file" .txt)}

if [ ! -s "$order_file" ]; then
    echo "missing order file: $order_file" >&2
    exit 1
fi
order_file=$(cd "$(dirname "$order_file")" && pwd)/$(basename "$order_file")

load_subject "$module_id" "$version" || exit 1
ensure_image || exit 1

work_dir="$root_dir/workspaces/$module_id/$version"
test_list="$root_dir/runs/$module_id/$version/test_list.txt"
run_output_base=${RUN_OUTPUT_BASE:-"$root_dir/agent_runs/${AGENT_KIND:-agent}"}
if [ -n "${RUN_OUTPUT_DIR:-}" ]; then
    out_dir="$RUN_OUTPUT_DIR/order_$label/run_1"
else
    out_dir="$run_output_base/$module_id/$version/order_$label/run_1"
fi
mkdir -p "$work_dir" "$out_dir"
seed_patched_surefire "$work_dir"

python3 "$root_dir/scripts/validate_order.py" "$test_list" "$order_file" || exit 1

docker_run_subject "$work_dir" "$out_dir" "$order_file" > "$out_dir/run_order.log" 2>&1 || true

if [ -n "${AGENT_FEEDBACK_DIR:-}" ]; then
    python3 "$root_dir/scripts/summarize_candidate_run.py" "$out_dir" "$label" "$AGENT_FEEDBACK_DIR" || true
fi

status=NOT_RUN
[ -f "$out_dir/status" ] && status=$(head -1 "$out_dir/status")
if [ -f "$out_dir/wall_time.txt" ]; then
    seconds=$(awk '{ printf "%.6f", $2 - $1 }' "$out_dir/wall_time.txt")
    echo "Candidate order '$label' runtime was ${seconds}s."
fi
[ "$status" = PASS ]
