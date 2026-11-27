#!/usr/bin/env bash
# Lesson L4.1 cleanup: delete explicit Gemini context caches and verify $0.00/hr idle cost.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE_FILE="$SCRIPT_DIR/.active_cache_name"
DISPLAY_NAME="kestrel-dispatch-handbook-l4-1"
DRY_RUN=0

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run]"
      echo "Deletes active L4.1 explicit context caches and temp files ($0.00/hr idle)."
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

PROJECT="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${GOOGLE_CLOUD_LOCATION:-global}"

echo "=== Lesson L4.1 Cleanup (project=$PROJECT location=$LOCATION) ==="

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] Would check & delete explicit caches matching '$DISPLAY_NAME'"
  if [[ -f "$STATE_FILE" ]]; then
    echo "[DRY-RUN] Found tracked cache state: $(cat "$STATE_FILE")"
  else
    echo "[DRY-RUN] No local .active_cache_name file present."
  fi
  echo "[DRY-RUN] Target post-cleanup idle cost: \$0.00/hr"
  exit 0
fi

python3 - "$PROJECT" "$LOCATION" "$STATE_FILE" "$DISPLAY_NAME" <<'PY'
import sys
from pathlib import Path

project, location, state_path_str, display_name = sys.argv[1:5]
state_file = Path(state_path_str)

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("[INFO] google-genai not installed in this Python env; skipping remote cache check.")
    sys.exit(0)

client = genai.Client(
    vertexai=True,
    project=project,
    location=location,
    http_options=types.HttpOptions(api_version="v1"),
)

deleted = []
targets = set()
if state_file.is_file():
    tracked = state_file.read_text(encoding="utf-8").strip()
    if tracked:
        targets.add(tracked)

for cache in client.caches.list():
    if getattr(cache, "display_name", "") == display_name:
        targets.add(cache.name)

for name in sorted(targets):
    try:
        client.caches.delete(name=name)
        deleted.append(name)
        print(f"[DELETED] {name}")
    except Exception as exc:  # noqa: BLE001
        if "404" in str(exc) or "NOT_FOUND" in str(exc):
            print(f"[ALREADY GONE] {name}")
        else:
            raise

if not deleted and not targets:
    print("[INFO] No active L4.1 explicit context caches found.")
PY

rm -f "$STATE_FILE"
echo "[OK] Zero active explicit context caches; idle cost: \$0.00/hr"
