"""Pop-Up Tribe Zero-Trust Lifecycle, Game-Theoretic Slashing & Auto-Dissolution."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from trust_graph.identity import SovereignIdentity
from trust_graph.proof_of_work import PeerAttestation, create_attestation

BPS_DENOMINATOR = 10_000


class TribeState(str, Enum):
    OPEN = "open"
    FORMING = "forming"
    ACTIVE = "active"
    VERIFYING = "verifying"
    SETTLED = "settled"
    DISSOLVED = "dissolved"
    DISPUTED = "disputed"


@dataclass
class TribeMember:
    node_id: str
    share_bps: int
    required_stake: int
    staked_amount: int = 0
    deliverable_hash: str | None = None
    contribution_ratio: float = 0.0
    approvals: set[str] = field(default_factory=set)
    slashed_votes: set[str] = field(default_factory=set)
    is_defector: bool = False
    payout: int = 0


@dataclass(frozen=True)
class SettlementResult:
    tribe_id: str
    total_bounty: int
    total_stakes_locked: int
    total_slashed_stakes: int
    payouts: dict[str, int]
    defectors: list[str]


class PopUpTribe:
    """State machine mirroring contracts/pop_up_tribe.sol for off-chain & hybrid tribes."""

    def __init__(
        self,
        tribe_id: str,
        mission_title: str,
        total_bounty: int,
        member_shares_bps: dict[str, int],
        required_stake: int,
    ) -> None:
        if total_bounty <= 0:
            raise ValueError("total_bounty must be positive.")
        if required_stake < 0:
            raise ValueError("required_stake must be non-negative.")
        if not member_shares_bps:
            raise ValueError("A Pop-Up Tribe requires at least one member.")
        if sum(member_shares_bps.values()) != BPS_DENOMINATOR:
            raise ValueError(
                f"Member share_bps must sum to {BPS_DENOMINATOR}, got {sum(member_shares_bps.values())}."
            )

        self.tribe_id = tribe_id
        self.mission_title = mission_title
        self.total_bounty = int(total_bounty)
        self.required_stake = int(required_stake)
        self.state = TribeState.FORMING
        self.members: dict[str, TribeMember] = {
            nid: TribeMember(
                node_id=nid,
                share_bps=int(bps),
                required_stake=int(required_stake),
            )
            for nid, bps in member_shares_bps.items()
        }
        self.settlement: SettlementResult | None = None

    def _require_member(self, node_id: str) -> TribeMember:
        if node_id not in self.members:
            raise KeyError(f"{node_id} is not a member of tribe {self.tribe_id}")
        return self.members[node_id]

    def deposit_stake(self, node_id: str, amount: int) -> TribeState:
        if self.state != TribeState.FORMING:
            raise RuntimeError(f"Cannot deposit stake in state {self.state.value}")
        member = self._require_member(node_id)
        if amount < member.required_stake:
            raise ValueError(
                f"Insufficient stake for {node_id}: {amount} < {member.required_stake}"
            )
        member.staked_amount += int(amount)
        if all(m.staked_amount >= m.required_stake for m in self.members.values()):
            self.state = TribeState.ACTIVE
        return self.state

    def submit_deliverable(
        self, node_id: str, artifact_hash: str, contribution_ratio: float = 1.0
    ) -> None:
        if self.state not in (TribeState.ACTIVE, TribeState.VERIFYING):
            raise RuntimeError(f"Cannot submit deliverable in state {self.state.value}")
        member = self._require_member(node_id)
        if not artifact_hash.strip():
            raise ValueError("artifact_hash cannot be empty.")
        member.deliverable_hash = artifact_hash.strip()
        member.contribution_ratio = max(0.0, min(1.0, float(contribution_ratio)))
        self.state = TribeState.VERIFYING

    def approve_member(self, approver_id: str, subject_id: str) -> None:
        if self.state not in (TribeState.ACTIVE, TribeState.VERIFYING):
            raise RuntimeError(f"Cannot approve member in state {self.state.value}")
        if approver_id == subject_id:
            raise ValueError("Self-approval is prohibited.")
        self._require_member(approver_id)
        subject = self._require_member(subject_id)
        subject.approvals.add(approver_id)

    def flag_defector(self, reporter_id: str, defector_id: str) -> bool:
        if self.state not in (TribeState.ACTIVE, TribeState.VERIFYING):
            raise RuntimeError(f"Cannot flag defector in state {self.state.value}")
        if reporter_id == defector_id:
            raise ValueError("Cannot flag self as defector.")
        self._require_member(reporter_id)
        target = self._require_member(defector_id)
        target.slashed_votes.add(reporter_id)

        other_members = max(1, len(self.members) - 1)
        # Majority of peers or missing deliverable when voted
        if len(target.slashed_votes) >= (other_members + 1) // 2:
            target.is_defector = True
        return target.is_defector

    def settle(self) -> SettlementResult:
        """Execute deterministic basis-point payout & defector stake slashing."""
        if self.state not in (TribeState.ACTIVE, TribeState.VERIFYING):
            raise RuntimeError(f"Cannot settle tribe in state {self.state.value}")

        # Any member who never submitted a deliverable is automatically a defector
        for m in self.members.values():
            if m.deliverable_hash is None:
                m.is_defector = True

        honest = [m for m in self.members.values() if not m.is_defector]
        defectors = [m for m in self.members.values() if m.is_defector]

        total_stakes_locked = sum(m.staked_amount for m in self.members.values())
        total_slashed = sum(m.staked_amount for m in defectors)

        if not honest:
            self.state = TribeState.DISPUTED
            raise RuntimeError("All members defected; tribe entered DISPUTED state.")

        # Redistribute total bounty + slashed stakes proportionally by share_bps among honest nodes
        distributable_pool = self.total_bounty + total_slashed
        honest_bps_sum = sum(m.share_bps for m in honest)

        allocated_pool = 0
        for idx, m in enumerate(honest):
            if idx == len(honest) - 1:
                bonus_and_bounty = distributable_pool - allocated_pool
            else:
                bonus_and_bounty = (distributable_pool * m.share_bps) // honest_bps_sum
                allocated_pool += bonus_and_bounty
            m.payout = m.staked_amount + bonus_and_bounty

        for d in defectors:
            d.payout = 0

        payouts = {nid: m.payout for nid, m in self.members.items()}
        assert sum(payouts.values()) == self.total_bounty + total_stakes_locked

        self.state = TribeState.SETTLED
        self.settlement = SettlementResult(
            tribe_id=self.tribe_id,
            total_bounty=self.total_bounty,
            total_stakes_locked=total_stakes_locked,
            total_slashed_stakes=total_slashed,
            payouts=payouts,
            defectors=[d.node_id for d in defectors],
        )
        return self.settlement

    def dissolve(self, identities: dict[str, SovereignIdentity]) -> list[PeerAttestation]:
        """Dissolve the tribe after settlement and emit signed mutual PeerAttestations."""
        if self.state != TribeState.SETTLED:
            raise RuntimeError("Tribe must be SETTLED before dissolution.")

        attestations: list[PeerAttestation] = []
        member_ids = sorted(self.members.keys())
        for issuer_id in member_ids:
            issuer_ident = identities.get(issuer_id)
            if issuer_ident is None:
                continue
            # Defectors are not trusted to issue positive/revenge attestations in honest ledger
            if self.members[issuer_id].is_defector:
                continue
            for subject_id in member_ids:
                if issuer_id == subject_id:
                    continue
                subj = self.members[subject_id]
                if subj.is_defector:
                    att = create_attestation(
                        issuer=issuer_ident,
                        tribe_id=self.tribe_id,
                        subject_id=subject_id,
                        score=-1.0,
                        contribution_ratio=0.0,
                        note=f"Defected in tribe {self.tribe_id}; stake slashed.",
                    )
                else:
                    att = create_attestation(
                        issuer=issuer_ident,
                        tribe_id=self.tribe_id,
                        subject_id=subject_id,
                        score=0.95,
                        contribution_ratio=max(0.5, subj.contribution_ratio or 1.0),
                        note=f"Delivered {subj.deliverable_hash} in {self.tribe_id}.",
                    )
                attestations.append(att)

        self.state = TribeState.DISSOLVED
        return attestations
