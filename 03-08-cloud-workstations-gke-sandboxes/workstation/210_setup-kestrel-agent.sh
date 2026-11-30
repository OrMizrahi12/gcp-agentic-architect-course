#!/usr/bin/env bash
# Runs on workstation startup (after 010_add-user.sh mounts the persistent /home disk).
# Seeds Antigravity CLI defaults, Cloud Workstations keep-alive hooks, and the Kestrel starter repo.
set -euo pipefail

USER_HOME="/home/user"
AGY_DIR="${USER_HOME}/.gemini/antigravity-cli"
HOOKS_DIR="${USER_HOME}/.gemini/config"
WORKSPACE_DIR="${USER_HOME}/kestrel-dispatch"

runuser -l user -c "mkdir -p '${AGY_DIR}' '${HOOKS_DIR}' '${WORKSPACE_DIR}'"

# Seed safe Antigravity CLI settings on first boot without overwriting developer edits.
if [ ! -f "${AGY_DIR}/settings.json" ]; then
  cat > "${AGY_DIR}/settings.json" <<'EOF'
{
  "enableTerminalSandbox": true,
  "toolPermission": "proceed-in-sandbox",
  "allowNonWorkspaceAccess": false
}
EOF
  chown user:user "${AGY_DIR}/settings.json"
fi

# Copy Cloud Workstations preinstalled keep-alive hook samples if present,
# so long coding-agent runs call /google/scripts/keep_alive.sh and suspend cleanly on idle.
if [ -d /google/samples/agents/keepalive/gemini ] && [ ! -d "${HOOKS_DIR}/keepalive-sample" ]; then
  cp -r /google/samples/agents/keepalive/gemini "${HOOKS_DIR}/keepalive-sample"
  chown -R user:user "${HOOKS_DIR}/keepalive-sample"
fi

# Seed a minimal Kestrel Couriers Dispatch tracking module for immediate smoke testing.
if [ ! -f "${WORKSPACE_DIR}/tracking_validator.py" ]; then
  cat > "${WORKSPACE_DIR}/tracking_validator.py" <<'EOF'
"""Kestrel Couriers Dispatch — parcel tracking ID validator."""
import re

TRACKING_RE = re.compile(r"^KSL-[A-Z]{2}-[0-9]{6}$")


def is_valid_tracking_id(code: str) -> bool:
    """Return True when code matches KSL-<HUB>-<6 digits>."""
    return bool(TRACKING_RE.match(code.strip()))


if __name__ == "__main__":
    samples = ["KSL-NY-402918", "KSL-LA-001204", "BAD-00-123"]
    for s in samples:
        print(f"{s}: {is_valid_tracking_id(s)}")
EOF
  chown -R user:user "${WORKSPACE_DIR}"
fi
