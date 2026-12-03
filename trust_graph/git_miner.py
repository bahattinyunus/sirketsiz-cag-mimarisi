"""Real Git commit history Proof-of-Work miner for Post-HR Trust Graph."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

from trust_graph.identity import SovereignIdentity
from trust_graph.proof_of_work import WorkProof, mine_work_proof


@dataclass(frozen=True)
class GitCommitInfo:
    """Extracted metadata from a real Git repository commit."""

    commit_hash: str
    author: str
    timestamp: float
    subject: str
    files_changed: int
    insertions: int
    deletions: int


def estimate_complexity_weight(commit: GitCommitInfo) -> float:
    """Estimate merit weight in [0.5, 5.0] from real diff size and touched files."""
    churn = max(1, commit.insertions + commit.deletions)
    raw = 0.6 + 0.65 * math.log2(1.0 + churn) + 0.15 * commit.files_changed
    return round(min(5.0, max(0.5, raw)), 4)


def extract_git_commits(repo_path: str | Path = ".", limit: int = 5) -> list[GitCommitInfo]:
    """Parse recent commits and diff stats from a Git repository."""
    if limit < 1:
        raise ValueError("limit must be >= 1")

    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo_path),
            "log",
            "-n",
            str(limit),
            "--numstat",
            "--format=@@@%H|%an|%at|%s",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git log failed in {repo_path}: {proc.stderr.strip()}")

    commits: list[GitCommitInfo] = []
    current_meta: tuple[str, str, float, str] | None = None
    files_changed = 0
    insertions = 0
    deletions = 0

    def _flush() -> None:
        nonlocal current_meta, files_changed, insertions, deletions
        if current_meta is None:
            return
        chash, author, ts, subject = current_meta
        commits.append(
            GitCommitInfo(
                commit_hash=chash,
                author=author,
                timestamp=ts,
                subject=subject,
                files_changed=files_changed,
                insertions=insertions,
                deletions=deletions,
            )
        )
        current_meta = None
        files_changed = 0
        insertions = 0
        deletions = 0

    for line in proc.stdout.splitlines():
        if line.startswith("@@@"):
            _flush()
            parts = line[3:].split("|", 3)
            if len(parts) == 4:
                current_meta = (parts[0], parts[1], float(parts[2]), parts[3])
        elif line.strip() and current_meta is not None:
            cols = line.split("\t")
            if len(cols) >= 3:
                files_changed += 1
                try:
                    insertions += int(cols[0])
                except ValueError:
                    pass
                try:
                    deletions += int(cols[1])
                except ValueError:
                    pass

    _flush()
    return commits


def mine_git_history(
    identity: SovereignIdentity,
    repo_path: str | Path = ".",
    limit: int = 5,
    difficulty: int = 2,
) -> list[WorkProof]:
    """Mine Ed25519-signed hashcash WorkProof artifacts from real Git commits."""
    commits = extract_git_commits(repo_path=repo_path, limit=limit)
    proofs: list[WorkProof] = []
    for commit in commits:
        weight = estimate_complexity_weight(commit)
        proof = mine_work_proof(
            identity=identity,
            artifact_type="git_commit",
            artifact_ref=f"git:{commit.commit_hash[:12]}",
            summary=f"{commit.subject} ({commit.files_changed} files, +{commit.insertions}/-{commit.deletions})",
            complexity_weight=weight,
            difficulty=difficulty,
            timestamp=commit.timestamp,
        )
        proofs.append(proof)
    return proofs
