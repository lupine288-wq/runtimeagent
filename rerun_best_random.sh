#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

module_id=${1:?usage: bash rerun_best_random.sh <module_id> [version] [agent_label] [heap]}
version=${2:-0}
agent_label=${3:-manual}
heap=${4:-}

args=("$module_id" "$version" "$agent_label" --root "$root_dir")
[ -n "$heap" ] && args+=(--heap "$heap")

python3 "$root_dir/scripts/rerun_best_random.py" "${args[@]}"
