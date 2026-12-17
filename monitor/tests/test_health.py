from __future__ import annotations

import json
import os
import time

from monitor import health

OK_LOG = """[seed_chain] start Fri Dec  4 22:00:01 CST 2026
SINGAPORE_OK
[seed_chain] seed 404 already in summary
[seed_chain] extending seed 505 Sat Dec  5 01:10:00 CST 2026
"""


def _write(tmp_path, text, summary=None, age_s=0):
    log = tmp_path / "seed_chain.log"
    log.write_text(text)
    t = time.time() - age_s
    os.utime(log, (t, t))
    s = tmp_path / "pilot_summary.json"
    if summary is not None:
        s.write_text(json.dumps(summary))
    return log, s


def _alive(_):
    return "alive"


def _gone(_):
    return "gone"


def test_healthy_run(tmp_path):
    log, s = _write(tmp_path, OK_LOG, {"config": {"seeds": [101, 202, 303, 404]},
                                       "statistics": {"gates": {"seed_gate_pass": False}}})
    h = health.check(log=log, summary=s, session="m7-seed-22", tmux_fn=_alive)
    assert h.chain_state == "extending" and not h.alerts and h.seeds == [101, 202, 303, 404]


def test_arrearage_and_foreign_endpoint_alert(tmp_path):
    text = OK_LOG + (
        'HTTP Error 400: {"code":"Arrearage","message":"Access denied, please make sure your '
        'account is in good standing."}\n'
        "POST https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions\n"
    )
    log, s = _write(tmp_path, text)
    h = health.check(log=log, summary=s, session=None)
    assert any("billing" in a for a in h.alerts)
    assert any("non-Singapore" in a for a in h.alerts)


def test_singapore_endpoint_is_not_flagged(tmp_path):
    log, s = _write(tmp_path, OK_LOG + "https://dashscope-intl.aliyuncs.com/compatible-mode/v1\n")
    assert not health.check(log=log, summary=s, session=None).foreign_endpoints


def test_crash_stale_and_dead_tmux(tmp_path):
    text = OK_LOG + 'Traceback (most recent call last):\n  File "x"\nSyntaxError: bad\n'
    log, s = _write(tmp_path, text, age_s=3600)
    h = health.check(log=log, summary=s, session="m7-seed-22", tmux_fn=_gone)
    joined = " ".join(h.alerts)
    assert "crash" in joined and "unchanged" in joined and "gone" in joined


def test_api_wait_streak(tmp_path):
    waits = "".join("[seed_chain] waiting for Singapore API now\n" for _ in range(8))
    log, s = _write(tmp_path, "[seed_chain] start x\n" + waits)
    h = health.check(log=log, summary=s, session=None, max_waits=6)
    assert h.chain_state == "waiting_api" and h.consecutive_api_waits == 8
    assert any("Singapore API unhealthy" in a for a in h.alerts)


def test_finished_chain_is_not_stale(tmp_path):
    log, s = _write(tmp_path, OK_LOG + "[seed_chain] seed gate PASS at Sat\n", age_s=7200)
    h = health.check(log=log, summary=s, session="m7-seed-22", tmux_fn=_gone)
    assert h.chain_state == "pass" and not h.alerts


def test_rate_limits_counted_not_alerted(tmp_path):
    log, s = _write(tmp_path, OK_LOG + "HTTP Error 429: Throttling\n")
    h = health.check(log=log, summary=s, session=None)
    assert h.counts["rate_limit"] >= 1 and not h.alerts
