# Custom Cloud Workstations container image for Kestrel Couriers coding agents.
# Extends Google's official Code OSS base image (cloud-workstations-images/predefined/code-oss:latest).
# Build and push to Artifact Registry via: ./workstation/provision_workstation.sh image

ARG CODE_OSS_BASE
FROM ${CODE_OSS_BASE}

# Refresh Google-preinstalled third-party APT signing keys before apt-get update
# (recommended by Cloud Workstations custom container image documentation).
RUN /google/scripts/refresh-preinstalled-apt-keys.sh && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        git \
        jq \
        python3-pip \
        python3-venv \
        ripgrep && \
    rm -rf /var/lib/apt/lists/*

# Install Antigravity CLI system-wide under /usr/local/bin.
# IMPORTANT: Do NOT install tools or user config into /home/user inside this Dockerfile.
# Cloud Workstations dynamically mounts the persistent home disk onto /home at runtime,
# which hides any files written to /home during image build.
RUN curl -fsSL https://antigravity.google/cli/install.sh | HOME=/opt/antigravity bash && \
    if [ -x /opt/antigravity/.local/bin/agy ]; then \
        ln -sf /opt/antigravity/.local/bin/agy /usr/local/bin/agy; \
    elif [ -x /opt/antigravity/.antigravity/bin/agy ]; then \
        ln -sf /opt/antigravity/.antigravity/bin/agy /usr/local/bin/agy; \
    fi

# Install a startup script (> 200 prefix so it runs after 010_add-user.sh and 110_start-code-oss.sh)
# to initialize per-developer Antigravity settings and keep-alive hooks inside the mounted /home/user.
COPY 210_setup-kestrel-agent.sh /etc/workstation-startup.d/210_setup-kestrel-agent.sh
RUN chmod 0755 /etc/workstation-startup.d/210_setup-kestrel-agent.sh
