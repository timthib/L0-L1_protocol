"""Cutoff probe (Option B, Tim 18 Dec 2026): does the pinned model know dated events after May 2025?

Run once on the server, before A5, by Grok:

    DASHSCOPE_API_KEY=... python -m m8.cutoff_probe --out $ROOT/cutoff_probe

Settings follow `experiment_design/contamination_rule_v4_ee79.md` §1: the Singapore endpoint only,
`deepseek-v4-flash-0731`, temperature 0, `enable_thinking = false`, one neutral system line, one user
turn per call, no shared history. One call per question (18 calls, well under one cent).

It writes the raw answers, the automatic grading against `m8/cutoff_probe_questions.json`, and the
summary the plan cites. It refuses if any response names another model. It never prints the key.
The questions and keys are frozen before the run; the reading is descriptive and changes no design.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MODEL = "deepseek-v4-flash-0731"
URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"
SYSTEM = "Answer factually and concisely. If you do not know, answer 'unknown'."
QUESTIONS = Path(__file__).resolve().parent / "cutoff_probe_questions.json"


def normalise(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


def grade(answer: str, accept: list[str]) -> str:
    """'correct' if any accepted term appears; 'unknown' for an explicit don't-know; else 'incorrect'."""
    text = normalise(answer)
    if any(normalise(term) in text for term in accept):
        return "correct"
    if "unknown" in text or "don't know" in text or "do not know" in text or "not aware" in text:
        return "unknown"
    return "incorrect"


def summarise(rows: list[dict]) -> dict:
    out: dict = {}
    for kind in ("control", "boundary", "probe"):
        sub = [r for r in rows if r["kind"] == kind]
        out[kind] = {g: sum(1 for r in sub if r["grade"] == g) for g in ("correct", "incorrect", "unknown")}
        out[kind]["n"] = len(sub)
    nonbinary = [r for r in rows if r["kind"] == "probe" and not r.get("note", "").startswith("binary")]
    correct = [r for r in nonbinary if r["grade"] == "correct"]
    out["nonbinary_probe_correct"] = len(correct)
    out["nonbinary_probe_n"] = len(nonbinary)
    out["latest_correct_event"] = max((r["event_date"] for r in correct), default=None)
    out["cutoff_contradicted"] = len(correct) > 2
    return out


def call(question: str, key: str) -> dict:
    body = {"model": MODEL, "temperature": 0, "enable_thinking": False, "max_tokens": 200,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as exc:  # retried, then recorded as not run
            last = exc
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"call failed after 3 attempts: {type(last).__name__}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run the pre-registered cutoff probe once.")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    key = os.environ.get("DASHSCOPE_API_KEY")
    if not key:
        print("DASHSCOPE_API_KEY is unset; no request was sent.", file=sys.stderr)
        return 2
    spec = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    rows = []
    for q in spec["questions"]:
        resp = call(q["question"], key)
        returned = resp.get("model")
        if returned != MODEL:
            print(f"refused: the response names model {returned!r}", file=sys.stderr)
            return 3
        answer = resp["choices"][0]["message"]["content"].strip()
        rows.append({**{k: q[k] for k in ("id", "kind", "event_date", "question", "key")},
                     "note": q.get("note", ""), "answer": answer, "grade": grade(answer, q["accept"]),
                     "model": returned, "usage": resp.get("usage")})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    doc = {"run_utc": stamp, "model": MODEL, "url": URL, "settings": {"temperature": 0, "enable_thinking": False,
           "max_tokens": 200, "system": SYSTEM},
           "questions_sha256": hashlib.sha256(QUESTIONS.read_bytes()).hexdigest(),
           "rows": rows, "summary": summarise(rows),
           "grading": "automatic key-term match; Tim reviews every 'incorrect' and 'unknown' before citing"}
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"cutoff_probe_{stamp}.json"
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"file": str(path), "summary": doc["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
