#!/usr/bin/env python3
"""What can measure per-process GPU time inside this LXC container?

Checks nvidia-smi accounting mode, whether compute-app PIDs exist in this
PID namespace, and NVML process-utilisation samples. Runs a short driver-API
kernel on the quietest GPU so the PID comparison is about our own process.
Restores accounting mode if it was changed.

Usage: setup/probes/06_gpu_accounting.py
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time

import pynvml

PTX = b"""
.version 7.4
.target sm_86
.address_size 64
.visible .entry burn(.param .u64 cycles)
{
    .reg .pred %p;
    .reg .u64 %start, %now, %limit, %cycles;
    ld.param.u64 %cycles, [cycles];
    mov.u64 %start, %clock64;
    add.u64 %limit, %start, %cycles;
spin:
    mov.u64 %now, %clock64;
    setp.lt.u64 %p, %now, %limit;
    @%p bra spin;
    ret;
}
"""


def nspid() -> str:
    for line in open("/proc/self/status", encoding="utf-8"):
        if line.startswith("NSpid:"):
            return line.split(":", 1)[1].strip()
    return ""


def smi_compute_apps() -> list[dict]:
    proc = subprocess.run(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
            "--format=csv,noheader,nounits",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    rows = []
    for line in proc.stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            pid = int(parts[1])
        except ValueError:
            continue
        rows.append(
            {
                "gpu_uuid": parts[0],
                "pid": pid,
                "name": parts[2],
                "memory_mib": parts[3],
                "in_proc": os.path.isdir(f"/proc/{pid}"),
            }
        )
    return rows


def gpu_rows() -> list[dict]:
    proc = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.used,utilization.gpu,accounting.mode",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    rows = []
    for line in proc.stdout.splitlines():
        index, uuid, mem, util, mode = [p.strip() for p in line.split(",")]
        rows.append(
            {
                "index": int(index),
                "uuid": uuid,
                "memory_mib": int(mem),
                "util": int(util),
                "accounting_mode": mode,
            }
        )
    return rows


def pick_gpu(rows: list[dict]) -> dict | None:
    # Avoid a GPU another tenant is filling. A small idle context is acceptable.
    quiet = [r for r in rows if r["memory_mib"] < 4000 and r["util"] <= 15]
    if not quiet:
        return None
    return sorted(quiet, key=lambda r: (r["util"], r["memory_mib"]))[0]


def run_kernel(index: int, cycles: int = 2_500_000_000) -> dict:
    cuda = ctypes.CDLL("libcuda.so.1")
    cuda.cuInit.argtypes = [ctypes.c_uint]
    cuda.cuInit.restype = ctypes.c_int
    cuda.cuDeviceGet.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_int]
    cuda.cuDeviceGet.restype = ctypes.c_int
    cuda.cuCtxCreate_v2.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint, ctypes.c_int]
    cuda.cuCtxCreate_v2.restype = ctypes.c_int
    cuda.cuModuleLoadData.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    cuda.cuModuleLoadData.restype = ctypes.c_int
    cuda.cuModuleGetFunction.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.c_char_p,
    ]
    cuda.cuModuleGetFunction.restype = ctypes.c_int
    cuda.cuLaunchKernel.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    cuda.cuLaunchKernel.restype = ctypes.c_int
    cuda.cuCtxSynchronize.restype = ctypes.c_int
    cuda.cuCtxDestroy_v2.argtypes = [ctypes.c_void_p]
    cuda.cuCtxDestroy_v2.restype = ctypes.c_int

    rc = cuda.cuInit(0)
    if rc != 0:
        return {"launched": False, "error": f"cuInit {rc}"}
    device = ctypes.c_int()
    rc = cuda.cuDeviceGet(ctypes.byref(device), index)
    if rc != 0:
        return {"launched": False, "error": f"cuDeviceGet {rc}"}
    ctx = ctypes.c_void_p()
    rc = cuda.cuCtxCreate_v2(ctypes.byref(ctx), 0, device)
    if rc != 0:
        return {"launched": False, "error": f"cuCtxCreate {rc}"}
    try:
        module = ctypes.c_void_p()
        buf = ctypes.create_string_buffer(PTX)
        rc = cuda.cuModuleLoadData(ctypes.byref(module), buf)
        if rc != 0:
            return {"launched": False, "error": f"cuModuleLoadData {rc}"}
        fn = ctypes.c_void_p()
        rc = cuda.cuModuleGetFunction(ctypes.byref(fn), module, b"burn")
        if rc != 0:
            return {"launched": False, "error": f"cuModuleGetFunction {rc}"}
        arg = ctypes.c_uint64(cycles)
        params = (ctypes.c_void_p * 1)(ctypes.cast(ctypes.pointer(arg), ctypes.c_void_p))
        before = {row["pid"] for row in smi_compute_apps()}
        rc = cuda.cuLaunchKernel(fn, 1, 1, 1, 128, 1, 1, 0, None, params, None)
        if rc != 0:
            return {"launched": False, "error": f"cuLaunchKernel {rc}"}
        utils = []
        deadline = time.perf_counter() + 1.2
        while time.perf_counter() < deadline:
            proc = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            for line in proc.stdout.splitlines():
                gpu_i, gpu_u = [part.strip() for part in line.split(",")]
                if int(gpu_i) == index:
                    utils.append(int(gpu_u))
            time.sleep(0.15)
        during = smi_compute_apps()
        mine = [row for row in during if row["pid"] == os.getpid()]
        new_rows = [row for row in during if row["pid"] not in before]
        sync_rc = cuda.cuCtxSynchronize()
        return {
            "launched": True,
            "sync_rc": sync_rc,
            "container_pid": os.getpid(),
            "nspid": nspid(),
            "smi_shows_container_pid": bool(mine),
            "new_pids_during_kernel": [
                {"pid": row["pid"], "in_proc": row["in_proc"], "memory_mib": row["memory_mib"]}
                for row in new_rows
            ],
            "chosen_gpu_util_samples": utils,
            "chosen_gpu_util_max": max(utils) if utils else None,
        }
    finally:
        cuda.cuCtxDestroy_v2(ctx)


def nvml_probe(index: int, launch: bool) -> dict:
    pynvml.nvmlInit()
    handle = pynvml.nvmlDeviceGetHandleByIndex(index)
    original = int(pynvml.nvmlDeviceGetAccountingMode(handle))
    report: dict = {"accounting_mode_before": original, "index": index}
    changed = False
    try:
        try:
            pynvml.nvmlDeviceSetAccountingMode(handle, pynvml.NVML_FEATURE_ENABLED)
            changed = int(pynvml.nvmlDeviceGetAccountingMode(handle)) == pynvml.NVML_FEATURE_ENABLED
            report["accounting_mode_set_ok"] = changed
        except pynvml.NVMLError as exc:
            report["accounting_mode_set_ok"] = False
            report["accounting_mode_error"] = str(exc)
        samples_before = _process_util(handle)
        kernel = run_kernel(index) if launch else {"launched": False, "error": "not launched"}
        report["kernel"] = kernel
        time.sleep(0.2)
        samples_after = _process_util(handle)
        report["process_samples_after"] = samples_after
        our_samples = [
            s for s in samples_after if s.get("pid") == os.getpid()
        ]
        report["our_pid_in_process_utilization"] = bool(our_samples)
        report["our_samples"] = our_samples
        stamps = sorted(
            {
                s["timeStamp"]
                for s in samples_before + samples_after
                if isinstance(s, dict) and "timeStamp" in s
            }
        )
        if len(stamps) >= 2:
            report["sample_timestamp_delta_us"] = stamps[-1] - stamps[0]
        if changed:
            try:
                stats = pynvml.nvmlDeviceGetAccountingStats(handle, os.getpid())
                report["accounting_stats"] = {
                    "gpuUtilization": int(stats.gpuUtilization),
                    "time_ms": int(stats.time),
                    "isRunning": int(stats.isRunning),
                    "maxMemoryUsage": int(stats.maxMemoryUsage),
                }
            except pynvml.NVMLError as exc:
                report["accounting_stats_error"] = str(exc)
        procs = []
        try:
            for proc in pynvml.nvmlDeviceGetComputeRunningProcesses(handle):
                pid = int(proc.pid)
                procs.append(
                    {
                        "pid": pid,
                        "in_proc": os.path.isdir(f"/proc/{pid}"),
                        "used_bytes": int(proc.usedGpuMemory or 0),
                    }
                )
        except pynvml.NVMLError as exc:
            report["running_processes_error"] = str(exc)
        report["running_processes"] = procs
        report["our_pid_in_running_processes"] = any(p["pid"] == os.getpid() for p in procs)
    finally:
        if changed:
            try:
                pynvml.nvmlDeviceSetAccountingMode(handle, original)
            except pynvml.NVMLError as exc:
                report["accounting_restore_error"] = str(exc)
        try:
            report["accounting_mode_after"] = int(pynvml.nvmlDeviceGetAccountingMode(handle))
        except pynvml.NVMLError as exc:
            report["accounting_mode_after_error"] = str(exc)
        pynvml.nvmlShutdown()
    return report


def _process_util(handle) -> list[dict]:
    try:
        samples = pynvml.nvmlDeviceGetProcessUtilization(handle, 0)
    except pynvml.NVMLError as exc:
        return [{"error": str(exc)}]
    out = []
    for sample in samples:
        out.append(
            {
                "pid": int(sample.pid),
                "timeStamp": int(sample.timeStamp),
                "smUtil": int(sample.smUtil),
                "memUtil": int(sample.memUtil),
                "in_proc": os.path.isdir(f"/proc/{int(sample.pid)}"),
            }
        )
    return out


def main() -> int:
    rows = gpu_rows()
    apps = smi_compute_apps()
    foreign = [a for a in apps if not a["in_proc"]]
    local = [a for a in apps if a["in_proc"]]
    chosen = pick_gpu(rows)
    print(
        json.dumps(
            {
                "nspid": nspid(),
                "container_pid": os.getpid(),
                "gpus": rows,
                "compute_apps": len(apps),
                "compute_apps_not_in_pid_namespace": len(foreign),
                "compute_apps_in_pid_namespace": len(local),
            },
            indent=2,
        )
    )
    if chosen is None:
        print("RESULT gpu_kernel=SKIPPED no quiet gpu")
        print("GPU_PROBE_DONE")
        return 0
    print(f"RESULT chosen_gpu={chosen['index']} util={chosen['util']} mem={chosen['memory_mib']}")
    report = nvml_probe(chosen["index"], launch=True)
    kernel = report.get("kernel") or {}
    print(json.dumps(report, indent=2))
    mode_after = report.get("accounting_mode_after")
    mode_before = report.get("accounting_mode_before")
    print(f"RESULT accounting_mode_before={mode_before} set_ok={report.get('accounting_mode_set_ok')} after={mode_after}")
    print(f"RESULT smi_shows_our_container_pid={kernel.get('smi_shows_container_pid')}")
    print(f"RESULT chosen_gpu_util_max={kernel.get('chosen_gpu_util_max')} samples={kernel.get('chosen_gpu_util_samples')}")
    print(f"RESULT nvml_process_util_shows_our_pid={report.get('our_pid_in_process_utilization')}")
    print(f"RESULT nvml_running_shows_our_pid={report.get('our_pid_in_running_processes')}")
    if mode_before == 0 and mode_after not in (0, None):
        print("RESULT accounting_mode_left_enabled=YES")
        return 1
    print("GPU_PROBE_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
