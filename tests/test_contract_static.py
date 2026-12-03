"""Static integrity verification for contracts/pop_up_tribe.sol."""

from __future__ import annotations

from pathlib import Path

CONTRACT_PATH = Path(__file__).resolve().parent.parent / "contracts" / "pop_up_tribe.sol"


def test_contract_syntax_and_security_invariants() -> None:
    src = CONTRACT_PATH.read_text(encoding="utf-8")
    assert "// SPDX-License-Identifier: MIT" in src
    assert "pragma solidity ^0.8.24;" in src
    # Self-contained: no external imports
    assert "import " not in src

    # Balanced braces
    assert src.count("{") == src.count("}")
    assert src.count("(") == src.count(")")

    # Key architectural & security invariants
    assert "BPS_DENOMINATOR = 10_000" in src
    assert "modifier nonReentrant()" in src
    assert "function createTribe(" in src
    assert "function stakeAndJoin(" in src
    assert "function submitDeliverable(" in src
    assert "function flagDefector(" in src
    assert "function settleAndDissolve(" in src
    assert "function withdraw() external nonReentrant" in src
    assert "emit TribeDissolved(tribeId);" in src
    assert "pendingWithdrawals[" in src
