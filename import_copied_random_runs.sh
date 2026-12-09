#!/bin/bash

set -o pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

module_id=${1:?usage: bash import_copied_random_runs.sh <module_id> <version> [repeats] [source_dir] [--force]}
version=${2:?usage: bash import_copied_random_runs.sh <module_id> <version> [repeats] [source_dir] [--force]}
repeats=${3:-100}
source_dir=${4:-}
force=${5:-}

args=("$module_id" "$version" "--root" "$root_dir" "--repeats" "$repeats")
[ -n "$source_dir" ] && args+=("--source" "$source_dir")
[ "$force" = "--force" ] && args+=("--force")

python3 "$root_dir/scripts/import_copied_random_runs.py" "${args[@]}"
