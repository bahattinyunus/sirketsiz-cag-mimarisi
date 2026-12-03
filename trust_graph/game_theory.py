"""Game-theoretic deterrence, freerider detection, and Sybil resistance."""

from __future__ import annotations

from dataclasses import dataclass, field

from trust_graph.proof_of_work import AttestationLedger, PeerAttestation


@dataclass(frozen=True)
class NodeGameMetrics:
    """Game-theoretic risk and incentive profile of a node."""

    node_id: str
    tribes_joined: int
    defection_count: int
    defection_rate: float
    avg_contribution_ratio: float
    sybil_suspicion: float
    min_deterrent_stake_ratio: float
    is_ostracized: bool
    reasons: list[str] = field(default_factory=list)


def compute_nash_deterrent_stake(
    bounty_share: float,
    effort_cost: float,
    detection_probability: float = 0.90,
) -> float:
    """Compute minimum collateral stake S making Cooperation strictly dominate Defection.

    Under Pop-Up Tribe slashing:
      U(Cooperate) = bounty_share - effort_cost
      U(Defect)    = (1 - p) * bounty_share - p * S
    Setting U(Cooperate) > U(Defect) yields:
      S > (effort_cost - p * bounty_share) / p
    And to prevent zero-effort griefing even when bounty_share == 0 or is delayed,
    the conservative dominant-strategy floor is:
      S_min = effort_cost / p
    """
    if bounty_share < 0 or effort_cost < 0:
        raise ValueError("bounty_share and effort_cost must be non-negative.")
    if not (0.0 < detection_probability <= 1.0):
        raise ValueError("detection_probability must be in (0.0, 1.0].")

    # Add a small safety epsilon above exact indifference so cooperation strictly dominates.
    exact_floor = effort_cost / detection_probability
    return round(exact_floor * 1.05, 4)


class FreeriderDetector:
    """Detects freeriders, chronic defectors, and closed Sybil collusion cliques."""

    def __init__(
        self,
        defection_threshold: float = 0.34,
        min_avg_contribution: float = 0.30,
        sybil_threshold: float = 0.80,
    ) -> None:
        self.defection_threshold = defection_threshold
        self.min_avg_contribution = min_avg_contribution
        self.sybil_threshold = sybil_threshold

    def analyze(self, ledger: AttestationLedger) -> dict[str, NodeGameMetrics]:
        all_nodes = ledger.all_node_ids()
        proofs_by_node: dict[str, int] = {nid: 0 for nid in all_nodes}
        for p in ledger.work_proofs():
            proofs_by_node[p.node_id] = proofs_by_node.get(p.node_id, 0) + 1

        incoming: dict[str, list[PeerAttestation]] = {nid: [] for nid in all_nodes}
        outgoing: dict[str, list[PeerAttestation]] = {nid: [] for nid in all_nodes}
        for att in ledger.attestations():
            incoming.setdefault(att.subject_id, []).append(att)
            outgoing.setdefault(att.issuer_id, []).append(att)

        # Precompute positive peer sets for clique / Sybil detection
        pos_issuers: dict[str, set[str]] = {nid: set() for nid in all_nodes}
        pos_subjects: dict[str, set[str]] = {nid: set() for nid in all_nodes}
        for nid, atts in incoming.items():
            for a in atts:
                if a.score > 0:
                    pos_issuers[nid].add(a.issuer_id)
                    pos_subjects.setdefault(a.issuer_id, set()).add(nid)

        metrics: dict[str, NodeGameMetrics] = {}
        for nid in sorted(all_nodes):
            atts = incoming.get(nid, [])
            tribes = {a.tribe_id for a in atts}
            tribes_joined = len(tribes)
            defections = [a for a in atts if a.score <= -0.30 or a.contribution_ratio < 0.25]
            # Count unique tribes where the node defected
            defection_tribes = {a.tribe_id for a in defections}
            defection_count = len(defection_tribes)
            defection_rate = (defection_count / tribes_joined) if tribes_joined > 0 else 0.0
            avg_contrib = (
                sum(a.contribution_ratio for a in atts) / len(atts) if atts else 1.0
            )
            mean_score = sum(a.score for a in atts) / len(atts) if atts else 0.0

            sybil_suspicion = self._compute_sybil_suspicion(
                nid, proofs_by_node.get(nid, 0), pos_issuers, pos_subjects
            )

            reasons: list[str] = []
            if tribes_joined > 0 and defection_rate >= self.defection_threshold:
                reasons.append(f"defection_rate={defection_rate:.2f} >= {self.defection_threshold}")
            if len(atts) > 0 and avg_contrib < self.min_avg_contribution:
                reasons.append(
                    f"avg_contribution={avg_contrib:.2f} < {self.min_avg_contribution}"
                )
            if len(atts) >= 2 and mean_score < -0.25:
                reasons.append(f"negative_peer_consensus={mean_score:.2f}")
            if sybil_suspicion >= self.sybil_threshold:
                reasons.append(f"sybil_collusion_score={sybil_suspicion:.2f}")

            is_ostracized = len(reasons) > 0
            # Higher defection/suspicion requires higher deterrent stake ratio
            deterrent_ratio = round(min(1.0, 0.20 + defection_rate * 0.60 + sybil_suspicion * 0.20), 4)

            metrics[nid] = NodeGameMetrics(
                node_id=nid,
                tribes_joined=tribes_joined,
                defection_count=defection_count,
                defection_rate=round(defection_rate, 4),
                avg_contribution_ratio=round(avg_contrib, 4),
                sybil_suspicion=round(sybil_suspicion, 4),
                min_deterrent_stake_ratio=deterrent_ratio,
                is_ostracized=is_ostracized,
                reasons=reasons,
            )
        return metrics

    @staticmethod
    def _compute_sybil_suspicion(
        node_id: str,
        pow_count: int,
        pos_issuers: dict[str, set[str]],
        pos_subjects: dict[str, set[str]],
    ) -> float:
        """Detect isolated mutually-attesting cliques lacking external PoW or external peers."""
        issuers = pos_issuers.get(node_id, set())
        if not issuers:
            return 0.0

        # Check closed mutual ring (e.g. A<->B or small 2-3 node ring with zero external endorsements)
        cluster = {node_id} | issuers
        external_into_cluster = False
        for member in cluster:
            for ext in pos_issuers.get(member, set()):
                if ext not in cluster:
                    external_into_cluster = True
                    break
            if external_into_cluster:
                break

        mutual_only = issuers.issubset(pos_subjects.get(node_id, set()) | issuers)
        if not external_into_cluster and len(cluster) <= 3 and mutual_only:
            if pow_count == 0:
                return 0.95
            return 0.65
        if pow_count == 0 and len(issuers) == 1:
            return 0.55
        return 0.05
