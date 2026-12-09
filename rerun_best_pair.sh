#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

module_id=${1:?usage: bash rerun_best_pair.sh <module_id> <agent> <mode> [version]}
agent=${2:?usage: bash rerun_best_pair.sh <module_id> <agent> <mode> [version]}
mode=${3:?usage: bash rerun_best_pair.sh <module_id> <agent> <mode> [version]}
version=${4:-0}

python3 "$root_dir/scripts/rerun_best_pair.py" "$module_id" "$agent" "$mode" "$version" --root "$root_dir"
