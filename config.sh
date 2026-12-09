# Standalone runtime-agent experiment config.
runtimeagent_root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Baseline random repetitions. The agent time budget is the sum of these run times.
RANDOM_REPEATS=${RANDOM_REPEATS:-100}
VISIBLE_RANDOM_RUNS=${VISIBLE_RANDOM_RUNS:-90}
HISTORICAL_CONTEXT_START=${HISTORICAL_CONTEXT_START:-1}
HISTORICAL_CONTEXT_END=${HISTORICAL_CONTEXT_END:-15}
HISTORICAL_BUDGET_COUNT=${HISTORICAL_BUDGET_COUNT:-10}
HISTORICAL_BUDGET_START=${HISTORICAL_BUDGET_START:-$((HISTORICAL_CONTEXT_END + 1))}
RANDOM_SEED=${RANDOM_SEED:-12345}
AGENT_MODE=${AGENT_MODE:-1}
INDEPENDENT_RUNS=${INDEPENDENT_RUNS:-1}
USE_PREV_RUNS=${USE_PREV_RUNS:-1}
PREV_RUNS_DIR=${PREV_RUNS_DIR:-$runtimeagent_root/prev_runs}

# Agent stopping constraints. The agent stops when any one of these is reached.
if [ "$AGENT_MODE" = 2 ]; then
    if [ -z "${AGENT_MAX_ORDERS+x}" ]; then
        AGENT_MAX_ORDERS_DEFAULTED=1
        AGENT_MAX_ORDERS=$((RANDOM_REPEATS - VISIBLE_RANDOM_RUNS))
    fi
elif [ "$AGENT_MODE" = 4 ]; then
    AGENT_MAX_ORDERS=${AGENT_MAX_ORDERS:-10}
elif [ "$AGENT_MODE" = 3 ]; then
    AGENT_MAX_ORDERS=${AGENT_MAX_ORDERS:-0}
else
    AGENT_MAX_ORDERS=${AGENT_MAX_ORDERS:-5}
fi
# Token stopping is disabled for all modes; token usage is only recorded.
AGENT_MAX_TOTAL_TOKENS=${AGENT_MAX_TOTAL_TOKENS:-0}

# Default subject from data/experiment_subjects.csv.
MODULE_ID=${MODULE_ID:-2088}
VERSION=${VERSION:-0}

# Must be set for every run: claude or codex. AGENT_COMMAND may be any shell
# command that accepts the prompt on stdin.
AGENT_KIND=${AGENT_KIND:-}
CLAUDE_BIN=${CLAUDE_BIN:-$(command -v claude 2>/dev/null || true)}
if [ -z "$CLAUDE_BIN" ] && [ -x "/Users/mpious/.vscode/extensions/anthropic.claude-code-2.1.283-darwin-arm64/resources/native-binary/claude" ]; then
    CLAUDE_BIN="/Users/mpious/.vscode/extensions/anthropic.claude-code-2.1.283-darwin-arm64/resources/native-binary/claude"
fi
if [ -z "$CLAUDE_BIN" ] && [ -x "/Users/mpious/.vscode/extensions/.803e3ce6-2891-409b-acd4-c45722cd0a0b/resources/native-binary/claude" ]; then
    CLAUDE_BIN="/Users/mpious/.vscode/extensions/.803e3ce6-2891-409b-acd4-c45722cd0a0b/resources/native-binary/claude"
fi
CLAUDE_COMMAND=${CLAUDE_COMMAND:-"$CLAUDE_BIN -p --output-format stream-json --verbose --permission-mode bypassPermissions"}
CODEX_BIN=${CODEX_BIN:-$(command -v codex 2>/dev/null || true)}
if [ -z "$CODEX_BIN" ] && [ -x /Users/mpious/.vscode/extensions/openai.chatgpt-26.825.51511-darwin-arm64/bin/macos-aarch64/codex ]; then
    CODEX_BIN=/Users/mpious/.vscode/extensions/openai.chatgpt-26.825.51511-darwin-arm64/bin/macos-aarch64/codex
fi
CODEX_COMMAND=${CODEX_COMMAND:-"$CODEX_BIN exec -C $runtimeagent_root --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox -c shell_environment_policy.inherit=all --json"}
AGENT_COMMAND=${AGENT_COMMAND:-}

# Recorded into the summary CSV. Set these to the exact API/model version used
# by your CLI run when the CLI itself does not report it.
AGENT_API_VERSION=${AGENT_API_VERSION:-}
AGENT_MODEL=${AGENT_MODEL:-}

# Optional API keys. Environment variables still win over these config values.
# Do not commit this file with real keys.
CONFIG_ANTHROPIC_API_KEY=${CONFIG_ANTHROPIC_API_KEY:-}
CONFIG_OPENAI_API_KEY=${CONFIG_OPENAI_API_KEY:-}
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-$CONFIG_ANTHROPIC_API_KEY}
OPENAI_API_KEY=${OPENAI_API_KEY:-$CONFIG_OPENAI_API_KEY}
