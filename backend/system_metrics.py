"""Hardware detection and live resource metrics. Never assumes hardware: everything is measured."""
from __future__ import annotations

import platform
import shutil
import subprocess
from functools import lru_cache

import psutil


def gpu_info() -> list[dict]:
    """NVIDIA GPUs via nvidia-smi (ships with the driver). Empty list if none or not installed."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5:
            def num(x: str) -> float | None:
                try:
                    return float(x)
                except ValueError:
                    return None
            gpus.append({"name": parts[0], "vram_total_mb": num(parts[1]), "vram_used_mb": num(parts[2]),
                         "utilization_pct": num(parts[3]), "temperature_c": num(parts[4])})
    return gpus


@lru_cache(maxsize=1)
def static_hardware() -> dict:
    return {"os": f"{platform.system()} {platform.release()}", "machine": platform.machine(),
            "cpu": platform.processor() or platform.machine(), "cpu_cores": psutil.cpu_count(logical=False),
            "cpu_threads": psutil.cpu_count(logical=True),
            "ram_total_gb": round(psutil.virtual_memory().total / 1e9, 1)}


def snapshot(data_dir) -> dict:
    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(data_dir)
    proc = psutil.Process()
    return {
        "hardware": static_hardware(),
        "cpu_pct": psutil.cpu_percent(interval=None),
        "ram_used_gb": round(vm.used / 1e9, 1), "ram_pct": vm.percent,
        "disk_free_gb": round(disk.free / 1e9, 1), "disk_total_gb": round(disk.total / 1e9, 1),
        "backend_rss_mb": round(proc.memory_info().rss / 1e6, 1),
        "gpus": gpu_info(),
    }


def recommend_model(ram_gb: float, gpus: list[dict], disk_free_gb: float) -> dict:
    """Pick an Ollama model that fits the measured hardware (conservative: leaves room for voice + UI)."""
    vram_gb = max(((g.get("vram_total_mb") or 0) / 1024 for g in gpus), default=0)
    if disk_free_gb < 6:
        return {"model": "qwen3:1.7b", "size_gb": 1.4, "reason": f"Only {disk_free_gb} GB disk free; smallest capable model."}
    if vram_gb >= 11.5:
        return {"model": "qwen3:14b", "size_gb": 9.3, "reason": f"{vram_gb:.0f} GB VRAM fits a 14B model on GPU."}
    if vram_gb >= 7.5:
        return {"model": "qwen3:8b", "size_gb": 5.2,
                "reason": f"{vram_gb:.0f} GB VRAM fits an 8B model; use qwen3:4b if you also run speech on GPU."}
    if vram_gb >= 5.5 or ram_gb >= 16:
        return {"model": "qwen3:4b", "size_gb": 2.5, "reason": "Balanced choice for this GPU/RAM."}
    return {"model": "qwen3:1.7b", "size_gb": 1.4, "reason": "Limited GPU and RAM; smallest capable model."}
