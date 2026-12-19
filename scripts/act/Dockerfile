FROM node:24-trixie
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-pip python3-venv git zstd zip curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=docker:cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker/buildx-bin /buildx /usr/libexec/docker/cli-plugins/docker-buildx
