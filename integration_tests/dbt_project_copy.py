"""Helpers for tests that run real dbt builds against a throwaway copy of the project.

The copy gets its own DuckDB file, so these tests never touch the developer's
database or the committed seeds.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["dbt_project.yml", "profiles.yml", "data_generator.py", "planted_breaks.json"]
DIRS = ["models", "seeds", "snapshots", "tests", "macros"]


def copy_project(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copy(ROOT / name, dest / name)
    for name in DIRS:
        if (ROOT / name).exists():
            shutil.copytree(ROOT / name, dest / name)
    return dest


def dbt_build(project: Path) -> None:
    proc = subprocess.run(
        ["dbt", "build", "--profiles-dir", ".", "--target", "dev"],
        cwd=project, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-1000:]


def generate_data(project: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "data_generator.py"], cwd=project, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
