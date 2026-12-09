#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$root_dir/config.sh"
source "$root_dir/runner_common.sh"

if [ "$AGENT_MODE" = 4 ] && [ -z "${RUNTIMEAGENT_MODE4_RUNNING:-}" ]; then
    RUNTIMEAGENT_MODE4_RUNNING=1 exec bash "$root_dir/run_agent_search_mode4.sh" "$@"
fi

module_id=${1:-$MODULE_ID}
version=${2:-$VERSION}
repeats=${3:-$RANDOM_REPEATS}
visible_random_runs=${VISIBLE_RANDOM_RUNS:-90}
heldout_start=$((visible_random_runs + 1))
heldout_count=$((repeats - visible_random_runs))
if [ "$AGENT_MODE" = 2 ] && [ "${AGENT_MAX_ORDERS_DEFAULTED:-0}" = 1 ]; then
    AGENT_MAX_ORDERS=$heldout_count
fi

if [ "$version" != 0 ]; then
    echo "This minimal runner supports v0 only." >&2
    exit 2
fi

load_subject "$module_id" "$version" || exit 1

if [ -z "$AGENT_KIND" ]; then
    echo "AGENT_KIND is required. Use AGENT_KIND=codex or AGENT_KIND=claude." >&2
    exit 2
fi

echo "Ensuring random baseline: $repeats run(s)"
bash "$root_dir/run_random_same_version_100.sh" "$module_id" "$version" "$repeats" || exit 1

if { [ "$AGENT_MODE" = 2 ] || [ "$AGENT_MODE" = 3 ]; } && { [ "$visible_random_runs" -lt 1 ] || [ "$heldout_count" -lt 1 ]; }; then
    echo "Mode $AGENT_MODE requires VISIBLE_RANDOM_RUNS to be between 1 and repeats-1." >&2
    exit 2
fi

if [ "$AGENT_MODE" = 2 ] || [ "$AGENT_MODE" = 3 ]; then
    budget=$(python3 "$root_dir/scripts/summarize_experiment.py" budget_window "$root_dir" "$module_id" "$version" "$heldout_start" "$repeats") || exit 1
else
    budget=$(python3 "$root_dir/scripts/summarize_experiment.py" budget "$root_dir" "$module_id" "$version" "$repeats") || exit 1
fi

agent="$AGENT_KIND"
command="$AGENT_COMMAND"
if [ -z "$command" ]; then
    case "$agent" in
        claude)
            if [ -z "$CLAUDE_BIN" ]; then
                echo "Claude binary not found. Set CLAUDE_BIN=/path/to/claude or CLAUDE_COMMAND='...'" >&2
                exit 1
            fi
            command="$CLAUDE_COMMAND"
            ;;
        codex)
            if [ -z "$CODEX_BIN" ]; then
                echo "Codex binary not found. Set CODEX_BIN=/path/to/codex or CODEX_COMMAND='...'" >&2
                exit 1
            fi
            command="$CODEX_COMMAND"
            ;;
        *) echo "unknown AGENT_KIND: $agent" >&2; exit 2 ;;
    esac
fi

session_dir="$root_dir/agent_sessions/$agent/$module_id/$version/$(date +%Y%m%d_%H%M%S)"
session_id=$(basename "$session_dir")
orders_dir="$root_dir/agent_orders/$agent/$module_id/$version/$session_id"
agent_run_dir="$root_dir/agent_runs/$agent/$module_id/$version/$session_id"
comparison_dir="$root_dir/comparison_runs/$agent/$module_id/$version/$session_id"
result_dir="$root_dir/results/$module_id/$version/$agent/mode${AGENT_MODE}/$session_id"
feedback_dir="$session_dir/candidate_feedback"
mkdir -p "$session_dir" "$orders_dir" "$agent_run_dir" "$comparison_dir" "$feedback_dir" "$result_dir"
: > "$feedback_dir/agent_notes.md"

visible_random_csv=""
prompt_template="$root_dir/prompts/find_fastest_order.md"
if [ "$AGENT_MODE" = 2 ] || [ "$AGENT_MODE" = 3 ]; then
    visible_random_csv="$session_dir/visible_random_first_${visible_random_runs}.csv"
    python3 "$root_dir/scripts/summarize_experiment.py" visible_random "$root_dir" "$module_id" "$version" 1 "$visible_random_runs" "$visible_random_csv" >/dev/null || exit 1
    if [ "$AGENT_MODE" = 3 ]; then
        prompt_template="$root_dir/prompts/find_fastest_order_mode3.md"
    else
        prompt_template="$root_dir/prompts/find_fastest_order_mode2.md"
    fi
