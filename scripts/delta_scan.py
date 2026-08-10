#!/usr/bin/env python3
"""Compare two Checkov JSON reports; emit a markdown delta summary."""
import json
import sys


def load(path):
    with open(path) as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = [data]
    findings = {}
    for block in data:
        for c in block.get("results", {}).get("failed_checks", []):
            key = (c.get("check_id"), c.get("file_path"), c.get("resource"))
            findings[key] = c
    return findings


def row(c):
    return f"| `{c.get('check_id')}` | {c.get('check_name')} | `{c.get('resource')}` | `{c.get('file_path')}` |"


def table(title, items):
    header = ["| Check | Description | Resource | File |", "|---|---|---|---|"]
    return [f"### {title} ({len(items)})", ""] + header + [row(c) for c in items] + [""]


base = load(sys.argv[1])
head = load(sys.argv[2])

new = [head[k] for k in head if k not in base]
fixed = [base[k] for k in base if k not in head]

out = ["## Checkov delta scan", ""]
if not new and not fixed:
    out.append("No change in findings versus the base branch.")
else:
    if new:
        out += table("New findings", new)
    if fixed:
        out += table("Fixed findings", fixed)
out.append(f"_Base: {len(base)} findings · Head: {len(head)} findings_")

print("\n".join(out))
