"""Core data models for the Cognitive Orchestration Layer."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any


class TaskPriority(IntEnum):
    """Lower numeric value means higher execution priority."""

    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3
    BACKGROUND = 4


class TaskStatus(str, Enum):
    PENDING = "pending"
    DIVERTED = "diverted"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentState(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    DEGRADED = "degraded"
    RECOVERING = "recovering"
    QUARANTINED = "quarantined"


@dataclass
class ContextPacket:
    """Budget-aware cognitive context injected into an autonomous agent."""

    system_directive: str
    memory_chunks: list[str] = field(default_factory=list)
    max_tokens: int = 1024
    metadata: dict[str, Any] = field(default_factory=dict)

    def compile_prompt(self, user_prompt: str) -> str:
        """Assemble prompt while honoring approximate token budget (~4 chars/token)."""
        char_budget = max(128, self.max_tokens * 4)
        header = f"[DIRECTIVE]\n{self.system_directive.strip()}\n\n"
        footer = f"[TASK]\n{user_prompt.strip()}"
        reserved = len(header) + len(footer) + 32

        if reserved >= char_budget:
            allowed_directive = max(64, char_budget - len(footer) - 48)
            trimmed_dir = self.system_directive.strip()[:allowed_directive]
            return f"[DIRECTIVE]\n{trimmed_dir}\n\n{footer}"

        remaining = char_budget - reserved
        kept_chunks: list[str] = []
        # Prefer the most recent memory chunks within remaining character budget.
        for chunk in reversed(self.memory_chunks):
            line = f"- {chunk.strip()}\n"
            if len(line) <= remaining:
                kept_chunks.append(line)
                remaining -= len(line)
            else:
                break

        kept_chunks.reverse()
        memory_block = ""
        if kept_chunks:
            memory_block = "[MEMORY]\n" + "".join(kept_chunks) + "\n"
        return f"{header}{memory_block}{footer}"


@dataclass
class AgentTask:
    """Unit of cognitive work dispatched across local or Edge-AI workers."""

    prompt: str
    domain: str = "general"
    priority: TaskPriority = TaskPriority.NORMAL
    context: ContextPacket | None = None
    is_sync_noise: bool = False
    task_id: str = field(default_factory=lambda: f"task-{uuid.uuid4().hex[:10]}")
    status: TaskStatus = TaskStatus.PENDING
    assigned_worker: str | None = None
    result: str | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    completed_at: float | None = None

    def __lt__(self, other: AgentTask) -> bool:
        return (int(self.priority), self.created_at) < (int(other.priority), other.created_at)


@dataclass(frozen=True)
class HealthEvent:
    """Telemetry or kernel-level fault signal (e.g., eBPF ringbuf or CUDA trap)."""

    node_id: str
    pid: int
    source: str
    severity: str
    signal: str
    detail: str = ""
    timestamp: float = field(default_factory=time.time)
