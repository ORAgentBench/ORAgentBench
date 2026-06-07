ARG BASE_IMAGE=oragentbench-base:py311-scip

FROM ${BASE_IMAGE} AS base

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

FROM base AS prebuilt-claude-code
ARG CLAUDE_CODE_VERSION=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN for attempt in 1 2 3 4 5; do \
        apt-get -o Acquire::Retries=5 update \
        && apt-get -o Acquire::Retries=5 install -y --no-install-recommends curl ca-certificates bash \
        && rm -rf /var/lib/apt/lists/* \
        && break; \
        if [ "$attempt" = "5" ]; then exit 1; fi; \
        sleep 5; \
    done
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN set -euo pipefail; \
    if [ -n "${CLAUDE_CODE_VERSION}" ]; then \
        curl -fsSL https://claude.ai/install.sh | bash -s -- "${CLAUDE_CODE_VERSION}"; \
    else \
        curl -fsSL https://claude.ai/install.sh | bash; \
    fi; \
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> /root/.bashrc; \
    export PATH="/root/.local/bin:$PATH"; \
    claude --version
ENV PATH="/root/.local/bin:${PATH}"

FROM base AS prebuilt-codex
ARG CODEX_VERSION="latest"
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN for attempt in 1 2 3 4 5; do \
        apt-get -o Acquire::Retries=5 update \
        && apt-get -o Acquire::Retries=5 install -y --no-install-recommends curl ca-certificates bash git ripgrep \
        && rm -rf /var/lib/apt/lists/* \
        && break; \
        if [ "$attempt" = "5" ]; then exit 1; fi; \
        sleep 5; \
    done
RUN set -euo pipefail; \
    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.2/install.sh | bash; \
    export NVM_DIR="/root/.nvm"; \
    . "$NVM_DIR/nvm.sh"; \
    nvm install 22; \
    nvm alias default 22; \
    npm install -g "@openai/codex@${CODEX_VERSION}"; \
    ln -sf "$(command -v node)" /usr/local/bin/node; \
    ln -sf "$(command -v npm)" /usr/local/bin/npm; \
    ln -sf "$(command -v codex)" /usr/local/bin/codex; \
    codex --version
ENV NVM_DIR="/root/.nvm"

FROM base AS prebuilt-mini-swe-agent
ARG MINI_SWE_AGENT_VERSION=""
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN for attempt in 1 2 3 4 5; do \
        apt-get -o Acquire::Retries=5 update \
        && apt-get -o Acquire::Retries=5 install -y --no-install-recommends curl ca-certificates bash build-essential git \
        && rm -rf /var/lib/apt/lists/* \
        && break; \
        if [ "$attempt" = "5" ]; then exit 1; fi; \
        sleep 5; \
    done
RUN set -euo pipefail; \
    curl -LsSf https://astral.sh/uv/0.7.13/install.sh | sh; \
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> /root/.bashrc; \
    . /root/.local/bin/env; \
    if [ -n "${MINI_SWE_AGENT_VERSION}" ]; then \
        uv tool install "mini-swe-agent==${MINI_SWE_AGENT_VERSION}"; \
    else \
        uv tool install mini-swe-agent; \
    fi; \
    ln -sf "$(command -v uv)" /usr/local/bin/uv; \
    ln -sf "$(command -v mini-swe-agent)" /usr/local/bin/mini-swe-agent; \
    mini-swe-agent --help
ENV PATH="/usr/local/bin:/root/.local/bin:${PATH}"
