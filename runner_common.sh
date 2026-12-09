#!/bin/bash

set -o pipefail

root_dir=${root_dir:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
subjects_csv="$root_dir/data/experiment_subjects.csv"
otog_tool_dir="$root_dir/otog_tool"

load_subject() {
    local module_id=$1
    local version=$2

    if [ "$version" != 0 ]; then
        echo "This minimal runner supports v0 only because experiment_subjects.csv only contains v0_sha." >&2
        return 2
    fi

    row=$(awk -F, -v m="$module_id" 'NR > 1 && $1 == m { print; found = 1; exit } END { exit found ? 0 : 1 }' "$subjects_csv") || {
        echo "module $module_id not found in $subjects_csv" >&2
        return 1
    }

    IFS=, read -r _module_id slug module _intake _versions _pass sha image _tests _seconds <<< "$row"
}

ensure_image() {
    OTOG_ENGINE=${OTOG_ENGINE:-docker} bash -c '
        source "$1/lib.sh"
        require_engine || exit 1
        image=$(image_for_project "$2")
        engine_image_exists "$image" || {
            echo "missing OTOG image $image -- run: cd $1 && bash setup.sh ${OTOG_ENGINE:-docker}" >&2
            exit 1
        }
        [ -d "$1/dependency" ] || {
            echo "missing OTOG dependency repo -- run: cd $1 && bash setup.sh ${OTOG_ENGINE:-docker}" >&2
            exit 1
        }
    ' _ "$otog_tool_dir" "$slug"
}

seed_patched_surefire() {
    :
}

docker_run_subject() {
    local _work_dir=$1
    local out_dir=$2
    local order_arg=${3:-}

    OTOG_ENGINE=${OTOG_ENGINE:-docker} VERSION=0 \
        bash "$otog_tool_dir/run_once.sh" "$slug" "$module" "$sha" "$out_dir" "$order_arg" false
}
