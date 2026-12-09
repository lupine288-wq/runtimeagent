#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$root_dir/config.sh"
source "$root_dir/runner_common.sh"

module_id=${1:-2088}
version=${2:-0}
repeats=${3:-100}

if [ "$version" != 0 ]; then
    echo "This minimal runner supports v0 only because experiment_subjects.csv only contains v0_sha." >&2
    exit 2
fi

if ! [[ "$module_id" =~ ^[0-9]+$ ]] || ! [[ "$repeats" =~ ^[0-9]+$ ]] || [ "$repeats" -lt 1 ]; then
    echo "usage: bash run_random_same_version_100.sh [module_id] [0] [repeats]" >&2
    exit 2
fi

load_subject "$module_id" "$version" || exit 1

runs_dir="$root_dir/runs/$module_id/$version"
orders_dir="$root_dir/orders/$module_id/$version"
work_dir="$root_dir/workspaces/$module_id/$version"
test_list="$runs_dir/test_list.txt"
flaky_csv="$root_dir/data/idoft_flaky_tests.csv"

mkdir -p "$runs_dir" "$orders_dir" "$work_dir"

imported_prev_runs=0
if [ "${USE_PREV_RUNS:-1}" = 1 ] && [ -d "${PREV_RUNS_DIR:-$root_dir/prev_runs}/$module_id/$version" ]; then
    echo "Importing copied random runs from ${PREV_RUNS_DIR:-$root_dir/prev_runs}/$module_id/$version"
    bash "$root_dir/import_copied_random_runs.sh" "$module_id" "$version" "$repeats" "${PREV_RUNS_DIR:-$root_dir/prev_runs}/$module_id/$version" --force || exit 1
    imported_prev_runs=1
fi

pass_count=$(find "$runs_dir" -path '*/run_1/status' -type f -exec sh -c 'test "$(head -1 "$1")" = PASS' sh {} \; -print 2>/dev/null | wc -l | tr -d ' ')
if [ "$pass_count" -lt "$repeats" ]; then
    ensure_image || exit 1
fi

if [ ! -s "$test_list" ]; then
    echo "Preparing $module_id v0 ($slug :: $module @ $sha)"
    docker_run_subject "$work_dir" "$runs_dir" || exit 1
fi

if [ ! -s "$test_list" ]; then
    echo "prepare did not create $test_list" >&2
    exit 1
fi

if [ "$imported_prev_runs" -ne 1 ]; then
    python3 "$root_dir/scripts/filter_known_flaky.py" "$slug" "$test_list" "$flaky_csv" || exit 1
fi

seed_patched_surefire "$work_dir"

test_count=$(wc -l < "$test_list" | tr -d ' ')

for order_num in $(seq 1 "$repeats"); do
    order_name="random_$order_num"
    order_file="$orders_dir/$order_name.txt"
    order_count=0
    [ -s "$order_file" ] && order_count=$(wc -l < "$order_file" | tr -d ' ')

    if [ ! -s "$order_file" ] || [ "$order_count" != "$test_count" ]; then
        echo "Generating random order $order_num/$repeats: $order_file"
        python3 "$root_dir/scripts/generate_random_order.py" "$test_list" "$order_file" "$RANDOM_SEED:$order_num" || exit 1
    fi
    python3 "$root_dir/scripts/validate_order.py" "$test_list" "$order_file" || exit 1

    out_dir="$runs_dir/order_$order_name/run_1"
    status_file="$out_dir/status"

    if [ -f "$status_file" ] && [ "$(head -1 "$status_file")" = PASS ]; then
        echo "skip random order $order_num/$repeats PASS"
        continue
    fi

    mkdir -p "$out_dir"
    echo "run random order $order_num/$repeats"
    docker_run_subject "$work_dir" "$out_dir" "$order_file" > "$out_dir/run_order.log" 2>&1 || true

    status=NOT_RUN
    [ -f "$status_file" ] && status=$(head -1 "$status_file")
    echo "$status -> $out_dir"
    [ "$status" = PASS ] || exit 1
done
