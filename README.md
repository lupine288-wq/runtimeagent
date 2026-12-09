# RuntimeAgent

RuntimeAgent uses Claude Code or Codex to search for faster test execution orders
for Java Maven modules. Every candidate uses the same target test set, with tests
from each class kept together. The runner measures candidates and records the
fastest successful order. Module IDs are listed in `data/experiment_subjects.csv`.

## Quick Start

From the repository root, with Bash, Python 3, Docker, and your chosen agent CLI
installed and authenticated:

```bash
python3 -m pip install -r otog_tool/requirements.txt
(cd otog_tool && bash setup.sh docker)
AGENT_KIND=claude AGENT_MODE=2 bash run_agent_search.sh 1122 0 100
```

The arguments are module ID (`1122`), target version (`0`), and baseline order
count (`100`). Use `AGENT_KIND=codex` for Codex. The runner looks for `claude` or
`codex` on `PATH`. Set `CLAUDE_BIN` or `CODEX_BIN` to override the path. For API
key authentication, export `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in your shell.
The default agent commands bypass approval prompts. Run them in a trusted
experiment environment, or set `CLAUDE_COMMAND` or `CODEX_COMMAND` to a command
with the permissions you want.

## Search Modes

| Mode | Evidence available to the agent | Search and budget |
| --- | --- | --- |
| 1 | Target test list and project files | Runs candidates one at a time and uses timing feedback. The budget comes from all random baseline runs. |
| 2 | First 90 random runs by default, plus target tests and project files | Generates ranked candidates. The budget comes from the remaining random runs, which also determine the default candidate count. |
| 3 | Same random-run evidence as mode 2 | Runs candidates one at a time with timing feedback, under the same held-out budget as mode 2. |
| 4 | Target tests and orders and timings from earlier versions | Generates ranked V0 candidates. A separate historical range determines the budget. |

Modes 1 through 3 can reuse copied baselines placed in `prev_runs/<module>/<version>/`.
Mode 4 requires historical input data, which is distributed separately. Place
version `-N` data under `prev_runs/<module>/-N/order_N/`, with the order and run
timing artifacts. Supply the V0 test list at `runs/<module>/0/test_list.txt` or a
copied V0 order at `prev_runs/<module>/0/order_1/order.txt`.

```bash
AGENT_KIND=claude AGENT_MODE=4 \
HISTORICAL_CONTEXT_START=1 HISTORICAL_CONTEXT_END=15 \
HISTORICAL_BUDGET_START=16 HISTORICAL_BUDGET_COUNT=10 \
bash run_agent_search.sh 1122 0
```

This example uses versions -1 through -15 as evidence and -16 through -25 for
the budget. It measures both the agent candidates and the adapted historical
baseline on V0. Find per-session `summary.csv` and `comparison.csv` files under
`results/` for modes 1 through 3 or `results_historical/` for mode 4. Prompts and
agent logs are stored under `agent_sessions/`.

## Hopper Setup

Run from the runtimeagent root:

```bash
cd /scratch/mpious/talank/runtimeagent
module load apptainer/1.4.1
cd otog_tool
OTOG_ENGINE=apptainer bash setup.sh apptainer
```

The Slurm wrapper also runs this setup automatically inside jobs if needed. A
small lock prevents multiple jobs from running setup at the same time.

Hopper uses the same Slurm machine config as OTOG: normal partition, 6 CPUs,
24G memory, AMD nodes, excluding `amd045`. Heap settings are still passed into
Apptainer explicitly because Apptainer uses a clean environment.

## Hopper Sequential Runs

Sequential mode submits one Slurm job per subject. Inside that one job it runs
the random baseline once, then runs the modes in the order you give.

```bash
cd /scratch/mpious/talank/runtimeagent
bash slurm_run_agent_search.sh --sequential claude "2 3 1" 3323 0
bash slurm_run_agent_search.sh --sequential claude "2 3 1" 1122 0
bash slurm_run_agent_search.sh --sequential claude "2 3 1" 1117 0
```

You can submit several subjects at once, one sequential job per subject:

```bash
bash slurm_run_agent_search.sh --sequential claude "2 3 1" "3323 1122 1117" 0
```

## Hopper Parallel Runs

Parallel mode is the default. It submits one Slurm job per subject/mode. Use it
only after the random baseline already exists, or for different subjects.

```bash
cd /scratch/mpious/talank/runtimeagent
bash slurm_run_agent_search.sh claude "2 3 1" 3323 0
```

To create the baseline first:

```bash
module load apptainer/1.4.1
OTOG_ENGINE=apptainer bash run_random_same_version_100.sh 3323 0 100
bash slurm_run_agent_search.sh claude "2 3 1" 3323 0
```

List what would be submitted:

```bash
bash slurm_run_agent_search.sh --list claude "2 3 1" "3323 1122 1117" 0
```

## Hopper Logs

Slurm logs:

```bash
squeue -u "$USER"
ls -lt slurm_logs | head
tail -f slurm_logs/ra_claude_seq_3323_v0.*.out
```

Agent logs and prompts:

```bash
ls -lt agent_sessions/claude/3323/0
tail -f agent_sessions/claude/3323/0/<timestamp>/agent.log
cat agent_sessions/claude/3323/0/<timestamp>/prompt.md
```

Per-run summaries:

```bash
find results/3323/0/claude -name summary.csv
cat results/results_overview.csv
```

## Linux Machine

For Docker:

```bash
cd /path/to/runtimeagent/otog_tool
OTOG_ENGINE=docker bash setup.sh docker

cd /path/to/runtimeagent
OTOG_ENGINE=docker bash run_random_same_version_100.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=2 OTOG_ENGINE=docker bash run_agent_search.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=3 OTOG_ENGINE=docker bash run_agent_search.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=1 OTOG_ENGINE=docker bash run_agent_search.sh 1122 0 100
```

For Apptainer on a non-Slurm Linux machine:

```bash
cd /path/to/runtimeagent/otog_tool
OTOG_ENGINE=apptainer bash setup.sh apptainer

cd /path/to/runtimeagent
OTOG_ENGINE=apptainer bash run_random_same_version_100.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=2 OTOG_ENGINE=apptainer bash run_agent_search.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=3 OTOG_ENGINE=apptainer bash run_agent_search.sh 1122 0 100
AGENT_KIND=claude AGENT_MODE=1 OTOG_ENGINE=apptainer bash run_agent_search.sh 1122 0 100
```

Set `AGENT_KIND=codex` instead of `claude` for Codex. Set
`VISIBLE_RANDOM_RUNS` to change the visible/held-out split for modes 2 and 3.