fi

prompt_file="$session_dir/prompt.md"
sed \
    -e "s|{test_list}|$root_dir/runs/$module_id/$version/test_list.txt|g" \
    -e "s|{agent_orders_dir}|$orders_dir|g" \
    -e "s|{agent_feedback_dir}|$feedback_dir|g" \
    -e "s|{visible_random_csv}|$visible_random_csv|g" \
    -e "s|{visible_random_count}|$visible_random_runs|g" \
    -e "s|{heldout_start}|$heldout_start|g" \
    -e "s|{heldout_end}|$repeats|g" \
    -e "s|{heldout_count}|$heldout_count|g" \
    -e "s|{run_candidate_script}|$root_dir/run_candidate_order.sh|g" \
    -e "s|{max_agent_orders}|$AGENT_MAX_ORDERS|g" \
    -e "s|{module_id}|$module_id|g" \
    "$prompt_template" > "$prompt_file"

echo "Agent: $agent"
echo "Mode: $AGENT_MODE"
echo "Command: $command"
if [ "$AGENT_MODE" = 2 ] || [ "$AGENT_MODE" = 3 ]; then
    echo "Budget seconds from held-out random runs $heldout_start-$repeats: $budget"
    echo "Visible random context: $visible_random_csv"
else
    echo "Budget seconds from $repeats random baseline run(s): $budget"
fi
if [ "$AGENT_MAX_ORDERS" -gt 0 ] 2>/dev/null; then
    echo "Max agent orders: $AGENT_MAX_ORDERS"
else
    echo "Max agent orders: unlimited"
fi
echo "Agent token stop: disabled"
echo "Prompt: $prompt_file"
echo "Agent session feedback: $feedback_dir"

export AGENT_KIND="$agent"
export AGENT_FEEDBACK_DIR="$feedback_dir"
export AGENT_MODE
export AGENT_VISIBLE_RANDOM_CSV="$visible_random_csv"
export AGENT_RUNS_DIR="$agent_run_dir"
export RUN_OUTPUT_DIR="$agent_run_dir"
export ANTHROPIC_API_KEY
export OPENAI_API_KEY
export AGENT_API_VERSION
export AGENT_MODEL

python3 "$root_dir/scripts/run_agent_with_timeout.py" \
    "$budget" "$command" "$prompt_file" "$session_dir/agent.log" "$session_dir/metadata.json" \
    "$orders_dir" "$AGENT_MAX_ORDERS" "$AGENT_MAX_TOTAL_TOKENS"
agent_status=$?

if [ "$agent_status" -eq 124 ]; then
    echo "Agent stopped at random-baseline time budget."
elif [ "$agent_status" -ne 0 ]; then
    echo "Agent command exited with status $agent_status; summarizing whatever it produced."
fi

if [ "$AGENT_MODE" = 2 ]; then
    session_orders=$(python3 - "$session_dir/metadata.json" <<'PY'
import json
import os
import re
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    metadata = json.load(handle)

def order_key(path):
    name = os.path.splitext(os.path.basename(path))[0]
    match = re.fullmatch(r"candidate_(\d+)", name)
    if match:
        return (0, int(match.group(1)))
    return (1, name)

for path in sorted(metadata.get("generated_order_files", []), key=order_key):
    print(path)
PY
)
    agent_started_at=$(python3 - "$session_dir/metadata.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    print(int(float(json.load(handle).get("started_at") or 0)))
PY
)
    measured=0
    for order_file in $session_orders; do
        [ "$measured" -ge "$AGENT_MAX_ORDERS" ] && break
        now=$(date +%s)
        elapsed=$((now - agent_started_at))
        if [ "$elapsed" -ge "$budget" ]; then
            echo "Mode 2 time budget reached before measuring more candidate orders."
            break
        fi
        [ -s "$order_file" ] || continue
        label=$(basename "$order_file" .txt)
        run_dir="$agent_run_dir/order_$label/run_1"
        current_run=0
        if [ -f "$run_dir/wall_time.txt" ] && [ "$(stat -f %m "$run_dir/wall_time.txt")" -ge "$agent_started_at" ]; then
            current_run=1
        fi
        if [ "$current_run" -ne 1 ]; then
            echo "Measuring agent-suggested order '$label' within mode 2 budget."
            AGENT_KIND="$agent" AGENT_FEEDBACK_DIR="$feedback_dir" RUN_OUTPUT_DIR="$agent_run_dir" bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$order_file" "$label" || true
        fi
        if [ -f "$run_dir/status" ] && [ -f "$run_dir/wall_time.txt" ]; then
            measured=$((measured + 1))
        fi
        now=$(date +%s)
        elapsed=$((now - agent_started_at))
        if [ "$elapsed" -ge "$budget" ]; then
            echo "Mode 2 time budget reached after measuring '$label'."
            break
        fi
    done
    python3 - "$session_dir/metadata.json" "$agent_run_dir" <<'PY'
