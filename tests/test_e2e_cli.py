"""End-to-end subprocess tests for sovereign_cli.py and nomad simulation."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run_py(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )


def test_cli_node_info() -> None:
    proc = _run_py("sovereign_cli.py", "node-info")
    assert proc.returncode == 0, proc.stderr
    assert "did:sovereign:" in proc.stdout
    assert "Device Class" in proc.stdout


def test_cli_trust_audit() -> None:
    proc = _run_py("sovereign_cli.py", "trust-audit")
    assert proc.returncode == 0, proc.stderr
    assert "Ledger Chain Valid: True" in proc.stdout
    assert "OSTRACIZED" in proc.stdout


def test_cli_orchestrate() -> None:
    proc = _run_py("sovereign_cli.py", "orchestrate")
    assert proc.returncode == 0, proc.stderr
    assert "Sync noise status -> diverted" in proc.stdout
    assert "Run #2 status -> completed" in proc.stdout


def test_cli_full_demo() -> None:
    proc = _run_py("sovereign_cli.py", "demo")
    assert proc.returncode == 0, proc.stderr
    assert "Pop-Up Tribe Settled & Dissolved (dissolved)" in proc.stdout
    assert "Ledger Integrity Verified: True" in proc.stdout


def test_nomad_tribe_simulation() -> None:
    proc = _run_py("examples/nomad_tribe_simulation.py")
    assert proc.returncode == 0, proc.stderr
    assert "Slashed stake total : 3000" in proc.stdout
    assert "tier=OSTRACIZED" in proc.stdout


def test_cli_mine_git() -> None:
    proc = _run_py("sovereign_cli.py", "mine-git", "--limit", "2")
    assert proc.returncode == 0, proc.stderr
    assert "GIT PROOF-OF-WORK MINER" in proc.stdout
    assert "git:" in proc.stdout
