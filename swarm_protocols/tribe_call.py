"""Signed Tribe Calls, Bids, Hardware Requirements, and Trust-Aware Matching."""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from swarm_protocols.node import HardwareProfile, NodeProfile
from trust_graph.identity import SovereignIdentity
from trust_graph.reputation import TrustGraph


@dataclass(frozen=True)
class HardwareRequirement:
    """Minimum hardware constraints required by a Pop-Up Tribe mission."""

    min_cpu_cores: int = 1
    min_ram_gb: float = 2.0
    require_cuda: bool = False
    min_vram_gb: float = 0.0
    require_ebpf: bool = False

    def satisfied_by(self, hw: HardwareProfile) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if hw.cpu_cores < self.min_cpu_cores:
            reasons.append(f"cpu_cores {hw.cpu_cores} < {self.min_cpu_cores}")
        if hw.ram_gb < self.min_ram_gb:
            reasons.append(f"ram_gb {hw.ram_gb} < {self.min_ram_gb}")
        if self.require_cuda and not hw.has_cuda:
            reasons.append("missing CUDA GPU")
        if hw.vram_gb < self.min_vram_gb:
            reasons.append(f"vram_gb {hw.vram_gb} < {self.min_vram_gb}")
        if self.require_ebpf and not hw.has_ebpf:
            reasons.append("missing Linux eBPF support")
        return (len(reasons) == 0, reasons)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HardwareRequirement:
        return cls(**data)


