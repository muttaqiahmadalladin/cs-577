#!/usr/bin/env bash
# Qwen 3.5 4B on the 333 masked Supreme Court excerpts: direct question, Wu's arguments, Wu's yes/no scores.
# Needs Ollama with qwen3.5:4b. Starts its own Ollama server on port 11435 and stops it at the end.
#   bash scripts/run_qwen_scotus.sh            # full run; rerun the same command to resume after a stop
#   bash scripts/run_qwen_scotus.sh --limit 2  # probe
# Output: work/qwen35_scotus/{zero,gen,llm}. Two requests at a time speed up writing but not scoring.
set -uo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
export PYTHONUTF8=1 LLM_API_KEY=local LLM_BASE_URL=http://127.0.0.1:11435/v1 LLM_MODEL=qwen3.5:4b LLM_EXTRA_JSON='{"reasoning_effort":"none"}' LLM_GEN_TRIES=12
mkdir -p work
OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NUM_PARALLEL=2 OLLAMA_CONTEXT_LENGTH=4096 ollama serve > work/qwen_scotus_server.log 2>&1 &
SERVER=$!; trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 60); do curl -sf http://127.0.0.1:11435/api/version > /dev/null && break; sleep 1; done
run() { LLM_WORKERS=$1 "$PY" -u scripts/wu_pipeline.py --data scotus --out qwen35_scotus --stages "$2" "${@:3}"; }
run 1 zero "$@"
run 2 gen "$@"; run 2 gen "$@"     # the second pass retries snippets that failed
run 1 llm "$@"
