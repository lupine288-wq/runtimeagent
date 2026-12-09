#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$root_dir/config.sh"
source "$root_dir/runner_common.sh"

module_id=${1:-$MODULE_ID}
version=${2:-$VERSION}

if [ "$version" != 0 ]; then
    echo "Mode 4 compares historical orders by running adapted orders in v0 only." >&2
    exit 2
fi

if [ -z "$AGENT_KIND" ]; then
    echo "AGENT_KIND is required. Use AGENT_KIND=codex or AGENT_KIND=claude." >&2
    exit 2
fi

load_subject "$module_id" "$version" || exit 1
if ! ensure_image; then
    echo "OTOG setup check failed before starting agent; running setup once." >&2
    (cd "$root_dir/otog_tool" && OTOG_SKIP_ORDERS=1 bash setup.sh "${OTOG_ENGINE:-docker}") || exit 1
    ensure_image || exit 1
fi

v0_test_list="$root_dir/runs/$module_id/$version/test_list.txt"
if [ ! -s "$v0_test_list" ]; then
    mkdir -p "$(dirname "$v0_test_list")"
    if [ -s "$root_dir/prev_runs/$module_id/$version/order_1/order.txt" ]; then
        echo "Creating v0 test list from copied v0 order_1 only."
        cp "$root_dir/prev_runs/$module_id/$version/order_1/order.txt" "$v0_test_list"
    elif [ -s "$root_dir/orders/$module_id/$version/random_1.txt" ]; then
        echo "Creating v0 test list from existing random_1 order only."
        cp "$root_dir/orders/$module_id/$version/random_1.txt" "$v0_test_list"
    else
        echo "Missing v0 test list: $v0_test_list" >&2
        echo "Provide runs/$module_id/$version/test_list.txt or prev_runs/$module_id/$version/order_1/order.txt." >&2
        exit 1
    fi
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

range_label="${HISTORICAL_CONTEXT_START}to${HISTORICAL_CONTEXT_END}"
session_dir="$root_dir/agent_sessions/$agent/$module_id/$version/mode4_${range_label}/$(date +%Y%m%d_%H%M%S)"
session_id=$(basename "$session_dir")
orders_dir="$root_dir/agent_orders/$agent/$module_id/$version/mode4_${range_label}/$session_id"
agent_run_dir="$root_dir/agent_runs/$agent/$module_id/$version/mode4_${range_label}/$session_id"
comparison_dir="$root_dir/comparison_runs/$agent/$module_id/$version/mode4_${range_label}/$session_id"
result_dir="$root_dir/results_historical/$module_id/$version/$agent/mode4/$range_label/$session_id"
feedback_dir="$session_dir/candidate_feedback"
mkdir -p "$session_dir" "$orders_dir" "$agent_run_dir" "$comparison_dir" "$feedback_dir" "$result_dir"
: > "$feedback_dir/agent_notes.md"

prepare_json=$(python3 "$root_dir/scripts/historical_mode4.py" prepare \
    --root "$root_dir" \
    --module-id "$module_id" \
    --target-version "$version" \
    --session-dir "$session_dir" \
    --context-start "$HISTORICAL_CONTEXT_START" \
    --context-end "$HISTORICAL_CONTEXT_END" \
    --budget-start "$HISTORICAL_BUDGET_START" \
    --budget-count "$HISTORICAL_BUDGET_COUNT") || exit 1

budget=$(python3 - "$session_dir/historical_mode4.json" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    print(int(float(json.load(handle)["budget_seconds"])))
PY
)
context_csv=$(python3 - "$session_dir/historical_mode4.json" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    print(json.load(handle)["context_csv"])
PY
)
context_versions=$(python3 - "$session_dir/historical_mode4.json" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    print(" ".join(json.load(handle)["context_versions"]))
PY
)

prompt_file="$session_dir/prompt.md"
sed \
    -e "s|{test_list}|$root_dir/runs/$module_id/$version/test_list.txt|g" \
    -e "s|{agent_orders_dir}|$orders_dir|g" \
    -e "s|{agent_feedback_dir}|$feedback_dir|g" \
    -e "s|{historical_context_csv}|$context_csv|g" \
    -e "s|{historical_context_versions}|$context_versions|g" \
    -e "s|{order_adapter}|$root_dir/otog_tool/scripts/order_adapter.py|g" \
    -e "s|{extract_test_list}|$root_dir/otog_tool/scripts/extract_test_list.sh|g" \
    -e "s|{max_agent_orders}|$AGENT_MAX_ORDERS|g" \
    "$root_dir/prompts/find_fastest_order_mode4.md" > "$prompt_file"

