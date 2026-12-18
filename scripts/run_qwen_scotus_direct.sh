#!/usr/bin/env bash
# Qwen 3.5 4B asked directly on the Supreme Court excerpts under six conditions (see run_qwen_scotus_direct.py).
# Starts its own Ollama server on port 11435 with a 12k context, because the +-60-turn excerpts reach about 7,000 tokens.
#   bash scripts/run_qwen_scotus_direct.sh             # rerun the same command to resume
#   bash scripts/run_qwen_scotus_direct.sh --conds masked --score-only
set -uo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
export PYTHONUTF8=1 LLM_API_KEY=local LLM_BASE_URL=http://127.0.0.1:11435/v1 LLM_MODEL=qwen3.5:4b LLM_EXTRA_JSON='{"reasoning_effort":"none"}'
mkdir -p work
OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=12288 ollama serve > work/qwen_scotus_direct_server.log 2>&1 &
SERVER=$!; trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 60); do curl -sf http://127.0.0.1:11435/api/version > /dev/null && break; sleep 1; done
"$PY" -u scripts/run_qwen_scotus_direct.py "$@"
