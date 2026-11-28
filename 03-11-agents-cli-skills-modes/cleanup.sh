#!/usr/bin/env bash
# Lesson 3.11 — Local lab cleanup ($0.00 cloud spend; zero GCP resources created).
# Usage:
#   ./cleanup.sh            # Dry-run preview (default)
#   ./cleanup.sh --apply    # Remove local demo-workspace scratch directory
#   ./cleanup.sh --apply --workspace-skills   # Also remove local ./.agents/skills/

set -euo pipefail

APPLY=0
REMOVE_WS_SKILLS=0

for arg in "$@"; do
  case "${arg}" in
    --apply) APPLY=1 ;;
    --workspace-skills) REMOVE_WS_SKILLS=1 ;;
    --dry-run) APPLY=0 ;;
    -h|--help)
      sed -n '2,6p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: ${arg}" >&2
      exit 2
      ;;
  esac
done

TARGETS=("demo-workspace")
if [ "${REMOVE_WS_SKILLS}" -eq 1 ]; then
  TARGETS+=(".agents/skills")
fi

echo "=== Lesson 3.11 Local Cleanup ==="
for target in "${TARGETS[@]}"; do
  if [ -e "${target}" ]; then
    if [ "${APPLY}" -eq 1 ]; then
      find "${target}" -depth -delete
      echo "Removed: ${target}"
    else
      echo "Would remove: ${target}"
    fi
  else
    echo "Already clean: ${target}"
  fi
done

if [ "${APPLY}" -eq 1 ]; then
  echo "CLEANUP_OK: \$0.00 cloud spend, zero GCP resources provisioned, local scratch removed."
else
  echo "Dry-run complete (re-run with --apply to remove scratch directories). Idle cloud cost: \$0.00."
fi