echo "Agent: $agent"
echo "Mode: 4"
echo "Command: $command"
echo "Historical context: -$HISTORICAL_CONTEXT_START to -$HISTORICAL_CONTEXT_END"
echo "Historical context CSV: $context_csv"
echo "Budget seconds from historical versions -$HISTORICAL_BUDGET_START to -$((HISTORICAL_BUDGET_START + HISTORICAL_BUDGET_COUNT - 1)): $budget"
echo "Max agent orders: $AGENT_MAX_ORDERS"
echo "Agent token stop: disabled"
echo "Prompt: $prompt_file"
echo "Agent session feedback: $feedback_dir"

export AGENT_KIND="$agent"
export AGENT_FEEDBACK_DIR="$feedback_dir"
export AGENT_MODE=4
export AGENT_VISIBLE_RANDOM_CSV="$context_csv"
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
    echo "Agent stopped at historical-budget time limit."
elif [ "$agent_status" -ne 0 ]; then
    echo "Agent command exited with status $agent_status; summarizing whatever it produced."
fi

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
        echo "Mode 4 time budget reached before measuring more candidate orders."
        break
    fi
    [ -s "$order_file" ] || continue
    label=$(basename "$order_file" .txt)
    echo "Measuring agent-suggested order '$label' within mode 4 budget."
    AGENT_KIND="$agent" AGENT_FEEDBACK_DIR="$feedback_dir" RUN_OUTPUT_DIR="$agent_run_dir" \
        bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$order_file" "$label" || true
    run_dir="$agent_run_dir/order_$label/run_1"
    if [ -f "$run_dir/status" ] && [ -f "$run_dir/wall_time.txt" ]; then
        measured=$((measured + 1))
    fi
    now=$(date +%s)
    elapsed=$((now - agent_started_at))
    if [ "$elapsed" -ge "$budget" ]; then
        echo "Mode 4 time budget reached after measuring '$label'."
        break
    fi
done

python3 - "$session_dir/metadata.json" "$agent_run_dir" "$measured" <<'PY'
import json
import sys
metadata_file, runs_dir, measured = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(metadata_file, encoding="utf-8") as handle:
    metadata = json.load(handle)
metadata["agent_runs_dir"] = runs_dir
metadata["measured_candidate_runs"] = measured
with open(metadata_file, "w", encoding="utf-8") as handle:
    json.dump(metadata, handle, indent=2, sort_keys=True)
    handle.write("\n")
PY

if ! find "$agent_run_dir" -path '*/run_1/status' -type f 2>/dev/null | grep -q .; then
    echo "Agent produced no measured candidate; forcing one valid candidate order."
    fallback_order=$(find "$orders_dir" -maxdepth 1 -type f | sort | head -1)
    if [ -z "$fallback_order" ]; then
        fallback_order="$orders_dir/forced_first_candidate.txt"
        cp "$root_dir/runs/$module_id/$version/test_list.txt" "$fallback_order"
    fi
    AGENT_KIND="$agent" RUN_OUTPUT_DIR="$agent_run_dir" bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$fallback_order" forced_first_candidate || true
fi

historical_best_order=$(python3 - "$session_dir/historical_mode4.json" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    print(json.load(handle)["historical_best_adapted_order_file"])
PY
)
echo "Measuring adapted historical best order once in v0 for mode 4 comparison."
RUN_OUTPUT_DIR="$comparison_dir" AGENT_KIND="$agent" AGENT_FEEDBACK_DIR="" INDEPENDENT_RUNS="${INDEPENDENT_RUNS:-1}" \
    bash "$root_dir/run_candidate_order.sh" "$module_id" "$version" "$historical_best_order" historical_best_v0_rerun || true

python3 "$root_dir/scripts/historical_mode4.py" summary \
    --root "$root_dir" \
    --module-id "$module_id" \
    --target-version "$version" \
    --agent "$agent" \
    --session-dir "$session_dir" \
    --agent-run-dir "$agent_run_dir" \
    --comparison-dir "$comparison_dir" \
    --result-dir "$result_dir" \
    --metadata-file "$session_dir/metadata.json"
