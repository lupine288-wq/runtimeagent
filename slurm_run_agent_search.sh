#!/bin/bash
#SBATCH --job-name=runtimeagent
#SBATCH --partition=normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=6
#SBATCH --mem=24G
#SBATCH --requeue
#SBATCH --constraint=amd
#SBATCH --exclude=amd045
#SBATCH --time=72:00:00
#
# usage: bash slurm_run_agent_search.sh [--sequential|--list] [agents] [modes] [modules] [version]
# e.g.   bash slurm_run_agent_search.sh claude 2 1122
#        bash slurm_run_agent_search.sh claude "1 2 3" "3323 1122 1117"
#        bash slurm_run_agent_search.sh --sequential claude "2 3 1" 3323
#        bash slurm_run_agent_search.sh --list claude "2 3" "3323 1122"
#
# By default, submits one Slurm job per agent/mode/module. With --sequential,
# submits one Slurm job per agent/module and runs the modes in order after one
# random baseline. The job runs the same
# run_agent_search.sh pipeline locally used by runtimeagent, with OTOG's
# Hopper-style Apptainer engine and one isolated workspace per job.

set -o pipefail

root_dir=${RUNTIMEAGENT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
source "$root_dir/config.sh"
[ -f "$root_dir/config_hopper.sh" ] && source "$root_dir/config_hopper.sh"

mode=feed
if [ "${1:-}" = job ]; then
    mode=job
    shift
fi
if [ "${1:-}" = seqjob ]; then
    mode=seqjob
    shift
fi
if [ "${1:-}" = --sequential ]; then
    mode=sequential
    shift
fi
if [ "${1:-}" = --list ]; then
    mode=list
    shift
fi

agents=${1:-$HOPPER_AGENT}
modes=${2:-$HOPPER_MODES}
modules=${3:-}
version=${4:-$HOPPER_VERSION}

if [ "$mode" != job ] && [ "$mode" != seqjob ] && [ -z "$modules" ]; then
    echo "usage: bash slurm_run_agent_search.sh [--sequential|--list] [agents] [modes] <modules> [version]" >&2
    exit 2
fi

job_name() {
    local agent=$1 mode=$2 module=$3 version=$4
    echo "ra_${agent}_m${mode}_${module}_v${version}"
}

seq_job_name() {
    local agent=$1 module=$2 version=$3
    echo "ra_${agent}_seq_${module}_v${version}"
}

work_items() {
    local agent mode_name module
    for agent in $agents; do
        for mode_name in $modes; do
            for module in $modules; do
                echo "$agent $mode_name $module $version"
            done
        done
    done
}

submit_job() {
    local agent=$1 mode_name=$2 module=$3 version=$4
    mkdir -p "$root_dir/slurm_logs"
    sbatch --parsable \
        --job-name="$(job_name "$agent" "$mode_name" "$module" "$version")" \
        --time="$HOPPER_TIME" \
        --chdir="$root_dir" \
        --output="$root_dir/slurm_logs/%x.%j.out" \
        --export="ALL,RUNTIMEAGENT_DIR=$root_dir,AGENT_KIND=$agent,AGENT_MODE=$mode_name,MODULE_ID=$module,VERSION=$version,OTOG_ENGINE=apptainer,OTOG_MAVEN_HEAP=$OTOG_MAVEN_HEAP,OTOG_JVM_HEAP=$OTOG_JVM_HEAP,OTOG_JVM_MAX_RAM=$OTOG_JVM_MAX_RAM" \
        "$root_dir/slurm_run_agent_search.sh" job "$agent" "$mode_name" "$module" "$version"
}

submit_seq_job() {
    local agent=$1 module=$2 version=$3
    mkdir -p "$root_dir/slurm_logs"
    sbatch --parsable \
        --job-name="$(seq_job_name "$agent" "$module" "$version")" \
        --time="$HOPPER_TIME" \
        --chdir="$root_dir" \
        --output="$root_dir/slurm_logs/%x.%j.out" \
        --export="ALL,RUNTIMEAGENT_DIR=$root_dir,AGENT_KIND=$agent,MODULE_ID=$module,VERSION=$version,OTOG_ENGINE=apptainer,OTOG_MAVEN_HEAP=$OTOG_MAVEN_HEAP,OTOG_JVM_HEAP=$OTOG_JVM_HEAP,OTOG_JVM_MAX_RAM=$OTOG_JVM_MAX_RAM" \
        "$root_dir/slurm_run_agent_search.sh" seqjob "$agent" "$modes" "$module" "$version"
}

queued_names() {
    squeue -u "$USER" -h -o '%j' 2>/dev/null | grep '^ra_'
}

in_flight() {
    queued_names | grep -c .
}

feed() {
    local agent mode_name module version_here name submitted=0
    mkdir -p "$root_dir/slurm_logs"
    while read -r agent mode_name module version_here; do
        [ -e "$root_dir/STOP" ] && { echo "STOP present -- stopping after $submitted submissions"; break; }
        name=$(job_name "$agent" "$mode_name" "$module" "$version_here")
        queued_names | grep -qxF "$name" && continue
        while [ "$(in_flight)" -ge "$HOPPER_MAX_JOBS" ]; do sleep 60; done
        submit_job "$agent" "$mode_name" "$module" "$version_here" >/dev/null && submitted=$((submitted + 1))
    done
    echo "submitted $submitted runtimeagent job(s)"
}

load_hopper_modules() {
    module load git 2>/dev/null
    module load apptainer/1.4.1 2>/dev/null || module load apptainer 2>/dev/null \
        || module load singularity 2>/dev/null
}

ensure_hopper_setup() {
    local lock_dir="$root_dir/otog_tool/.setup_apptainer.lock"
    local setup_tmp="$root_dir/workspaces/tmp_setup_${SLURM_JOB_ID:-$$}"
    local waited=0

    mkdir -p "$setup_tmp" || return 1
    while ! mkdir "$lock_dir" 2>/dev/null; do
        waited=$((waited + 1))
        echo "waiting for another setup.sh apptainer run ($waited minute(s))"
        sleep 60
    done
    (
        export TMPDIR="$setup_tmp"
        cd "$root_dir/otog_tool" || exit 1
        OTOG_ENGINE=apptainer bash setup.sh apptainer
    )
    local rc=$?
    rmdir "$lock_dir" 2>/dev/null || true
    rm -rf "$setup_tmp"
    return $rc
}

run_job() {
    local agent=$1 mode_name=$2 module=$3 version_here=$4

    load_hopper_modules
    cd "$root_dir" || exit 1
    ensure_hopper_setup || exit 1

    export AGENT_KIND="$agent"
    export AGENT_MODE="$mode_name"
    export MODULE_ID="$module"
    export VERSION="$version_here"
    export OTOG_ENGINE=apptainer
    export OTOG_WORKSPACE_ROOT="$root_dir/workspaces/job_${SLURM_JOB_ID:-$$}"

    echo "runtimeagent job: agent=$AGENT_KIND mode=$AGENT_MODE module=$MODULE_ID version=$VERSION node=$(hostname)"
    bash "$root_dir/run_agent_search.sh" "$MODULE_ID" "$VERSION" "$RANDOM_REPEATS"
    rc=$?
    rm -rf "$OTOG_WORKSPACE_ROOT"
    exit $rc
}

run_seq_job() {
    local agent=$1 mode_list=$2 module=$3 version_here=$4
    local mode_name rc

    load_hopper_modules
    cd "$root_dir" || exit 1
    ensure_hopper_setup || exit 1

    export AGENT_KIND="$agent"
    export MODULE_ID="$module"
    export VERSION="$version_here"
    export OTOG_ENGINE=apptainer
    export OTOG_WORKSPACE_ROOT="$root_dir/workspaces/job_${SLURM_JOB_ID:-$$}"

    echo "runtimeagent sequential job: agent=$AGENT_KIND modes=$mode_list module=$MODULE_ID version=$VERSION node=$(hostname)"
    bash "$root_dir/run_random_same_version_100.sh" "$MODULE_ID" "$VERSION" "$RANDOM_REPEATS" || {
        rc=$?
        rm -rf "$OTOG_WORKSPACE_ROOT"
        exit $rc
    }

    for mode_name in $mode_list; do
        export AGENT_MODE="$mode_name"
        echo "runtimeagent sequential step: mode=$AGENT_MODE module=$MODULE_ID"
        bash "$root_dir/run_agent_search.sh" "$MODULE_ID" "$VERSION" "$RANDOM_REPEATS" || {
            rc=$?
            rm -rf "$OTOG_WORKSPACE_ROOT"
            exit $rc
        }
    done
    rm -rf "$OTOG_WORKSPACE_ROOT"
}

feed_sequential() {
    local agent module name submitted=0
    mkdir -p "$root_dir/slurm_logs"
    for agent in $agents; do
        for module in $modules; do
            [ -e "$root_dir/STOP" ] && { echo "STOP present -- stopping after $submitted submissions"; break; }
            name=$(seq_job_name "$agent" "$module" "$version")
            queued_names | grep -qxF "$name" && continue
            while [ "$(in_flight)" -ge "$HOPPER_MAX_JOBS" ]; do sleep 60; done
            submit_seq_job "$agent" "$module" "$version" >/dev/null && submitted=$((submitted + 1))
        done
    done
    echo "submitted $submitted sequential runtimeagent job(s)"
}

if [ "$mode" = job ]; then
    run_job "$@"
elif [ "$mode" = seqjob ]; then
    run_seq_job "$@"
elif [ "$mode" = list ]; then
    work_items
elif [ "$mode" = sequential ]; then
    feed_sequential
else
    work_items | feed
fi
