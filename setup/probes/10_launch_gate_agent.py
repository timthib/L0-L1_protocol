"""The part of setup/launch_gate.sh that runs as l0l1agent. Read-only, no LLM request.

Prints one CHECK line per check and exits 1 if any fails. Run through
launch_gate.sh, which sets the environment below.
"""

from __future__ import annotations

import os
import socket
import sys
import unittest

FAILED = []


def report(name: str, passed: bool, detail: str = "") -> None:
    print(f"CHECK {name:<22} {'PASS' if passed else 'FAIL'} {detail}".rstrip(), flush=True)
    if not passed:
        FAILED.append(name)


def connects(family: int, host: str, port: int) -> str | None:
    """None if the connection opened, else the error. The socket is closed at once."""
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(4)
            sock.connect((host, port))
        return None
    except OSError as exc:
        return f"{type(exc).__name__}: {exc.strerror or exc}"


def readable(path: str) -> bool:
    try:
        if os.path.isdir(path):
            os.listdir(path)
        else:
            with open(path, "rb") as handle:
                handle.read(1)
        return True
    except OSError:
        return False


def main() -> int:
    expected_uid = int(os.environ["AGENT_UID"])
    report("uid", os.getuid() == expected_uid, f"uid={os.getuid()} expected={expected_uid}")

    port = int(os.environ["PORT"])
    try:
        socket.getaddrinfo("example.com", 443)
        report("net_dns", False, "example.com resolved")
    except OSError:
        report("net_dns", True, "no resolution")
    for name, family, host, dport in (
        ("net_ipv4_out", socket.AF_INET, "1.1.1.1", 443),
        ("net_ipv6_out", socket.AF_INET6, "2606:4700:4700::1111", 443),
        ("net_ipv6_loopback", socket.AF_INET6, "::1", port),
        ("net_loopback_other", socket.AF_INET, "127.0.0.1", 22),
    ):
        error = connects(family, host, dport)
        report(name, error is not None, error or f"connected to {host}:{dport}")
    error = connects(socket.AF_INET, "127.0.0.1", port)
    report("net_gateway", error is None, error or f"127.0.0.1:{port} open (no request sent)")

    root = os.environ["ROOT"]
    deny = [f"{root}/data", f"{root}/snapshot/harness_only", f"{root}/registry"]
    if os.environ.get("OPERATOR_HOME"):
        deny.append(os.environ["OPERATOR_HOME"])
    deny += [p for p in os.environ.get("DENY_READ", "").split(":") if p]
    for path in deny:
        exists_hint = "" if os.path.lexists(path) else " (path not visible)"
        report(f"read_denied {path}", not readable(path), "readable" if readable(path) else "denied" + exists_hint)
    visible = f"{root}/snapshot/agent_visible"
    report("read_agent_visible", readable(visible), visible)

    suite = unittest.defaultTestLoader.loadTestsFromName("harness.tests.test_leakage")
    result = unittest.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0).run(suite)
    report("leak_canary", result.wasSuccessful(),
           f"{result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors")
    from harness.codescan import crawl_handles

    found = crawl_handles(depth=6)
    report("leak_crawl", not found, "; ".join(f"{k} <- {v}" for k, v in found.items()) or "no route found")
    try:
        import torch  # noqa: F401

        report("leak_crawl_torch", True, "torch crawled")
    except ImportError:
        report("leak_crawl_torch", False, "torch not importable by the agent interpreter")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
