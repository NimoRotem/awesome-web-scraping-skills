"""Check that new or changed `npx skills add` commands find a skill.

Usage: python scripts/check_install.py [base-ref]   (default: HEAD^1)

Compares data/skills.yaml with the base ref and lists the skills in each new or
changed repo with the skills CLI. Nothing is installed. Other kinds of install
command are skipped.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

import yaml

from common import ROOT, load_yaml

CLI = "skills@1.11.0"
NAME = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
INSTALL_RE = re.compile(
    rf"^npx skills add (?:https://github\.com/|github\.com/)?({NAME}/{NAME})(?: --skill ({NAME})| --all)?$"
)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def base_installs(ref: str) -> dict[str, str]:
    r = subprocess.run(
        ["git", "show", f"{ref}:data/skills.yaml"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return {s["id"]: s.get("install") for s in yaml.safe_load(r.stdout)}


def list_skills(repo: str) -> str:
    env = {**os.environ, "CI": "1", "DISABLE_TELEMETRY": "1"}
    with tempfile.TemporaryDirectory() as tmp:  # never run npx inside the PR checkout
        r = subprocess.run(
            ["npx", "-y", CLI, "add", repo, "--list"],
            cwd=tmp, env=env, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL,
        )
    return ANSI_RE.sub("", r.stdout + r.stderr)


def main() -> int:
    old = base_installs(sys.argv[1] if len(sys.argv) > 1 else "HEAD^1")
    failed = False
    for s in load_yaml("skills.yaml"):
        install = str(s["install"])
        if old.get(s["id"]) == install:
            continue
        m = INSTALL_RE.match(install)
        if not m:
            print(f"- {s['id']}: skipped, not a plain 'npx skills add' command: {install}")
            continue
        repo, skill = m.groups()
        try:
            out = list_skills(repo)
        except subprocess.TimeoutExpired:
            print(f"✗ {s['id']}: timed out listing {repo}")
            failed = True
            continue
        if not re.search(r"Found [1-9]\d* skills?\b", out):
            reason = re.search(r"Skipped .*|No valid skills.*", out)
            print(f"✗ {s['id']}: no skills found in {repo}" + (f" ({reason.group(0).strip()})" if reason else ""))
            failed = True
        elif skill and not re.search(rf"^\W*{re.escape(skill)}\s*$", out, re.M):
            print(f"✗ {s['id']}: {repo} has no skill named '{skill}'")
            failed = True
        else:
            print(f"✓ {s['id']}: install command finds the skill")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
