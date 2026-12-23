"""Windows working set and optional device-wide NVIDIA sampling."""

import ctypes
import subprocess

import numpy as np


def working_set() -> float:
    """Read the current process working set in MiB on 64-bit Windows."""
    # PROCESS_MEMORY_COUNTERS starts with two DWORDs, then peak and current working set.
    counters = (ctypes.c_size_t * 12)()
    if ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(-1), ctypes.byref(counters), ctypes.sizeof(counters)
    ):
        return counters[2] / 2**20
    return 0


def start_gpu_monitor() -> subprocess.Popen | None:
    """Sample every half second if the NVIDIA utility is available."""
    try:
        return subprocess.Popen(
            ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits", "-lms", "500"],
            stdout=subprocess.PIPE,
            text=True,
        )
    except OSError:
        return None


def report_gpu(monitor: subprocess.Popen | None, label: str) -> None:
    if monitor is None:
        return
    monitor.terminate()
    samples = []
    for line in monitor.communicate()[0].splitlines():
        fields = line.split(",")
        if len(fields) == 2 and all(value.strip().isdigit() for value in fields):
            samples.append(tuple(map(int, fields)))
    if samples:
        memory, usage = zip(*samples)
        print(label, max(memory), round(np.mean(usage), 1))
