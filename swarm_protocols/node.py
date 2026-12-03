"""Sovereign Node hardware and capability profiles for P2P Tribe discovery."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from orchestration.edge_bridge import HardwareTelemetry
from trust_graph.identity import SovereignIdentity


@dataclass(frozen=True)
class HardwareProfile:
    """Hardware capability descriptor advertised over the P2P mesh."""

    arch: str
    cpu_cores: int
    ram_gb: float
    has_cuda: bool = False
    vram_gb: float = 0.0
    has_ebpf: bool = False
    device_class: str = "nomad-laptop"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HardwareProfile:
        return cls(**data)

    @classmethod
    def from_telemetry(cls, hw: HardwareTelemetry) -> HardwareProfile:
        return cls(
            arch=hw.arch,
            cpu_cores=hw.cpu_cores,
            ram_gb=hw.ram_gb,
            has_cuda=hw.has_cuda,
            vram_gb=hw.vram_gb,
            has_ebpf=hw.has_ebpf,
            device_class=hw.device_class,
        )


@dataclass(frozen=True)
class NodeProfile:
    """Public self-sovereign identity, skills, and hardware profile of a node."""

    node_id: str
    alias: str
    public_key_hex: str
    skills: list[str]
    hardware: HardwareProfile
    host: str = "127.0.0.1"
    port: int = 0
    deep_work_mode: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_identity(
        cls,
        identity: SovereignIdentity,
        skills: list[str],
        hardware: HardwareProfile,
        host: str = "127.0.0.1",
        port: int = 0,
        deep_work_mode: bool = False,
    ) -> NodeProfile:
        return cls(
            node_id=identity.node_id,
            alias=identity.alias or identity.node_id,
            public_key_hex=identity.public_key_hex,
            skills=list(skills),
            hardware=hardware,
            host=host,
            port=port,
            deep_work_mode=deep_work_mode,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "alias": self.alias,
            "public_key_hex": self.public_key_hex,
            "skills": list(self.skills),
            "hardware": self.hardware.to_dict(),
            "host": self.host,
            "port": self.port,
            "deep_work_mode": self.deep_work_mode,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NodeProfile:
        return cls(
            node_id=data["node_id"],
            alias=data["alias"],
            public_key_hex=data["public_key_hex"],
            skills=list(data["skills"]),
            hardware=HardwareProfile.from_dict(data["hardware"]),
            host=data.get("host", "127.0.0.1"),
            port=int(data.get("port", 0)),
            deep_work_mode=bool(data.get("deep_work_mode", False)),
            metadata=dict(data.get("metadata", {})),
        )
