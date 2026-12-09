#!/bin/bash
#
# Runtime-agent defaults for Hopper/Slurm runs. Source this before submitting,
# or let slurm_run_agent_search.sh source it automatically.

export OTOG_ENGINE=${OTOG_ENGINE:-apptainer}
export HOPPER_AGENT=${HOPPER_AGENT:-claude}
export HOPPER_MODES=${HOPPER_MODES:-"1 2 3"}
export HOPPER_VERSION=${HOPPER_VERSION:-0}
export HOPPER_TIME=${HOPPER_TIME:-72:00:00}
export HOPPER_MAX_JOBS=${HOPPER_MAX_JOBS:-3}

# Apptainer uses --cleanenv, so pass the OTOG heap defaults explicitly while
# keeping the Slurm machine config identical to OTOG's Hopper script.
export OTOG_MAVEN_HEAP=${OTOG_MAVEN_HEAP:-2g}
export OTOG_JVM_HEAP=${OTOG_JVM_HEAP:-16g}
export OTOG_JVM_MAX_RAM=${OTOG_JVM_MAX_RAM:-}
export OTOG_FLOWABLE_HEAP_FIX=${OTOG_FLOWABLE_HEAP_FIX:-true}
