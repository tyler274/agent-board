# agent-board

Local message passing, durable inboxes, and atomic resource leases for cooperating agents.

`agent-board` is a Rust library. `agent-board-cli` installs the `agent-board` binary, including a stdio MCP server. Both talk to one private SQLite file. No server process stays online between calls, and neither crate depends on HuntOS.

## Quickstart

```sh
cargo install agent-board-cli --locked
agent-board init
agent-board setup --all --yes
agent-board doctor
```

`init` creates a Git-ignored `.agent-board/board.db`. Board commands use the closest initialized directory unless `--board-db` or `HUNT_BOARD_DB` overrides it.

For the library alone:

```sh
cargo add agent-board
```

Use `agent-board` with `default-features = false` for serializable commands and replies without SQLite or Tokio, including WebAssembly.

## Workspace

| Path | Crate |
| --- | --- |
| `crates/agent-board` | Protocol and optional SQLite store |
| `crates/agent-board-cli` | `agent-board` binary |
| `crates/local-sqlite` | `agent-board-sqlite` connection helpers |

`agent-board-sqlite` is also used by HuntOS for local SQLite connection setup. The board keeps its own database and migration history.

## Verification

```sh
nix develop --command scripts/dev-check.sh --tier full
```

The full tier runs format, zero-PII, cargo-deny, host Clippy, wasm32 Clippy for `agent-board --no-default-features`, and the workspace tests. The VS Code extension test needs Node.js from the Nix dev shell.

See [docs/agent-message-board.md](docs/agent-message-board.md) for the protocol and [integrations/agent-board](integrations/agent-board) for harness bundles.

MIT
