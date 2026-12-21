#!/usr/bin/env bash
# Checks that every Python project in the repo follows the SB Python standard
# (docs/02-development/python-toolchain.md): one Python version, written once in
# .python-version, and every other place agreeing with it.
#
# A Python project is any directory with a .python-version. Fails, listing every
# problem, when:
#   - requires-python is not "==X.Y.*" for the minor in .python-version
#   - [tool.ruff] target-version or [tool.mypy] python_version names another minor
#   - [tool.uv] required-version is missing, or uv.lock is missing
#   - a Dockerfile in the project has FROM python:<another minor>
#   - any Dockerfile copies ghcr.io/astral-sh/uv:latest or pip-installs uv
#   - a workflow uses actions/setup-python, or gives setup-uv a python-version
#   - a dependency has an upper cap or an exact pin with no "# HOLD <name>"
#     comment directly above it
#
# Needs only python3 (3.11+, for tomllib). Run from anywhere in the repo.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
exec python3 -I - "$@" <<'PY'
import re
import subprocess
import sys
import tomllib
from pathlib import Path

problems: list[str] = []
files = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()


def bad(where: str, what: str) -> None:
    problems.append(f"{where}: {what}")


projects = sorted(Path(f).parent for f in files if Path(f).name == ".python-version")
if not projects:
    bad(".", "no .python-version anywhere: nothing says which Python this repo runs")

for proj in projects:
    version = (proj / ".python-version").read_text().strip()
    m = re.fullmatch(r"(\d+)\.(\d+)", version)
    if not m:
        bad(f"{proj}/.python-version", f"'{version}' should be a minor only, like 3.14")
        continue
    major, minor = m.groups()
    pyproject_path = proj / "pyproject.toml"
    if not pyproject_path.exists():
        bad(str(proj), "has .python-version but no pyproject.toml")
        continue
    text = pyproject_path.read_text()
    data = tomllib.loads(text)
    tool = data.get("tool", {})

    want = f"=={major}.{minor}.*"
    got = data.get("project", {}).get("requires-python")
    if got != want:
        bad(str(pyproject_path), f'requires-python is {got!r}, want "{want}"')
    ruff = tool.get("ruff", {}).get("target-version")
    if ruff is not None and ruff != f"py{major}{minor}":
        bad(str(pyproject_path), f'[tool.ruff] target-version is "{ruff}", want "py{major}{minor}"')
    mypy = tool.get("mypy", {}).get("python_version")
    if mypy is not None and str(mypy) != version:
        bad(str(pyproject_path), f'[tool.mypy] python_version is "{mypy}", want "{version}"')
    if "required-version" not in tool.get("uv", {}):
        bad(str(pyproject_path), "[tool.uv] required-version is missing (pin uv)")
    if not (proj / "uv.lock").exists():
        bad(str(proj), "uv.lock is missing (commit it)")

    for df in sorted(f for f in files if f.startswith(f"{proj}/") and "Dockerfile" in Path(f).name):
        for n, line in enumerate(Path(df).read_text().splitlines(), 1):
            fm = re.match(r"\s*FROM\s+(?:--platform=\S+\s+)?python:(\d+)\.(\d+)", line, re.I)
            if fm and fm.groups() != (major, minor):
                bad(f"{df}:{n}", f"FROM python:{fm[1]}.{fm[2]} but .python-version says {version}")

    # Caps and exact pins need a HOLD comment directly above them.
    project = data.get("project", {})
    specs = list(project.get("dependencies", []))
    for group in (*project.get("optional-dependencies", {}).values(), *data.get("dependency-groups", {}).values()):
        specs += [d for d in group if isinstance(d, str)]
    lines = text.splitlines()
    for spec in specs:
        dm = re.match(r"\s*([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*([^;]*)", spec)
        if not dm or not re.search(r"(?<![<>=!~])==|<", dm[2]):
            continue
        name = dm[1].lower()
        for n, line in enumerate(lines):
            if f'"{spec}"' not in line:
                continue
            above, held = n - 1, False
            while above >= 0 and lines[above].strip().startswith("#"):
                held |= bool(re.match(rf"\s*#\s*HOLD\s+{re.escape(name)}\b", lines[above], re.I))
                above -= 1
            if not held:
                bad(f"{pyproject_path}:{n + 1}", f'"{spec}" is capped or pinned with no "# HOLD {name}" comment above it')

for df in (f for f in files if "Dockerfile" in Path(f).name):
    for n, line in enumerate(Path(df).read_text().splitlines(), 1):
        if re.search(r"astral-sh/uv:latest", line):
            bad(f"{df}:{n}", "copies uv:latest; pin the version in [tool.uv] required-version")
        if re.search(r"pip3? install\b[^#]*\buv\b", line):
            bad(f"{df}:{n}", "pip-installs uv; copy the pinned uv image instead")

for wf in (f for f in files if f.startswith(".github/workflows/") and f.endswith((".yml", ".yaml"))):
    wlines = Path(wf).read_text().splitlines()
    for n, line in enumerate(wlines, 1):
        if "actions/setup-python" in line and not line.lstrip().startswith("#"):
            bad(f"{wf}:{n}", "uses actions/setup-python; let setup-uv and uv sync --locked provide Python")
        if re.match(r"\s*python-version(-file)?\s*:", line):
            bad(f"{wf}:{n}", "sets a Python version in CI; .python-version is the only place")

if problems:
    print("Python standard check failed (docs/02-development/python-toolchain.md):")
    for p in problems:
        print(f"  - {p}")
    sys.exit(1)
print(f"Python standard check passed: {', '.join(str(p) for p in projects)}")
PY