import json
import os
import sys

metadata_file, runs_dir = sys.argv[1], sys.argv[2]
with open(metadata_file, encoding="utf-8") as handle:
    metadata = json.load(handle)
started_at = float(metadata.get("started_at") or 0)
deadline = started_at + float(metadata.get("budget_seconds") or 0)
measured = 0
if os.path.isdir(runs_dir):
    for dirpath, _dirnames, filenames in os.walk(runs_dir):
        if "status" not in filenames or "wall_time.txt" not in filenames:
            continue
        marker = os.path.join(dirpath, "wall_time.txt")
        try:
            with open(marker, encoding="utf-8") as handle:
                _start, end = handle.read().strip().split()[:2]
            if float(end) >= started_at and (not deadline or float(end) <= deadline):
                measured += 1
        except Exception:
            pass
metadata["measured_candidate_runs"] = measured
with open(metadata_file, "w", encoding="utf-8") as handle:
    json.dump(metadata, handle, indent=2, sort_keys=True)
    handle.write("\n")
PY
fi

if ! find "$agent_run_dir" -path '*/run_1/status' -type f 2>/dev/null | grep -q .; then
    echo "Agent produced no measured candidate; forcing one valid candidate order."
    fallback_order=$(find "$orders_dir" -maxdepth 1 -type f | sort | head -1)
    if [ -z "$fallback_order" ]; then
        fallback_order="$orders_dir/forced_first_candidate.txt"
        cp "$root_dir/runs/$module_id/$version/test_list.txt" "$fallback_order"
    fi
    AGENT_KIND="$agent" RUN_OUTPUT_DIR="$agent_run_dir" bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$fallback_order" forced_first_candidate || true
fi

best_random_order=$(python3 - "$root_dir" "$module_id" "$version" "$repeats" <<'PY'
import os
import sys

root, module_id, version, repeats = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
best = None
for i in range(1, repeats + 1):
    run_dir = os.path.join(root, "runs", module_id, version, f"order_random_{i}", "run_1")
    try:
        with open(os.path.join(run_dir, "status"), encoding="utf-8") as handle:
            if handle.readline().strip() != "PASS":
                continue
        with open(os.path.join(run_dir, "wall_time.txt"), encoding="utf-8") as handle:
            start, end = handle.read().strip().split()[:2]
        seconds = float(end) - float(start)
    except Exception:
        continue
    if best is None or seconds < best[1]:
        best = (i, seconds)
if best is None:
    sys.exit(1)
print(os.path.join(root, "orders", module_id, version, f"random_{best[0]}.txt"))
PY
)
if [ -n "$best_random_order" ]; then
    echo "Measuring best random order once for mode $AGENT_MODE comparison."
    RUN_OUTPUT_DIR="$comparison_dir" AGENT_KIND="$agent" AGENT_FEEDBACK_DIR="" INDEPENDENT_RUNS="${INDEPENDENT_RUNS:-1}" \
        bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$best_random_order" random_best_rerun || true
    random_best_rerun_dir="$comparison_dir/order_random_best_rerun/run_1"
    python3 - "$session_dir/metadata.json" "$random_best_rerun_dir" "$agent_run_dir" <<'PY'
import json
import sys

metadata_file, run_dir, agent_runs_dir = sys.argv[1], sys.argv[2], sys.argv[3]
with open(metadata_file, encoding="utf-8") as handle:
    metadata = json.load(handle)
metadata["random_best_rerun_dir"] = run_dir
metadata["agent_runs_dir"] = agent_runs_dir
with open(metadata_file, "w", encoding="utf-8") as handle:
    json.dump(metadata, handle, indent=2, sort_keys=True)
    handle.write("\n")
PY
fi

python3 "$root_dir/scripts/summarize_experiment.py" summary \
    "$root_dir" "$module_id" "$version" "$repeats" "$agent" \
    "$result_dir/comparison.csv" \
    "$result_dir/summary.csv" \
    "$session_dir/agent.log" "$session_dir/metadata.json"

python3 "$root_dir/scripts/build_results_overview.py" "$root_dir" >/dev/null || true
