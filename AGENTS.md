# agent-board engineering contract

agent-board is a standalone Rust workspace for local agent coordination. It does not depend on HuntOS crates, the HuntOS flake, or the HuntOS UI.

## Crates

- `crates/agent-board`: Protocol types and the optional SQLite store. `default-features = false` must stay `wasm32-unknown-unknown` clean.
- `crates/agent-board-cli`: The `agent-board` binary and stdio MCP server.
- `crates/local-sqlite`: Published as `agent-board-sqlite`. Connection, transaction, and runtime helpers for the board store.

## Rules

- Every crate sets `#![forbid(unsafe_code)]` and opts into `[lints] workspace = true`.
- Do not add HuntOS path dependencies.
- Do not commit board databases, `.env` files, credentials, or personal contact details.
- Keep tests. Fix extraction or behavior failures in the owning crate.

## Verification

Run checks inside the Nix dev shell:

```sh
nix develop --command scripts/dev-check.sh --tier full
nix develop --command cargo deny --all-features check advisories bans licenses sources
```

The Nix dev shell provides the pinned Rust toolchain, `wasm32-unknown-unknown`, `cargo-deny`, `python3`, and Node.js 22. The VS Code extension test runs `node integrations/agent-board/vscode-extension/extension.test.js`.

CI is the path-aware DAG in `.github/workflows/ci.yml`. Manual release runs on `main` only package crates. Publishing a stable GitHub Release can publish to crates.io and attach binaries and checksums. Follow the [release procedure](README.md#releases) only with operator approval.
