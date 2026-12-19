#!/usr/bin/env bash
# Single local verification command matching agent-board CI.
#
# Usage:
#   scripts/dev-check.sh [--tier touched|pre-commit|full]
#
# Run inside the dev shell (`nix develop --command scripts/dev-check.sh ...`).
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cd "$root"

tier="touched"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --tier)
      shift
      tier="${1:?--tier requires one of: touched, pre-commit, full}"
      ;;
    --tier=*)
      tier="${1#--tier=}"
      ;;
    -h|--help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      echo "dev-check.sh: unknown argument '$1'" >&2
      exit 2
      ;;
  esac
  shift
done

case "$tier" in
  touched|pre-commit|full) ;;
  *)
    echo "dev-check.sh: invalid tier '$tier' (expected touched, pre-commit, or full)" >&2
    exit 2
    ;;
esac

run_python() {
  if command -v python3 >/dev/null 2>&1; then
    PYTHONDONTWRITEBYTECODE=1 python3 -B "$@"
  else
    echo "dev-check.sh: python3 not found on PATH" >&2
    return 1
  fi
}

has_wasm_target() {
  if command -v rustc >/dev/null 2>&1; then
    local libdir
    libdir=$(rustc --print target-libdir --target wasm32-unknown-unknown 2>/dev/null || true)
    if [ -n "$libdir" ] && [ -d "$libdir" ]; then
      return 0
    fi
  fi
  return 1
}

run_wasm_clippy() {
  if has_wasm_target; then
    cargo clippy -p agent-board --no-default-features --target wasm32-unknown-unknown -- -D warnings
  else
    echo "dev-check.sh: wasm32-unknown-unknown target not installed" >&2
    return 1
  fi
}

echo "==> cargo-fmt"
cargo fmt --all --check

echo "==> zero-pii"
run_python scripts/check-pii.py "$root"

if [ "$tier" = "full" ]; then
  echo "==> cargo-deny"
  cargo deny --all-features check advisories bans licenses sources
  echo "==> clippy-host"
  cargo clippy --workspace --all-targets -- -D warnings
  echo "==> clippy-wasm"
  run_wasm_clippy
  echo "==> cargo-test"
  cargo test --workspace
  echo "==> nix-devshell"
  nix flake check --no-build
  exit 0
fi

echo "==> clippy-host"
cargo clippy --workspace --all-targets -- -D warnings
echo "==> clippy-wasm"
run_wasm_clippy
if [ "$tier" != "pre-commit" ]; then
  echo "==> cargo-test"
  cargo test --workspace
fi
