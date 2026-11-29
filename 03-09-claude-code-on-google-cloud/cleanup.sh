#!/usr/bin/env bash
# Lesson L3.9 cleanup helper — Claude Code on Google Cloud
# Usage:
#   ./cleanup.sh            # remove local caches & print shell unset commands
#   ./cleanup.sh --dry-run  # inspect without deleting anything
#   eval "$(./cleanup.sh --unset-only)"  # clear Claude/Vertex vars in current shell

set -euo pipefail

DRY_RUN=false
UNSET_ONLY=false

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --apply) DRY_RUN=false ;;
    --unset-only) UNSET_ONLY=true ;;
    -h|--help)
      echo "Usage: $0 [--dry-run | --apply | --unset-only]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

VARS=(
  CLAUDE_CODE_USE_VERTEX
  ANTHROPIC_VERTEX_PROJECT_ID
  CLOUD_ML_REGION
  ANTHROPIC_VERTEX_BASE_URL
  ANTHROPIC_MODEL
  ANTHROPIC_DEFAULT_MODEL
  ANTHROPIC_DEFAULT_SONNET_MODEL
  ANTHROPIC_DEFAULT_OPUS_MODEL
  ANTHROPIC_DEFAULT_HAIKU_MODEL
  ANTHROPIC_DEFAULT_FABLE_MODEL
  ANTHROPIC_SMALL_FAST_MODEL
  VERTEX_REGION_CLAUDE_HAIKU_4_5
  VERTEX_REGION_CLAUDE_5_5_SONNET
  DISABLE_PROMPT_CACHING
  ENABLE_PROMPT_CACHING_1H
  CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD
  ANTHROPIC_GOOGLE_CLOUD_PROJECT
  ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID
  ANTHROPIC_GOOGLE_CLOUD_LOCATION
)

if [[ "$UNSET_ONLY" == "true" ]]; then
  echo "unset ${VARS[*]}"
  exit 0
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Lesson L3.9 Cleanup (Claude Code on Google Cloud) ==="
echo "Working dir: $SCRIPT_DIR"

TEMP_TARGETS=(
  "$SCRIPT_DIR/__pycache__"
  "$SCRIPT_DIR/.pytest_cache"
  "$SCRIPT_DIR/kestrel-sample-task/__pycache__"
  "$SCRIPT_DIR/kestrel-sample-task/.pytest_cache"
  "$SCRIPT_DIR/vertex-claude.env"
)

for target in "${TEMP_TARGETS[@]}"; do
  if [[ -e "$target" ]]; then
    if [[ "$DRY_RUN" == "true" ]]; then
      echo "[DRY-RUN] Would remove: $target"
    else
      python3 -B -c 'import pathlib, shutil, sys; p = pathlib.Path(sys.argv[1]); shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)' "$target"
      echo "[REMOVED] $target"
    fi
  fi
done

echo ""
echo "To clear Claude Code Google Cloud env vars in your active shell, run:"
echo "  unset ${VARS[*]}"
echo ""
echo "[OK] Cost note: Model Garden Claude pay-as-you-go is billed per token ONLY."
echo "[OK] Zero idle paid resources created by Lesson L3.9 (\$0.00/hr idle)."
