#!/usr/bin/env python3
"""Secret scanner for AC-6.1: no secrets in Git.

Scans all git-tracked files (and, with --history, every commit's diff via
`git log -p`) for secret-shaped strings:
  - vllm_live_* API keys (the platform's own key format)
  - Hugging Face tokens (hf_...), OpenAI (sk-...), AWS (AKIA...), GitHub (ghp_/gho_)
  - PEM private key blocks
  - suspicious assignments: api_key/secret/password = "..." with a long
    literal that is not an obvious placeholder (<NAME>, changeme, xxx, ...)

Exit code 0 = clean, 1 = findings, 2 = usage error. CI: add as a job step
with fetch-depth 0 for history coverage.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "platform_key": re.compile(r"vllm_live_[0-9a-f]{32,}"),
    "hf_token": re.compile(r"hf_[A-Za-z0-9]{20,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"gh[posr]_[A-Za-z0-9]{20,}"),
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "suspicious_assignment": re.compile(
        r"(?i)\b(api[_-]?key|secret|password|token)\b[\"']?\s*[:=]\s*[\"']"
        r"(?!.*(?:placeholder|example|changeme|xxx|<|\{\{|your_|\$))"
        r"([A-Za-z0-9_\-/+=]{24,})[\"']"
    ),
}

ALLOW_PATTERNS = (
    re.compile(r"\bsk-\w*<"),          # docs placeholders
    re.compile(r"secret-scan"),        # our own tooling
    re.compile(r"tests?/"),            # unit-test fixtures use fake keys
)


def scan_text(text: str, where: str) -> list[str]:
    findings = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if any(p.search(line) for p in ALLOW_PATTERNS):
            continue
        for name, pat in PATTERNS.items():
            if pat.search(line):
                findings.append(f"{where}:{line_no}: {name}: {line.strip()[:100]}")
    return findings


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], capture_output=True, text=True)
    return [f for f in out.stdout.splitlines() if f.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", action="store_true",
                    help="also scan full git history (git log -p)")
    args = ap.parse_args()

    findings: list[str] = []
    for f in tracked_files():
        p = Path(f)
        if not p.is_file():
            continue
        try:
            findings.extend(scan_text(p.read_text(errors="replace"), f))
        except OSError as exc:
            print(f"warn: cannot read {f}: {exc}", file=sys.stderr)

    if args.history:
        out = subprocess.run(["git", "log", "-p", "--all"],
                             capture_output=True, text=True)
        findings.extend(scan_text(out.stdout, "history(git-log-p)"))

    if findings:
        print(f"SECRET SCAN: {len(findings)} finding(s)")
        for f in findings:
            print(f"  {f}")
        return 1
    print("SECRET SCAN: clean (no secret-shaped strings in scanned scope)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
