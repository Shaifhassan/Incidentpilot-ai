"""Alembic migrations against PostgreSQL (skipped unless TEST_DATABASE_URL points to PostgreSQL)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
URL = os.environ.get("TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(not URL.startswith("postgres"), reason="requires TEST_DATABASE_URL (PostgreSQL)")


def alembic(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "DATABASE_URL": URL, "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=180)


def test_upgrade_check_downgrade_roundtrip():
    # The suite's container fixture uses create_all/drop_all; start from a clean schema.
    assert alembic("downgrade", "base").returncode == 0
    up = alembic("upgrade", "head")
    assert up.returncode == 0, up.stderr
    check = alembic("check")
    assert check.returncode == 0, check.stdout + check.stderr  # models and migrations agree
    down = alembic("downgrade", "base")
    assert down.returncode == 0, down.stderr
