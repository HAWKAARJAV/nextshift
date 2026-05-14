#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${VENV_DIR:-$ROOT_DIR/.venv}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8001}"
BASE_URL="${BASE_URL:-http://$HOST:$PORT}"
BACKEND="${SALES_BOT_CHECKPOINT_BACKEND:-sqlite}"
LOG_FILE="${LOG_FILE:-$ROOT_DIR/smoke-test.log}"

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c 'import setuptools, wheel' >/dev/null 2>&1; then
  "$VENV_DIR/bin/python" -m pip install setuptools wheel >/dev/null || {
    echo "Failed to install setuptools/wheel into $VENV_DIR."
    echo "Run: $VENV_DIR/bin/python -m pip install setuptools wheel"
    exit 1
  }
fi

"$VENV_DIR/bin/python" -m pip install --no-build-isolation -e ".[dev]" >/dev/null

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi

SERVER_PID=""
cleanup() {
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

(
  cd "$ROOT_DIR"
  SALES_BOT_CHECKPOINT_BACKEND="$BACKEND" \
  "$VENV_DIR/bin/python" -m uvicorn sales_outbound_bot.main:app --host "$HOST" --port "$PORT" >"$LOG_FILE" 2>&1
) &
SERVER_PID="$!"

for _ in {1..30}; do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "FAIL API server exited during startup"
    echo "See $LOG_FILE"
    exit 1
  fi
  if curl -fsS "$BASE_URL/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! curl -fsS "$BASE_URL/health" >/dev/null 2>&1; then
  echo "FAIL health endpoint did not become ready"
  echo "See $LOG_FILE"
  exit 1
fi

echo "PASS health endpoint"

create_response="$(curl -fsS -X POST "$BASE_URL/v1/conversations")"
thread_id="$("$VENV_DIR/bin/python" -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])' <<<"$create_response")"
opening="$("$VENV_DIR/bin/python" -c 'import json,sys; print(json.load(sys.stdin).get("opening", ""))' <<<"$create_response")"

if [[ -z "$thread_id" ]]; then
  echo "FAIL conversation creation did not return a thread_id"
  exit 1
fi

echo "PASS conversation created: $thread_id"
echo "INFO opening: $opening"

message_response="$(curl -fsS -X POST "$BASE_URL/v1/conversations/$thread_id/messages" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, I have a minute."}')"
current_node="$("$VENV_DIR/bin/python" -c 'import json,sys; print(json.load(sys.stdin).get("current_node", ""))' <<<"$message_response")"
reply_text="$("$VENV_DIR/bin/python" -c 'import json,sys; print(json.load(sys.stdin).get("reply", ""))' <<<"$message_response")"

if [[ "$current_node" != "qualify_need" ]]; then
  echo "FAIL conversation did not advance as expected"
  echo "INFO response: $message_response"
  exit 1
fi

echo "PASS message advanced graph to $current_node"
echo "INFO reply: $reply_text"

state_response="$(curl -fsS "$BASE_URL/v1/conversations/$thread_id")"
if ! grep -q '"messages"' <<<"$state_response"; then
  echo "FAIL conversation state missing messages payload"
  exit 1
fi

echo "PASS checkpoint state readable"

stream_output="$(curl -fsSN -X POST "$BASE_URL/v1/conversations/$thread_id/messages/stream" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, we are actively looking this quarter."}' | "$VENV_DIR/bin/python" -c '
import sys
for line in sys.stdin:
    if line.startswith("data: "):
        print(line.strip())
        break
')"

if [[ -z "$stream_output" ]]; then
  echo "FAIL SSE stream did not emit a node update"
  exit 1
fi

echo "PASS SSE emitted update"
echo "INFO sample event: $stream_output"
echo "PASS smoke test complete (backend=$BACKEND)"
