"""System Health & Automation Agent using psutil, nvidia-smi, and lightweight thresholds."""
from __future__ import annotations

import re
import subprocess
import time

import psutil

from agents.base_agent import AgentRequest, AgentResponse, BaseAgent


def collect_system_metrics() -> dict:
    cpu_pct = psutil.cpu_percent(interval=0.15)
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    bat = psutil.sensors_battery()
    uptime_s = max(0, int(time.time() - psutil.boot_time()))
    hrs, rem = divmod(uptime_s // 60, 60)
    days, hrs = divmod(hrs, 24)
    uptime_str = f"{days}d {hrs}h {rem}m" if days else f"{hrs}h {rem}m"

    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            mem_mb = (p.info["memory_info"].rss or 0) / (1024 * 1024)
            procs.append((p.info["name"] or "unknown", round(mem_mb, 1)))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x[1], reverse=True)

    gpu_util, gpu_temp, vram_used, vram_total = None, None, None, None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            timeout=2.5, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        if out:
            u, t, mu, mt = [float(x.strip()) for x in out.splitlines()[0].split(",")[:4]]
            gpu_util, gpu_temp, vram_used, vram_total = int(u), int(t), round(mu / 1024, 2), round(mt / 1024, 2)
    except Exception:
        pass

    return {
        "cpu_pct": round(cpu_pct, 1),
        "ram_pct": round(vm.percent, 1),
        "ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 1),
        "ram_total_gb": round(vm.total / (1024 ** 3), 1),
        "disk_free_gb": round(disk.free / (1024 ** 3), 1),
        "disk_total_gb": round(disk.total / (1024 ** 3), 1),
        "disk_pct": round(disk.percent, 1),
        "battery_pct": bat.percent if bat else None,
        "plugged": bat.power_plugged if bat else True,
        "uptime": uptime_str,
        "top_procs": procs[:5],
        "gpu_util": gpu_util,
        "gpu_temp": gpu_temp,
        "vram_used_gb": vram_used,
        "vram_total_gb": vram_total,
    }


class SystemAgent(BaseAgent):
    name = "system_agent"
    display_name = "System Health & Automation"
    status_label = "Checking System"
    description = "Monitors CPU, RAM, GPU temperature, VRAM, storage, and resource-heavy processes."
    capabilities = ("cpu_ram_gpu", "storage_check", "heavy_processes", "slow_pc_diagnosis")

    def __init__(self, model_manager=None):
        self.model_manager = model_manager

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        if intent == "system_health":
            return True
        low = (prompt or "").casefold()
        return bool(re.search(
            r"\b(computer slow|pc slow|running slow|how much ram|ram usage|memory usage|"
            r"gpu temp|gpu temperature|vram|cpu usage|storage|disk space|free space|"
            r"consuming the most memory|most ram|system health|health report)\b",
            low,
        ))

    def handle(self, request: AgentRequest) -> AgentResponse:
        m = collect_system_metrics()
        low = request.prompt.casefold()
        top_name, top_mb = m["top_procs"][0] if m["top_procs"] else ("none", 0)

        if "gpu temp" in low or "gpu temperature" in low:
            if m["gpu_temp"] is not None:
                txt = f"Your GPU temperature is {m['gpu_temp']}°C with {m['gpu_util']}% utilization and {m['vram_used_gb']} GB of {m['vram_total_gb']} GB VRAM in use."
            else:
                txt = "GPU temperature is unavailable right now."
            return AgentResponse(self.name, txt, data=m)

        if "most memory" in low or "most ram" in low:
            top3 = ", ".join(f"{n} ({mb:.0f} MB)" for n, mb in m["top_procs"][:3])
            return AgentResponse(self.name, f"{top_name} is using the most memory at {top_mb:.0f} MB. Top processes: {top3}.", data=m)

        if "how much ram" in low or "ram usage" in low or "memory usage" in low:
            return AgentResponse(self.name, f"You're using {m['ram_pct']}% RAM ({m['ram_used_gb']} GB of {m['ram_total_gb']} GB). Top consumer: {top_name}.", data=m)

        if "storage" in low or "disk" in low or "free space" in low:
            warn = " Storage is getting low." if m["disk_free_gb"] < 20 else ""
            return AgentResponse(self.name, f"Drive C has {m['disk_free_gb']} GB free out of {m['disk_total_gb']} GB ({m['disk_pct']}% used).{warn}", data=m)

        if "slow" in low:
            bottlenecks = []
            if m["cpu_pct"] >= 75:
                bottlenecks.append(f"high CPU load ({m['cpu_pct']}%)")
            if m["ram_pct"] >= 82:
                bottlenecks.append(f"high RAM usage ({m['ram_pct']}%, led by {top_name} at {top_mb:.0f} MB)")
            if m["disk_free_gb"] < 15:
                bottlenecks.append(f"low disk space ({m['disk_free_gb']} GB free)")
            if m["gpu_temp"] and m["gpu_temp"] >= 83:
                bottlenecks.append(f"high GPU temperature ({m['gpu_temp']}°C)")
            if bottlenecks:
                txt = "Your PC may feel slow due to " + " and ".join(bottlenecks) + "."
            else:
                txt = f"System metrics look healthy: CPU {m['cpu_pct']}%, RAM {m['ram_pct']}%, {m['disk_free_gb']} GB free. {top_name} uses the most memory ({top_mb:.0f} MB)."
            return AgentResponse(self.name, txt, data=m)

        gpu_part = f" GPU {m['gpu_util']}% at {m['gpu_temp']}°C ({m['vram_used_gb']}/{m['vram_total_gb']} GB VRAM)." if m["gpu_temp"] is not None else ""
        txt = f"System health: CPU {m['cpu_pct']}%, RAM {m['ram_pct']}% ({m['ram_used_gb']}/{m['ram_total_gb']} GB), C: {m['disk_free_gb']} GB free, uptime {m['uptime']}.{gpu_part}"
        return AgentResponse(self.name, txt, data=m)
