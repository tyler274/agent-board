# Cached agent-board CI and local `nektos/act` runner image.
#
# Pre-installs Ubuntu 24.04, clang/lld, Python 3, Node.js 22, Determinate Nix,
# the pinned Rust toolchain (`rustfmt`, `clippy`, `wasm32-unknown-unknown`),
# and cargo-deny.
#
# Published to `ghcr.io/<owner>/agent-board-ci:latest` by `.github/workflows/ci-image.yml`.
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ARG RUST_TOOLCHAIN=1.99.1
ARG CARGO_DENY_VERSION=0.22.3

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      bash \
      build-essential \
      ca-certificates \
      clang \
      curl \
      git \
      jq \
      lld \
      pkg-config \
      python3 \
      sudo \
      xz-utils \
 && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && rm -rf /var/lib/apt/lists/*

RUN echo 'root ALL=(ALL) NOPASSWD:ALL' >> /etc/sudoers

RUN curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix \
 | sh -s -- install linux \
     --init none \
     --no-confirm \
     --extra-conf "sandbox = false" \
     --extra-conf "experimental-features = nix-command flakes"

ENV RUSTUP_HOME=/usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo
ENV PATH=/usr/local/cargo/bin:/nix/var/nix/profiles/default/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=clang
ENV RUSTFLAGS="-C link-arg=-fuse-ld=lld"

RUN git config --system --add safe.directory '*'

RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
 | sh -s -- -y \
     --default-toolchain "${RUST_TOOLCHAIN}" \
     --profile default \
     --component rustfmt \
     --component clippy \
     --target wasm32-unknown-unknown \
 && cargo install --locked cargo-deny --version "${CARGO_DENY_VERSION}" \
 && rm -rf /usr/local/cargo/registry/cache /usr/local/cargo/registry/src /tmp/*
