"""CPU, memory and graphics card usage. AMD cards are read through Windows' own performance counters."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import threading

import psutil

from .media import NO_WINDOW

PS = r"""
$ErrorActionPreference='SilentlyContinue'
$g=Get-CimInstance Win32_VideoController | Where-Object {$_.Name -notmatch 'Basic|Remote|Virtual'} | Select-Object -First 1
$total=(Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -Name 'HardwareInformation.qwMemorySize').'HardwareInformation.qwMemorySize' | Sort-Object -Descending | Select-Object -First 1
while($true){
 $e=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine
 $m=(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | Measure-Object DedicatedUsage -Maximum).Maximum
 $u=($e | Group-Object {($_.Name -split 'engtype_')[-1]} | ForEach-Object {($_.Group | Measure-Object UtilizationPercentage -Sum).Sum} | Measure-Object -Maximum).Maximum
 @{name=$g.Name;usage=$u;used=$m;total=$total} | ConvertTo-Json -Compress
 Start-Sleep -Seconds 4
}
"""


class System:
    def __init__(self) -> None:
        self.gpu: dict | None = None
        self.p: subprocess.Popen | None = None
        psutil.cpu_percent()
        if sys.platform == "win32":
            threading.Thread(target=self._watch, daemon=True, name="gpu").start()

    def _watch(self) -> None:
        try:
            self.p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            for line in self.p.stdout:
                try:
                    j = json.loads(line)
                    self.gpu = {"name": j.get("name"), "percent": min(100, float(j["usage"])) if j.get("usage") is not None else None,
                                "used": j.get("used"), "total": j.get("total")}
                except ValueError:
                    continue
        except OSError:
            self.gpu = None

    def read(self) -> dict:
        m = psutil.virtual_memory()
        return {"cpu": psutil.cpu_percent(), "cores": psutil.cpu_count(), "ram_used": m.total - m.available, "ram_total": m.total, "gpu": self.gpu,
                "platform": f"{platform.system()} {platform.release()}"}

    def close(self) -> None:
        if self.p and self.p.poll() is None:
            self.p.terminate()


def lower_priority() -> None:
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 5)
    except (psutil.Error, OSError):
        pass
