#!/usr/bin/env python3
"""Select the agent-board CI DAG and require every selected job to pass."""

from __future__ import annotations

import json
import os
import subprocess
import sys

ALWAYS = {
    "rust": "true",
    "wasm": "true",
    "deps": "true",
    "nix": "true",
    "docs": "true",
    "full": "true",
}


def changed_files() -> list[str]:
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    if event in {"schedule", "workflow_dispatch", "merge_group"}:
        return []
    base = os.environ.get("GITHUB_BASE_REF")
    if base:
        subprocess.check_call(["git", "fetch", "--no-tags", "origin", base])
        spec = f"origin/{base}...HEAD"
    else:
        spec = "HEAD~1...HEAD"
    try:
        output = subprocess.check_output(["git", "diff", "--name-only", spec], text=True)
    except subprocess.CalledProcessError:
        return []
    return [line for line in output.splitlines() if line]


def select() -> dict[str, str]:
    files = changed_files()
    if not files:
        return dict(ALWAYS)
    docs_only = all(
        path.startswith("docs/")
        or path.startswith("integrations/")
        or path.endswith(".md")
        for path in files
    )
    flags = dict(ALWAYS)
    if docs_only:
        flags.update(
            {
                "rust": "false",
                "wasm": "false",
                "deps": "false",
                "nix": "false",
                "docs": "true",
                "full": "false",
            }
        )
    return flags


def write_outputs(flags: dict[str, str]) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{key}={value}" for key, value in flags.items()]
    text = "\n".join(lines) + "\n"
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)


def result() -> int:
    raw = os.environ.get("CI_NEEDS", "{}")
    needs = json.loads(raw)
    failed = []
    for name, payload in needs.items():
        status = payload.get("result")
        if status not in {"success", "skipped"}:
            failed.append(f"{name}={status}")
    if failed:
        print("CI result failed: " + ", ".join(failed), file=sys.stderr)
        return 1
    print("CI result OK")
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"select", "result"}:
        print("usage: ci-scope.py select|result", file=sys.stderr)
        return 2
    if sys.argv[1] == "select":
        write_outputs(select())
        return 0
    return result()


if __name__ == "__main__":
    raise SystemExit(main())
