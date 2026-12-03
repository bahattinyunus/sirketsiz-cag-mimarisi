"""EigenTrust + Proof-of-Work Post-HR Reputation Engine."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from trust_graph.game_theory import FreeriderDetector
from trust_graph.proof_of_work import AttestationLedger, WorkProof


@dataclass(frozen=True)
class ReputationReport:
    """Comprehensive Post-HR reputation evaluation for a Sovereign Node."""

    node_id: str
    pow_score: float
    eigentrust_score: float
    penalty: float
    final_score: float
    tier: str
    is_ostracized: bool
    flags: list[str] = field(default_factory=list)


def _assign_tier(score: float, is_ostracized: bool) -> str:
    if is_ostracized:
        return "OSTRACIZED"
    if score >= 75.0:
        return "SOVEREIGN_ARCHITECT"
    if score >= 50.0:
        return "TRUSTED_NOMAD"
    if score >= 25.0:
        return "INITIATE"
    return "PROBATION"


class TrustGraph:
    """Computes meritocratic reputation from cryptographic PoW + EigenTrust + Game Theory."""

    def __init__(
        self,
        ledger: AttestationLedger,
        pow_half_life_days: float = 180.0,
        eigentrust_alpha: float = 0.20,
        eigentrust_iterations: int = 25,
        detector: FreeriderDetector | None = None,
    ) -> None:
        self.ledger = ledger
        self.pow_half_life_days = pow_half_life_days
        self.eigentrust_alpha = eigentrust_alpha
        self.eigentrust_iterations = eigentrust_iterations
        self.detector = detector or FreeriderDetector()

    def _compute_pow_raw(self, now: float) -> dict[str, float]:
        raw: dict[str, float] = {}
        decay_lambda = math.log(2.0) / max(1.0, self.pow_half_life_days)
        proofs: list[WorkProof] = self.ledger.work_proofs()
        for proof in proofs:
            age_days = max(0.0, (now - proof.timestamp) / 86400.0)
            decay = math.exp(-decay_lambda * age_days)
            value = proof.complexity_weight * (1.0 + 0.25 * proof.difficulty) * decay
            raw[proof.node_id] = raw.get(proof.node_id, 0.0) + value
        return raw

    def _compute_eigentrust(
        self, nodes: list[str], pow_raw: dict[str, float]
    ) -> dict[str, float]:
        n = len(nodes)
        if n == 0:
            return {}
        idx = {nid: i for i, nid in enumerate(nodes)}

        # Pre-trust vector p derived strictly from verified Proof-of-Work (Sybil-resistant anchor)
        total_pow = sum(pow_raw.get(nid, 0.0) for nid in nodes)
        if total_pow > 0:
            p = [pow_raw.get(nid, 0.0) / total_pow for nid in nodes]
        else:
            p = [1.0 / n] * n

        # Build positive trust matrix S[i][j] = trust from issuer i to subject j
        S = [[0.0] * n for _ in range(n)]
        for att in self.ledger.attestations():
            if att.score > 0 and att.issuer_id in idx and att.subject_id in idx:
                i = idx[att.issuer_id]
                j = idx[att.subject_id]
                if i != j:
                    weight = att.score * max(0.1, att.contribution_ratio)
                    S[i][j] += weight

        # Row-normalize into stochastic matrix C (fallback to pre-trust p for dangling rows)
        C = [[0.0] * n for _ in range(n)]
        for i in range(n):
            row_sum = sum(S[i])
            if row_sum > 0:
                for j in range(n):
                    C[i][j] = S[i][j] / row_sum
            else:
                C[i] = list(p)

        # Power iteration: t^(k+1) = (1 - a) * C^T * t^k + a * p
        a = self.eigentrust_alpha
        t = list(p)
        for _ in range(self.eigentrust_iterations):
            t_next = [0.0] * n
            for j in range(n):
                incoming_sum = sum(C[i][j] * t[i] for i in range(n))
                t_next[j] = (1.0 - a) * incoming_sum + a * p[j]
            total = sum(t_next)
            if total > 0:
                t = [val / total for val in t_next]
            else:
                t = list(p)

        return {nodes[i]: t[i] for i in range(n)}

    def evaluate_all(self, now: float | None = None) -> dict[str, ReputationReport]:
        current_time = float(now if now is not None else time.time())
        nodes = sorted(self.ledger.all_node_ids())
        if not nodes:
            return {}

        pow_raw = self._compute_pow_raw(current_time)
        eigentrust_vec = self._compute_eigentrust(nodes, pow_raw)
        game_metrics = self.detector.analyze(self.ledger)

        # Normalize PoW to [0, 50] via smooth saturation 50 * (1 - exp(-raw / 4.0))
        # Normalize EigenTrust relative to the top node into [0, 50]
        max_et = max(eigentrust_vec.values()) if eigentrust_vec else 0.0

        reports: dict[str, ReputationReport] = {}
        for nid in nodes:
            raw_p = pow_raw.get(nid, 0.0)
            pow_component = 50.0 * (1.0 - math.exp(-raw_p / 4.0))

            et_val = eigentrust_vec.get(nid, 0.0)
            et_component = (50.0 * (et_val / max_et)) if max_et > 0 else 0.0

            # Negative attestation penalty weighted by issuer PoW credibility
            neg_atts = [a for a in self.ledger.attestations(subject_id=nid) if a.score < 0]
            penalty = 0.0
            for a in neg_atts:
                issuer_cred = 1.0 + min(2.0, pow_raw.get(a.issuer_id, 0.0) * 0.4)
                penalty += abs(a.score) * 18.0 * issuer_cred

            gm = game_metrics[nid]
            if gm.is_ostracized:
                final_score = 0.0
            else:
                final_score = max(0.0, min(100.0, pow_component + et_component - penalty))

            final_rounded = round(final_score, 2)
            reports[nid] = ReputationReport(
                node_id=nid,
                pow_score=round(pow_component, 2),
                eigentrust_score=round(et_component, 2),
                penalty=round(penalty, 2),
                final_score=final_rounded,
                tier=_assign_tier(final_rounded, gm.is_ostracized),
                is_ostracized=gm.is_ostracized,
                flags=list(gm.reasons),
            )
        return reports

    def evaluate_node(self, node_id: str, now: float | None = None) -> ReputationReport:
        reports = self.evaluate_all(now=now)
        if node_id in reports:
            return reports[node_id]
        return ReputationReport(
            node_id=node_id,
            pow_score=0.0,
            eigentrust_score=0.0,
            penalty=0.0,
            final_score=0.0,
            tier="PROBATION",
            is_ostracized=False,
            flags=["unregistered_node"],
        )

    def meets_threshold(self, node_id: str, min_score: float) -> bool:
        report = self.evaluate_node(node_id)
        return (not report.is_ostracized) and (report.final_score >= min_score)
