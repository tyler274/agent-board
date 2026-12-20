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

## Releases

Use Python 3.11+, Git, GitHub CLI and the pinned Rust toolchain. Run `python3 -B scripts/test_release.py` for offline release fixtures. `python3 scripts/release.py dry-run` verifies the three packages locally without credentials. `gh workflow run release.yml -R tyler274/agent-board --ref main` runs those checks without write or OIDC permissions. Branch and tag pushes do not publish.

1. Preview a new version with `python3 -B scripts/prepare_release.py X.Y.Z --ticket DAB-490 --dry-run`, substituting the release ticket and stable version. Omit `--dry-run` to push a version branch and open its PR. The command uses a disposable clone, updates the internal requirements and lockfile, and packages the workspace. Repeat with the same ticket and version to refresh the PR from main without force-pushing. Resolve merge conflicts on the branch. If main already has the requested version, no PR is needed.
2. Before deployment, retire any other publisher. Protect the GitHub `release` environment with required approval and release tag restrictions. Register **each** of `agent-board-sqlite`, `agent-board`, and `agent-board-cli` with [crates.io Trusted Publishing](https://crates.io/docs/trusted-publishing) for owner `tyler274`, repository `agent-board`, workflow `release.yml`, environment `release`. Do not store a registry token.
3. After approval, use `gh release create vX.Y.Z -R tyler274/agent-board --target <verified-main-sha> --generate-notes` for a green main commit with matching manifests. Only a published, non-prerelease GitHub Release qualifies. Keep assets editable until uploads finish. The protected job obtains a short-lived token and publishes SQLite, library, then CLI. It checks the sparse index for matching archive SHA-256 before proceeding. The assets job attaches each target-qualified binary and its `.sha256` file to that release.
4. Retry transient failures with `gh run rerun <run-id> --failed -R tyler274/agent-board`. Matching packages are skipped. Stop on a moved tag, downgrade, yanked version or checksum mismatch. Inspect the package and prepare a new version rather than replacing a published crate. Verify all three versions on crates.io, run `cargo install agent-board-cli --version '=X.Y.Z' --locked` in a clean environment and check `agent-board --help` before declaring distribution complete.

MIT
