"""Scan publishable files and Git history without printing suspected secrets."""

import re
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = {
    "Groq-style key": re.compile(rb"\bgsk_[A-Za-z0-9]{20,}\b"),
    "GitHub token": re.compile(rb"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}\b"),
    "AWS access key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "private key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}


def main() -> None:
    known = []
    for name in (".env", "deploy.env"):
        path = ROOT / name
        if path.exists():
            values = dotenv_values(path)
            known.extend(v.encode() for k, v in values.items()
                         if v and len(v) >= 12 and ("KEY" in k or "SECRET" in k or "TOKEN" in k))
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
    ).split(b"\0")
    findings = []
    for raw_path in paths:
        if not raw_path:
            continue
        path = ROOT / raw_path.decode("utf-8")
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        for name, pattern in PATTERNS.items():
            if pattern.search(data):
                findings.append(f"{path.relative_to(ROOT)}: {name}")
        if any(secret in data for secret in known):
            findings.append(f"{path.relative_to(ROOT)}: value from ignored environment file")
    history = subprocess.check_output(
        ["git", "log", "--all", "-p", "--no-ext-diff", "--no-color"], cwd=ROOT
    )
    for name, pattern in PATTERNS.items():
        if pattern.search(history):
            findings.append(f"Git history: {name}")
    if any(secret in history for secret in known):
        findings.append("Git history: value from ignored environment file")
    if findings:
        print("Possible secrets detected (values suppressed):")
        print("\n".join(findings))
        raise SystemExit(1)
    print(f"No matching secrets in {sum(bool(p) for p in paths)} publishable paths or Git patch history.")
    print("Pattern scanning is not exhaustive; review changes and history before publishing.")


if __name__ == "__main__":
    main()
