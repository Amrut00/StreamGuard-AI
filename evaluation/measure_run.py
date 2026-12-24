"""Run the unchanged WebPII scanner with process and device resource sampling."""

import ctypes
import os
from threading import Thread
from time import perf_counter, process_time

import run_webpii
from benchmarks.resources import start_gpu_monitor


def main():
    # Drain the utility pipe throughout long evaluations so it cannot fill up.
    gpu = start_gpu_monitor()
    samples = []

    def read():
        for line in gpu.stdout:
            fields = line.strip().split(",")
            if len(fields) == 2 and all(x.strip().isdigit() for x in fields):
                samples.append(tuple(map(int, fields)))

    if gpu:
        reader = Thread(target=read)
        reader.start()
    start, cpu = perf_counter(), process_time()
    try:
        run_webpii.main()
    finally:
        seconds = perf_counter() - start
        print("Process CPU %", round(100 * (process_time()-cpu) / seconds / os.cpu_count(), 2))
        counters = (ctypes.c_size_t * 12)()
        if ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(-1), ctypes.byref(counters), ctypes.sizeof(counters)):
            print("Process peak working set MiB", round(counters[1] / 2**20))
        if gpu:
            gpu.terminate()
            reader.join()
            gpu.wait()
            if samples:
                memory, usage = zip(*samples)
                print("Device peak MiB / GPU %", max(memory), round(sum(usage)/len(usage), 2))


if __name__ == "__main__":
    main()
