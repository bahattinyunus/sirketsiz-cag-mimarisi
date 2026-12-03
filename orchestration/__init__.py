"""Cognitive Orchestration Layer: Dispatcher, Deep Work Shield, Edge-AI & Self-Healing."""

from orchestration.dispatcher import AgentDispatcher, AgentWorker, DeepWorkShield
from orchestration.edge_bridge import (
    EdgeLLMBackend,
    EdgeResponse,
    HardwareTelemetry,
    LocalHeuristicBackend,
    OllamaBackend,
    OpenAICompatibleBackend,
    detect_local_hardware,
)
from orchestration.models import (
    AgentState,
    AgentTask,
    ContextPacket,
    HealthEvent,
    TaskPriority,
    TaskStatus,
)
from orchestration.self_healing import (
    EBPFEventParser,
    HealingPolicy,
    HealingRecord,
    SelfHealingLoop,
)

__all__ = [
    "AgentDispatcher",
    "AgentState",
    "AgentTask",
    "AgentWorker",
    "ContextPacket",
    "DeepWorkShield",
    "EBPFEventParser",
    "EdgeLLMBackend",
    "EdgeResponse",
    "HardwareTelemetry",
    "HealingPolicy",
    "HealingRecord",
    "LocalHeuristicBackend",
    "OllamaBackend",
    "OpenAICompatibleBackend",
    "SelfHealingLoop",
    "TaskPriority",
    "TaskStatus",
    "detect_local_hardware",
]
