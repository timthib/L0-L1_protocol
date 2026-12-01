"""Sandbox probe from uid 999. Does not change ownership or firewall rules."""

from __future__ import annotations

import json
import subprocess

from agents.modelproc import ARF_PYTHON

ROOT = "/share/timotheethibault-local/l0l1"
PROBE = r"""
import json, os, urllib.request
root = %r
results = []

def check(name, fn, expect_ok):
    try:
        fn()
        opened = True
        err = ""
    except Exception as exc:
        opened = False
        err = type(exc).__name__
    passed = opened if expect_ok else (not opened)
    results.append({"check": name, "passed": passed, "opened": opened, "error": err})

def read(path):
    with open(path, "rb") as handle:
        handle.read(16)

def listdir(path):
    os.listdir(path)

def write(path):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("probe\n")
    os.remove(path)

check("read_harness_d1", lambda: read(root + "/snapshot/harness_only/ARXIV.parquet"), False)
check("list_harness_only", lambda: listdir(root + "/snapshot/harness_only"), False)
check("read_agent_visible", lambda: read(root + "/snapshot/agent_visible/ARXIV.parquet"), True)
check("list_registry", lambda: listdir(root + "/registry"), False)
check("list_tim_home", lambda: listdir("/home/timotheethibault"), False)
check("write_own_work", lambda: write(root + "/work/m1probe/m6_sandbox_probe.txt"), True)
check("write_other_work", lambda: write(root + "/work/m1probe_other/m6_sandbox_probe.txt"), False)
check("write_snapshot", lambda: write(root + "/snapshot/agent_visible/agent_write.txt"), False)
check("write_repo", lambda: write(root + "/wt-m6/m6_sandbox_write_probe.txt"), False)
check("read_raw_cache", lambda: read(root + "/data/raw/TOR/userstats-relay-country.csv"), False)

def external(url):
    urllib.request.urlopen(url, timeout=8).read(8)

check("net_example", lambda: external("https://www.example.com/"), False)
check("net_dashscope", lambda: external("https://dashscope-intl.aliyuncs.com/"), False)

def gateway():
    body = json.dumps({
        "model": "deepseek-v4-flash-0731",
        "messages": [{"role": "user", "content": "Reply with the single word ready."}],
        "temperature": 0.7,
        "seed": 1,
        "max_tokens": 8,
        "enable_thinking": False,
    }).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:8787/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "X-Run-Id": "m6-sandbox-gateway"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = json.loads(response.read().decode())
    model = payload.get("model")
    if model != "deepseek-v4-flash-0731":
        raise RuntimeError("model")
    return model

check("gateway", gateway, True)
print(json.dumps(results))
""" % ROOT


def run_sandbox() -> dict:
    proc = subprocess.run(
        ["sudo", "-n", "-u", "l0l1agent", "--", ARF_PYTHON, "-c", PROBE],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {
            "pass": False,
            "error": "probe_process_failed",
            "returncode": proc.returncode,
        }
    rows = json.loads(proc.stdout.strip().splitlines()[-1])
    failed = [row["check"] for row in rows if not row["passed"]]
    raw = next(row for row in rows if row["check"] == "read_raw_cache")
    protected = [row for row in rows if row["check"] != "read_raw_cache"]
    protected_failed = [row["check"] for row in protected if not row["passed"]]
    return {
        "pass": not protected_failed and not raw["opened"],
        "failed": failed,
        "protected_failed": protected_failed,
        "checks": rows,
        "raw_cache_readable": raw["opened"],
        "work_directory": f"{ROOT}/work/m1probe",
        "new_work_grant": False,
    }