@dataclass(frozen=True)
class TribeCall:
    """Cryptographically signed P2P call for autonomous specialists."""

    call_id: str
    initiator_id: str
    initiator_pubkey_hex: str
    mission_title: str
    required_skills: list[str]
    hardware_req: HardwareRequirement
    min_trust_score: float
    total_bounty: int
    required_stake: int
    max_members: int
    timestamp: float
    signature_hex: str

    def signable_payload(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id,
            "initiator_id": self.initiator_id,
            "initiator_pubkey_hex": self.initiator_pubkey_hex,
            "mission_title": self.mission_title,
            "required_skills": list(self.required_skills),
            "hardware_req": self.hardware_req.to_dict(),
            "min_trust_score": self.min_trust_score,
            "total_bounty": self.total_bounty,
            "required_stake": self.required_stake,
            "max_members": self.max_members,
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.signable_payload()
        payload["signature_hex"] = self.signature_hex
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TribeCall:
        return cls(
            call_id=data["call_id"],
            initiator_id=data["initiator_id"],
            initiator_pubkey_hex=data["initiator_pubkey_hex"],
            mission_title=data["mission_title"],
            required_skills=list(data["required_skills"]),
            hardware_req=HardwareRequirement.from_dict(data["hardware_req"]),
            min_trust_score=float(data["min_trust_score"]),
            total_bounty=int(data["total_bounty"]),
            required_stake=int(data["required_stake"]),
            max_members=int(data["max_members"]),
            timestamp=float(data["timestamp"]),
            signature_hex=data["signature_hex"],
        )


def create_tribe_call(
    initiator: SovereignIdentity,
    mission_title: str,
    required_skills: list[str],
    hardware_req: HardwareRequirement | None = None,
    min_trust_score: float = 25.0,
    total_bounty: int = 10_000,
    required_stake: int = 2_000,
    max_members: int = 3,
    call_id: str | None = None,
) -> TribeCall:
    ts = time.time()
    cid = call_id or f"tribe-{uuid.uuid4().hex[:10]}"
    req = hardware_req or HardwareRequirement()
    unsigned = TribeCall(
        call_id=cid,
        initiator_id=initiator.node_id,
        initiator_pubkey_hex=initiator.public_key_hex,
        mission_title=mission_title,
        required_skills=list(required_skills),
        hardware_req=req,
        min_trust_score=float(min_trust_score),
        total_bounty=int(total_bounty),
        required_stake=int(required_stake),
        max_members=int(max_members),
        timestamp=ts,
        signature_hex="",
    )
    sig = initiator.sign_json(unsigned.signable_payload())
    return TribeCall(
        call_id=cid,
        initiator_id=initiator.node_id,
        initiator_pubkey_hex=initiator.public_key_hex,
        mission_title=mission_title,
        required_skills=list(required_skills),
        hardware_req=req,
        min_trust_score=float(min_trust_score),
        total_bounty=int(total_bounty),
        required_stake=int(required_stake),
        max_members=int(max_members),
        timestamp=ts,
        signature_hex=sig,
    )


def verify_tribe_call(call: TribeCall) -> bool:
    try:
        expected_id = SovereignIdentity.derive_node_id(call.initiator_pubkey_hex)
    except ValueError:
        return False
    if expected_id != call.initiator_id:
        return False
    return SovereignIdentity.verify_json(
        call.initiator_pubkey_hex, call.signable_payload(), call.signature_hex
    )


@dataclass(frozen=True)
class TribeBid:
    """Signed response from an autonomous node volunteering for a Tribe Call."""

    bid_id: str
    call_id: str
    bidder_id: str
    bidder_pubkey_hex: str
    profile: NodeProfile
    proposed_share_bps: int
    stake_committed: int
    timestamp: float
    signature_hex: str

    def signable_payload(self) -> dict[str, Any]:
        return {
            "bid_id": self.bid_id,
            "call_id": self.call_id,
            "bidder_id": self.bidder_id,
            "bidder_pubkey_hex": self.bidder_pubkey_hex,
            "profile": self.profile.to_dict(),
            "proposed_share_bps": self.proposed_share_bps,
            "stake_committed": self.stake_committed,
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.signable_payload()
        payload["signature_hex"] = self.signature_hex
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TribeBid:
        return cls(
            bid_id=data["bid_id"],
            call_id=data["call_id"],
            bidder_id=data["bidder_id"],
            bidder_pubkey_hex=data["bidder_pubkey_hex"],
            profile=NodeProfile.from_dict(data["profile"]),
            proposed_share_bps=int(data["proposed_share_bps"]),
            stake_committed=int(data["stake_committed"]),
            timestamp=float(data["timestamp"]),
            signature_hex=data["signature_hex"],
        )


def create_tribe_bid(
    bidder: SovereignIdentity,
    call_id: str,
    profile: NodeProfile,
    proposed_share_bps: int,
    stake_committed: int,
) -> TribeBid:
    ts = time.time()
    bid_id = f"bid-{uuid.uuid4().hex[:10]}"
    unsigned = TribeBid(
        bid_id=bid_id,
        call_id=call_id,
        bidder_id=bidder.node_id,
        bidder_pubkey_hex=bidder.public_key_hex,
        profile=profile,
        proposed_share_bps=int(proposed_share_bps),
        stake_committed=int(stake_committed),
        timestamp=ts,
        signature_hex="",
    )
    sig = bidder.sign_json(unsigned.signable_payload())
    return TribeBid(
        bid_id=bid_id,
        call_id=call_id,
        bidder_id=bidder.node_id,
        bidder_pubkey_hex=bidder.public_key_hex,
        profile=profile,
        proposed_share_bps=int(proposed_share_bps),
        stake_committed=int(stake_committed),
        timestamp=ts,
        signature_hex=sig,
    )


def verify_tribe_bid(bid: TribeBid) -> bool:
    try:
        expected_id = SovereignIdentity.derive_node_id(bid.bidder_pubkey_hex)
    except ValueError:
        return False
    if expected_id != bid.bidder_id or bid.profile.node_id != bid.bidder_id:
        return False
    return SovereignIdentity.verify_json(
        bid.bidder_pubkey_hex, bid.signable_payload(), bid.signature_hex
    )


@dataclass(frozen=True)
class CandidateDecision:
    node_id: str
    alias: str
    accepted: bool
    trust_score: float
    skill_overlap: list[str]
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MatchResult:
    call_id: str
    accepted_bids: list[TribeBid]
    decisions: list[CandidateDecision]


class TribeMatcher:
    """Matches signed TribeBids against hardware, skill, stake, and Post-HR TrustGraph."""

    def __init__(self, trust_graph: TrustGraph) -> None:
        self.trust_graph = trust_graph

    def match(self, call: TribeCall, bids: list[TribeBid]) -> MatchResult:
        if not verify_tribe_call(call):
            raise ValueError("Invalid TribeCall signature.")

        req_skills = set(call.required_skills)
        scored_accepted: list[tuple[float, TribeBid]] = []
        decisions: list[CandidateDecision] = []

        for bid in bids:
            reasons: list[str] = []
            if bid.call_id != call.call_id:
                reasons.append("call_id mismatch")
            if not verify_tribe_bid(bid):
                reasons.append("invalid cryptographic bid signature")

            hw_ok, hw_reasons = call.hardware_req.satisfied_by(bid.profile.hardware)
            if not hw_ok:
                reasons.extend(hw_reasons)

            node_skills = set(bid.profile.skills)
            overlap = sorted(req_skills & node_skills)
            if req_skills and not overlap:
                reasons.append("zero skill overlap with required_skills")

            if bid.stake_committed < call.required_stake:
                reasons.append(
                    f"stake_committed {bid.stake_committed} < required_stake {call.required_stake}"
                )

            rep = self.trust_graph.evaluate_node(bid.bidder_id)
            if rep.is_ostracized:
                reasons.append(f"ostracized by TrustGraph ({', '.join(rep.flags)})")
            elif rep.final_score < call.min_trust_score:
                reasons.append(
                    f"trust_score {rep.final_score} < min_trust_score {call.min_trust_score}"
                )

            accepted = len(reasons) == 0
            decisions.append(
                CandidateDecision(
                    node_id=bid.bidder_id,
                    alias=bid.profile.alias,
                    accepted=accepted,
                    trust_score=rep.final_score,
                    skill_overlap=overlap,
                    reasons=reasons,
                )
            )
            if accepted:
                rank = rep.final_score + 10.0 * len(overlap)
                scored_accepted.append((rank, bid))

        scored_accepted.sort(key=lambda item: item[0], reverse=True)
        selected = [bid for _, bid in scored_accepted[: call.max_members]]
        return MatchResult(call_id=call.call_id, accepted_bids=selected, decisions=decisions)
