#!/usr/bin/env python3
"""
redact_secrets.py — redact secrets from n8n workflow JSON exports.

Usage:
    python redact_secrets.py

What it does:
Scans every .json file in n8n/workflows/ for known secret patterns
(Slack webhook URLs, Google Sheets URLs) and replaces them with placeholders,
right in place. You then run git add / commit / push yourself, as usual.

Run this from your repo root (the folder containing the n8n/ directory).
"""

import re
from pathlib import Path

WORKFLOW_DIR = Path("n8n/workflows")

# Add more patterns here later if you introduce new secret types
SLACK_PATTERN = re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+")
SHEET_PATTERN = re.compile(r"https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+")


def redact_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    original = text

    text = SLACK_PATTERN.sub("YOUR_SLACK_WEBHOOK_URL", text)
    text = SHEET_PATTERN.sub(
        "https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID", text
    )

    if text != original:
        path.write_text(text, encoding="utf-8")
        print(f"  Redacted secrets in {path}")
        return True
    return False


def main():
    if not WORKFLOW_DIR.exists():
        print(f"Error: {WORKFLOW_DIR} not found. Run this from your repo root.")
        return

    json_files = list(WORKFLOW_DIR.glob("*.json"))
    if not json_files:
        print(f"No JSON files found in {WORKFLOW_DIR}.")
        return

    print("Scanning workflow exports for secrets...")
    any_redacted = False
    for f in json_files:
        if redact_file(f):
            any_redacted = True

    if not any_redacted:
        print("  No secrets found (already clean, or none present).")

    print("Done. Review the changes, then git add / commit / push as usual.")


if __name__ == "__main__":
    main()
