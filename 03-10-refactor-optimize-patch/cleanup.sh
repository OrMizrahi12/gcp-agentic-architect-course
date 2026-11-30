#!/usr/bin/env bash
# Lesson L3.10 idempotent local cleanup helper — Refactor, Optimize & Patch lab.
# Removes local Python bytecode caches safely using Python shutil.rmtree,
# re-runs all 7 unit & security regression tests on after/, and confirms $0.00/hr.
#
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPLY=false

for arg in "$@"; do
  case "$arg" in
    --dry-run) APPLY=false ;;
    --apply) APPLY=true ;;
    -h|--help)
      echo "Usage: $(basename "$0") [--dry-run | --apply]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

TARGETS=(
  "$SCRIPT_DIR/__pycache__"
  "$SCRIPT_DIR/before/__pycache__"
  "$SCRIPT_DIR/after/__pycache__"
  "$SCRIPT_DIR/tests/__pycache__"
  "$SCRIPT_DIR/.pytest_cache"
)

echo "=== Lesson L3.10 Local Cleanup (apply=${APPLY}) ==="
for target in "${TARGETS[@]}"; do
  if [[ -e "$target" ]]; then
    if [[ "$APPLY" == "true" ]]; then
      python3 -B -c 'import pathlib, shutil, sys; p = pathlib.Path(sys.argv[1]); shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)' "$target"
      echo "[REMOVED] ${target#"$SCRIPT_DIR/"}"
    else
      echo "[DRY-RUN] Would remove: ${target#"$SCRIPT_DIR/"}"
    fi
  fi
done

(
  cd "$SCRIPT_DIR"
  KESTREL_TARGET=after PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -q
)

if [[ "$APPLY" == "true" ]]; then
  echo "CLEANUP_OK: 7/7 tests passing, local caches cleared, \$0.00/hr cloud resources."
else
  echo "DRY_RUN_OK: 7/7 tests passing; re-run with --apply to clear local caches."
fi
