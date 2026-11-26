#!/usr/bin/env bash
# Cleanly stop the local Kestrel A2A uvicorn server on 127.0.0.1:8001.
# Default mode is --dry-run; pass --apply to stop the process and remove PID.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="${SCRIPT_DIR}/.a2a_server.pid"
PORT="${KESTREL_A2A_PORT:-8001}"
MODE="dry-run"

for arg in "$@"; do
  case "${arg}" in
    --dry-run) MODE="dry-run" ;;
    --apply)   MODE="apply" ;;
    *)
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

echo "=== Kestrel A2A Local Cleanup (mode=${MODE}, port=${PORT}) ==="

PIDS=()
if [[ -f "${PID_FILE}" ]]; then
  CANDIDATE="$(tr -d '[:space:]' < "${PID_FILE}")"
  if [[ -n "${CANDIDATE}" ]] && kill -0 "${CANDIDATE}" 2>/dev/null; then
    PIDS+=("${CANDIDATE}")
  fi
fi

if command -v ss >/dev/null 2>&1; then
  LISTEN_PID="$(ss -ltnp "sport = :${PORT}" 2>/dev/null \
    | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -n 1 || true)"
  if [[ -n "${LISTEN_PID}" ]] && [[ " ${PIDS[*]} " != *" ${LISTEN_PID} "* ]]; then
    PIDS+=("${LISTEN_PID}")
  fi
elif command -v lsof >/dev/null 2>&1; then
  LISTEN_PID="$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null \
    | head -n 1 || true)"
  if [[ -n "${LISTEN_PID}" ]] && [[ " ${PIDS[*]} " != *" ${LISTEN_PID} "* ]]; then
    PIDS+=("${LISTEN_PID}")
  fi
fi

if (( ${#PIDS[@]} > 0 )); then
  if [[ "${MODE}" == "dry-run" ]]; then
    echo "  [dry-run] Would stop local A2A server PID(s) ${PIDS[*]} on :${PORT}"
    echo "  [dry-run] Would remove .a2a_server.pid"
  else
    for p in "${PIDS[@]}"; do
      kill -TERM "${p}" 2>/dev/null || true
    done
    for _ in 1 2 3 4 5; do
      STILL_UP=0
      for p in "${PIDS[@]}"; do
        if kill -0 "${p}" 2>/dev/null; then STILL_UP=1; fi
      done
      (( STILL_UP == 0 )) && break
      sleep 0.2
    done
    for p in "${PIDS[@]}"; do
      if kill -0 "${p}" 2>/dev/null; then
        kill -KILL "${p}" 2>/dev/null || true
      fi
    done
    rm -f "${PID_FILE}"
    echo "  Stopped local A2A server PID(s) ${PIDS[*]} on port ${PORT}."
  fi
else
  if [[ "${MODE}" == "apply" && -f "${PID_FILE}" ]]; then
    rm -f "${PID_FILE}"
  fi
  echo "  No local A2A server running on port ${PORT}."
fi

echo "  Cloud resources provisioned : 0"
echo "  Idle compute & storage cost : \$0.00/hr"
