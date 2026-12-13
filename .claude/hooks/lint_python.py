#!/usr/bin/env python3
"""PostToolUse hook: run flake8 on the Python file that was just written or edited.

Problems are reported back to Claude (exit code 2) so they get fixed immediately rather than in CI.
Missing flake8, non-Python files and files outside the project are silently ignored.
"""
import json
import os
import shutil
import subprocess
import sys


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0

    path = (payload.get("tool_input") or {}).get("file_path") or ""
    project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())
    if not path.endswith(".py") or not os.path.isfile(path):
        return 0
    path = os.path.realpath(path)
    if os.path.commonpath([project, path]) != project:
        return 0

    venv_flake8 = os.path.join(project, ".venv", "bin", "flake8")
    flake8 = venv_flake8 if os.access(venv_flake8, os.X_OK) else shutil.which("flake8")
    if not flake8:
        return 0

    result = subprocess.run([flake8, os.path.relpath(path, project)], cwd=project,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if result.returncode != 0 and result.stdout.strip():
        sys.stderr.write("flake8 found problems (CI will fail on these):\n" + result.stdout)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
