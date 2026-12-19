#!/usr/bin/env python3
"""Refuse personal contact details and token-shaped secrets in the git tree.

Patterns match the HuntOS zero-PII scan, including the example-domain and
555-exchange exemptions. The scan reads tracked and untracked files. It does
not rewrite files.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|net|test|invalid)\b|(?:2x|3x)\.(?:png|jpg|jpeg|webp)\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
PHONE = re.compile(
    r"(?:\+?1[-.\s])?\((?!555\))\d{3}\)[-.\s]?\d{3}[-.\s]\d{4}|\b(?:\+1[-.\s])?(?!555[-.\s])\d{3}[-.\s]\d{3}[-.\s]\d{4}\b"
)
STREET = re.compile(
    r"\b\d{2,5}\s+(?:[NSEW]\.?\s+)?[A-Za-z0-9.\s]{2,32}\s+(?:Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?|Way|Court|Ct\.?|Parkway|Pkwy\.?)\b",
    re.IGNORECASE,
)
SECRET = re.compile(
    r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{20,})\b"
)
PATTERNS = (
    ("email address", EMAIL),
    ("US phone number", PHONE),
    ("street address", STREET),
    ("secret/token prefix", SECRET),
)
SKIPPED_SUFFIXES = (".png", ".jpg", ".jpeg", ".pdf", ".wasm", ".ico", ".lock")


def git_files(root: pathlib.Path) -> list[pathlib.Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
    )
    files = []
    for item in output.split(b"\0"):
        if item:
            files.append(pathlib.Path(item.decode("utf-8")))
    return files


def scan(root: pathlib.Path) -> int:
    findings: list[str] = []
    scanned = 0
    for relative in git_files(root):
        path = root / relative
        if not path.is_file():
            continue
        if path.name.lower().endswith(SKIPPED_SUFFIXES):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PATTERNS:
                match = pattern.search(line)
                if match:
                    findings.append(f"  - {relative}:{lineno}: {label} ({match.group(0)!r})")
    if findings:
        print("Zero-PII check FAILED:", file=sys.stderr)
        print("\n".join(findings), file=sys.stderr)
        return 1
    print(f"Zero-PII check OK ({scanned} text file(s) scanned, 0 findings).")
    return 0


def main() -> int:
    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    return scan(root)


if __name__ == "__main__":
    raise SystemExit(main())
