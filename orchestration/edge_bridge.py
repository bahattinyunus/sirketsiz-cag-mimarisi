"""Edge-AI hardware telemetry and local LLM backend adapters."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareTelemetry:
    """Detected hardware capabilities of the Sovereign Node."""

    os_name: str
    arch: str
    cpu_cores: int
    ram_gb: float
    has_cuda: bool
    vram_gb: float
    has_ebpf: bool
    device_class: str


def _detect_ram_gb() -> float:
    sys_name = platform.system()
    if sys_name == "Windows":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                return round(stat.ullTotalPhys / (1024**3), 2)
        except Exception:
            pass
    elif os.path.exists("/proc/meminfo"):
        try:
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024**2), 2)
        except Exception:
            pass
    return 8.0


def _detect_cuda() -> tuple[bool, float]:
    nvsmi = shutil.which("nvidia-smi")
    if nvsmi:
        try:
            proc = subprocess.run(
                [nvsmi, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                vram_mb = sum(
                    float(line.strip())
                    for line in proc.stdout.strip().splitlines()
                    if line.strip()
                )
                return True, round(vram_mb / 1024.0, 2)
        except Exception:
            pass
    if os.path.exists("/etc/nv_tegra_release"):
        return True, 8.0
    return False, 0.0


def detect_local_hardware() -> HardwareTelemetry:
    """Inspect local CPU, RAM, CUDA/Jetson, and eBPF kernel availability."""
    os_name = platform.system()
    arch = platform.machine() or "unknown"
    cpu_cores = os.cpu_count() or 1
    ram_gb = _detect_ram_gb()
    has_cuda, vram_gb = _detect_cuda()
    has_ebpf = os_name == "Linux" and os.path.exists("/sys/kernel/btf/vmlinux")

    if os.path.exists("/etc/nv_tegra_release") or ("aarch64" in arch.lower() and has_cuda):
        device_class = "jetson-edge"
    elif has_cuda and vram_gb >= 12.0:
        device_class = "workstation-gpu"
    else:
        device_class = "nomad-laptop"

    return HardwareTelemetry(
        os_name=os_name,
        arch=arch,
        cpu_cores=cpu_cores,
        ram_gb=ram_gb,
        has_cuda=has_cuda,
        vram_gb=vram_gb,
        has_ebpf=has_ebpf,
        device_class=device_class,
    )


@dataclass(frozen=True)
class EdgeResponse:
    """Response returned from a local or remote Edge-AI inference backend."""

    content: str
    model: str
    backend: str
    latency_ms: float
    tokens_used: int


class EdgeLLMBackend(ABC):
    """Abstract interface for local or edge LLM inference engines."""

    @abstractmethod
    def generate(self, prompt: str, domain: str = "general") -> EdgeResponse:
        """Run inference on compiled prompt and return structured EdgeResponse."""


class LocalHeuristicBackend(EdgeLLMBackend):
    """Zero-dependency offline Edge-AI simulator for deterministic local execution & CI."""

    def __init__(self, model_name: str = "sovereign-edge-sim-v1") -> None:
        self.model_name = model_name

    def generate(self, prompt: str, domain: str = "general") -> EdgeResponse:
        start = time.perf_counter()
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:10]
        last_line = [ln.strip() for ln in prompt.splitlines() if ln.strip()][-1]
        tokens = max(12, len(prompt.split()) + 16)
        content = (
            f"[{domain.upper()}|EDGE-OUT:{digest}] "
            f"Processed autonomous directive: '{last_line[:96]}'"
        )
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return EdgeResponse(
            content=content,
            model=self.model_name,
            backend="local_heuristic",
            latency_ms=latency_ms,
            tokens_used=tokens,
        )


class OllamaBackend(EdgeLLMBackend):
    """HTTP adapter for a locally running Ollama daemon (e.g., on Jetson Orin Nano)."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2",
        timeout_sec: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_sec = timeout_sec

    def generate(self, prompt: str, domain: str = "general") -> EdgeResponse:
        start = time.perf_counter()
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Ollama edge backend unreachable at {self.base_url}: {exc}") from exc

        text = str(data.get("response", "")).strip()
        tokens = int(data.get("eval_count", max(1, len(text.split()))))
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return EdgeResponse(
            content=text,
            model=self.model,
            backend="ollama",
            latency_ms=latency_ms,
            tokens_used=tokens,
        )


class OpenAICompatibleBackend(EdgeLLMBackend):
    """Adapter for llama.cpp server, vLLM, or TensorRT-LLM OpenAI-compatible endpoints."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        model: str = "local-model",
        api_key: str = "",
        timeout_sec: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_sec = timeout_sec

    def generate(self, prompt: str, domain: str = "general") -> EdgeResponse:
        start = time.perf_counter()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"OpenAI-compatible backend unreachable at {self.base_url}: {exc}"
            ) from exc

        choices = data.get("choices", [])
        text = choices[0]["message"]["content"].strip() if choices else ""
        usage = data.get("usage", {})
        tokens = int(usage.get("total_tokens", max(1, len(text.split()))))
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return EdgeResponse(
            content=text,
            model=self.model,
            backend="openai_compatible",
            latency_ms=latency_ms,
            tokens_used=tokens,
        )
