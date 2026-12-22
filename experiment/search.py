"""One M9 search run (fold, arm, r): protocol steps 1-7, resumable, with everything M10/M11 need.

Steps, per methodology.md:
  2-3  L0 (or the arm's agent) writes n frameworks per outer iteration; each runs on every
       T_train task with the run's S seeds (one L1 run each).
  4    Best-so-far selection: at each L1 checkpoint t(c), the model best on D1_sel among all
       models built up to t(c) is scored on D1_score (after the harness checks). J_sel per framework.
  5    L0 gets T_train results only (no-feedback: frameworks, no score; independent: nothing).
       After the last iteration: hand-over = top n_E of all iterations by J_sel(T_train); L0's
       final report (T_train only), hashed.
  6    The handed-over frameworks, frozen, run their full T_1 x S on T_eval; J_sel(T_eval).
  7    L1*(r) = highest J_sel(T_eval); ties within 1e-6 -> lower cost (equal here) -> earlier.
  RQ4  (L0 and no-feedback) at the outer checkpoints T(c): top n_E of iterations 1..T(c) by
       J_sel(T_train), elected on T_eval; harness-side only, never shown to the agent. Frameworks
       shared between points are evaluated on T_eval once.

Resume: each finished L1 run (with its scores) is one JSON file, each L0 iteration's frameworks
are recorded before their L1 runs start, and a finished iteration has a `done` file. A restart
reuses all of them; it never re-calls L0 for a recorded iteration, never re-runs a finished L1
run, and never deletes a framework tree (unrecorded trees from a crashed L0 call are moved to
`orphans/`). API outages are not cached: an L1 run that hit one is retried, then the run fails
and the next launch resumes it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import statistics
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

from agents.costs import ResourceSpend
from agents.frameworks import FILES, directory_hash, history_text
from agents.l0 import final_report_text, write_iteration
from agents.report import REPORT_FAILURES, contains_score, feedback_report, hash_text, strip_scores
from harness.budget import LlmGate
from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.registry import Identity, Registry, content_hash
from harness.scoring import FAILURE_S
from harness.selection import (
    Candidate,
    all_failed,
    elect,
    handover,
    j_sel,
    overfit_gap,
    select_one,
    selection_gap,
)
from experiment.config import (
    CPU_SECOND_CAP,
    GPU_SECOND_CAP,
    HANG_GUARD_S,
    INDEPENDENT_BATCH_CAP,
    L0_CALL_CAP,
    LLM_TOKEN_CAP,
    RQ4_ARMS,
    TOK_L1,
    StudyConfig,
)

UTC = timezone.utc
RESULT_VERSION = 1

# Exception class names that mean the API or the sandbox failed, not the framework.
INFRA_ERRORS = frozenset({
    "HTTPError", "URLError", "TimeoutError", "ConnectionError", "ConnectionResetError",
    "ConnectionRefusedError", "RemoteDisconnected", "IncompleteRead", "OSError",
    "JSONDecodeError", "GatewayError", "timeout", "SSLError", "UidDropFailed",
})


class InfraError(RuntimeError):
    """API outage or sandbox failure. Not cached; the next launch resumes."""


class PinnedModelError(RuntimeError):
    """The endpoint answered with another model id. Abort the whole launch."""


class MissingArtifact(RuntimeError):
    """Something the test phase needs was not saved or does not verify."""


class Aborted(RuntimeError):
    """Another run hit an infrastructure failure; stop submitting work."""


# --- backend --------------------------------------------------------------------------------

class Backend(Protocol):
    """External effects. The server backend calls the gateway and the uid-999 sandbox; tests
    use fakes. Nothing in this module talks to the network or reads data directly."""

    def make_client(self, run_id: str, gate: LlmGate, call_cap: int): ...

    def run_l1(self, request: dict) -> dict: ...

    def score(self, *, fold: int, bank: str, task: str, code: str, op: str) -> dict: ...


@dataclass
class Shared:
    """State shared by every run of one launch."""

    cfg: StudyConfig
    backend: Backend
    l1_pool: ThreadPoolExecutor
    score_pool: ThreadPoolExecutor
    llm_slots: threading.BoundedSemaphore
    llm_gate: LlmGate
    abort: threading.Event = field(default_factory=threading.Event)
    abort_reason: list = field(default_factory=list)
    code_info: dict = field(default_factory=dict)  # git commit, launch hash, plan hash, env lock
    sleep: Callable[[float], None] | None = None  # default: wait on `abort`, so back-off wakes on abort
    _score_lock: threading.Lock = field(default_factory=threading.Lock)
    _score_mem: dict = field(default_factory=dict)
    _score_inflight: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sleep is None:
            self.sleep = self.abort.wait

    def raise_abort(self, reason: str) -> None:
        if not self.abort.is_set():
            self.abort_reason.append(reason)
            self.abort.set()

    # Score cache: (fold, task, code sha, op) -> result, in memory and on disk. Fold is in the key
    # so nothing passes between folds (B.2), even harness-side.
    def cached_score(self, *, fold: int, bank: str, task: str, code: str, op: str) -> dict:
        sha = sha256_text(code)
        key = (fold, task, sha, op)
        path = self.cfg.root / "scores" / f"f{fold}" / task / f"{sha}.{op}.json"
        with self._score_lock:
            if key in self._score_mem:
                return dict(self._score_mem[key])
            event = self._score_inflight.get(key)
            owner = event is None
            if owner:
                event = threading.Event()
                self._score_inflight[key] = event
        if not owner:
            event.wait()
            with self._score_lock:
                if key in self._score_mem:
                    return dict(self._score_mem[key])
            return self.cached_score(fold=fold, bank=bank, task=task, code=code, op=op)
        try:
            if path.exists():
                result = json.loads(path.read_text(encoding="utf-8"))
            else:
                result = with_infra_retry(
                    self, lambda: self.backend.score(fold=fold, bank=bank, task=task, code=code, op=op),
                    f"scoring {task} {op}", honour_abort=False)
                atomic_write_json(path, result)
            with self._score_lock:
                self._score_mem[key] = dict(result)
            return dict(result)
        finally:
            with self._score_lock:
                self._score_inflight.pop(key, None)
            event.set()


def is_infra_exception(exc: BaseException) -> bool:
    if isinstance(exc, InfraError):
        return True
    return type(exc).__name__ in INFRA_ERRORS


def with_infra_retry(shared: "Shared", fn: Callable[[], object], what: str, *, honour_abort: bool = True):
    """Call fn; on an API/sandbox failure wait (cfg.infra_backoff_s) and call again, up to
    cfg.infra_retries times, then raise InfraError. Any other exception passes through.

    Scoring passes honour_abort=False: it costs no API money, and finishing it is what saves an
    L1 run that already ran (and was paid for) when the launch is interrupted."""
    cfg = shared.cfg
    backoff = list(cfg.infra_backoff_s) or [0.0]
    attempt = 0
    while True:
        if honour_abort and shared.abort.is_set():
            raise Aborted("; ".join(shared.abort_reason) or "aborted")
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            if not is_infra_exception(exc):
                raise
            if attempt >= cfg.infra_retries:
                raise InfraError(f"{what}: {type(exc).__name__}: {exc}") from exc
            shared.sleep(backoff[min(attempt, len(backoff) - 1)])
            attempt += 1


class SharedGate(LlmGate):
    """An LlmGate on a semaphore shared with the L1 runs: at most `width` LLM calls in flight
    across L0 calls and L1 runs together (B.6, 35 wide)."""

    def __init__(self, slots: threading.BoundedSemaphore, width: int) -> None:
        super().__init__(width)
        self._slots = slots


# --- small helpers ----------------------------------------------------------------------------

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def atomic_write_json(path: Path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=1, sort_keys=True) + "\n")


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


T_1_DEFAULT, T_1_MIN, T_1_MAX = 6, 6, 20
_T1_KEY = re.compile(r"^\s*[\"']?t_?1[\"']?\s*:(.*)$", re.IGNORECASE)
_NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")


def parse_t1_detail(folder: Path) -> tuple[int, str | None]:
    """(t_1 used, the raw value written in config.yaml or None).

    Lenient (F9): the key may be t_1, T_1 or t1, quoted or not; the value is the first number on
    the line, so "t_1: 10  # note" or "t_1: '12'" read as 10 and 12. A missing or unreadable value
    means 6 (as the pilot); a value outside [6, 20] goes to the nearest end. The report echoes the
    value used, so L0 can see what ran.
    """
    cfg = folder / "config.yaml"
    if cfg.exists():
        for line in cfg.read_text(encoding="utf-8").splitlines():
            match = _T1_KEY.match(line)
            if not match:
                continue
            raw = match.group(1).strip()
            number = _NUMBER.search(raw)
            if number is None:
                return T_1_DEFAULT, raw
            value = int(round(float(number.group(0))))
            return max(T_1_MIN, min(T_1_MAX, value)), raw
    return T_1_DEFAULT, None


def parse_t1(folder: Path) -> int:
    """t_1 from config.yaml, read leniently and clamped to [6, 20], default 6."""
    return parse_t1_detail(folder)[0]


def filter_report(text: str, *, drop_numbers: bool) -> str:
    from pilot.runner import _filter_report  # the pilot's held-out-name and number filter

    return _filter_report(text, drop_numbers=drop_numbers)


def l1_infra_failure(res: dict) -> str | None:
    """Why this L1 result must not be cached, or None if it is a real outcome."""
    if res.get("stop") == "model_id":
        raise PinnedModelError(f"endpoint served {res.get('model')!r}, not the pinned model")
    if res.get("infra_error"):
        return str(res["infra_error"])
    if res.get("error") == "no_json" and int(res.get("iterations_completed") or 0) == 0:
        return "no_json"
    for item in res.get("iterations") or []:
        # Only a failure the L1 loop marked as a gateway/API error (F15). A check_error that is
        # merely an exception class name (OSError, TimeoutError...) can come from the model code
        # and is the model's outcome: retrying it 10 times would fail the whole search run.
        check_error = str(item.get("check_error") or "")
        if item.get("api_error") or check_error.startswith("api:"):
            return f"iteration {item.get('iteration')}: {item.get('api_error') or check_error}"
    return None


# --- step 4: best-so-far checkpoint scoring ------------------------------------------------------

def score_checkpoints(l1_res: dict, score_sel: Callable[[str], dict],
                      score_full: Callable[[str], dict]) -> dict:
    """Methodology step 4 on one (framework, task, seed).

    Every model that passed the submit check at iteration it is a candidate from checkpoint
    t(c) >= it on. Selection: best s on D1_sel (ties within 1e-6 -> earlier iteration). The
    selected model is then re-run and scored on D1_score with the harness checks (op "score");
    a failed check scores -log 2. A checkpoint with no model scores -log 2; a run with no
    completed iteration has one checkpoint at -log 2.
    """
    completed = int(l1_res.get("iterations_completed") or 0)
    iterations = list(l1_res.get("iterations") or [])[:completed]
    if completed <= 0 or not iterations:
        cps = empty_run_checkpoint_scores(0)
        return {"checkpoints": cps, "checkpoint_indices": [], "selected_iterations": [None],
                "checkpoint_mean": float(statistics.fmean(cps)), "models": [], "valid_model": False,
                "s_eval": FAILURE_S, "s_sel": FAILURE_S, "s_score": FAILURE_S,
                "bit_identical": False, "errors": sorted({f"l1:{l1_res['error']}"} if l1_res.get("error") else set())}

    models: list[dict] = []
    errors: set[str] = set()
    for idx, item in enumerate(iterations, start=1):
        if item.get("check") != "pass":
            err = item.get("check_error")
            if err and err not in ("", "no_submit"):
                errors.add(f"check:{err}")
            continue
        if "code" not in item:
            raise MissingArtifact("L1 iteration records carry no code: run L1 with record_iteration_code")
        code = str(item.get("code") or "")
        if not code.strip():
            continue
        it = int(item.get("iteration") or idx)
        sel = score_sel(code)
        if sel.get("error"):
            errors.add(f"sel:{sel['error']}")
        models.append({"iteration": it, "code": code, "code_sha256": sha256_text(code),
                       "s_sel": float(sel.get("s_sel", FAILURE_S)), "sel_error": str(sel.get("error") or "")})

    indices = checkpoint_iterations(completed)
    chosen: list[int | None] = []
    for tc in indices:
        pool = [Candidate(id=str(m["iteration"]), score=m["s_sel"], cost=0.0, iteration=m["iteration"],
                          position=0) for m in models if m["iteration"] <= tc]
        best = select_one(pool)
        chosen.append(None if best is None else best.iteration)

    full: dict[int, dict] = {}
    by_it = {m["iteration"]: m for m in models}
    for it in sorted({c for c in chosen if c is not None}):
        res = score_full(by_it[it]["code"])
        full[it] = res
        if res.get("error"):
            errors.add(f"score:{res['error']}")
    cps = [FAILURE_S if c is None else float(full[c].get("s_score", FAILURE_S)) for c in chosen]
    last = chosen[-1]
    return {
        "checkpoints": cps,
        "checkpoint_indices": indices,
        "selected_iterations": chosen,
        "checkpoint_mean": float(statistics.fmean(cps)),
        "models": [{k: v for k, v in m.items() if k != "code"} for m in models],
        "s_eval": float(full[last].get("s_eval", FAILURE_S)) if last is not None else FAILURE_S,
        "s_sel": float(full[last].get("s_sel", FAILURE_S)) if last is not None else FAILURE_S,
        "s_score": cps[-1],
        "bit_identical": bool(full[last].get("bit_identical", False)) if last is not None else False,
        # The run ends with a valid model: the last checkpoint selected one and it scored
        # without a harness error (F11, C2, F17).
        "valid_model": last is not None and not full[last].get("error"),
        "errors": sorted(errors),
    }


def run_has_valid_model(scores: dict) -> bool:
    """valid_model from score_checkpoints; older records lack it and fall back to "the last
    checkpoint selected a model that scored above -log 2"."""
    if "valid_model" in scores:
        return bool(scores["valid_model"])
    chosen = (scores.get("selected_iterations") or [None])[-1]
    return chosen is not None and float(scores.get("s_score", FAILURE_S)) != FAILURE_S


# --- budget rules (pilot semantics, B.1 / B.6) -----------------------------------------------------

def paired_budget_reached(spend: ResourceSpend, paired: ResourceSpend, b_run: dict) -> bool:
    """Independent sampling stops once it reaches the paired L0 run's spend on any resource the
    L0 run actually used (or B_run). Same rule as the M7 pilot."""
    if (spend.tokens >= b_run["tokens"] or spend.gpu_seconds >= b_run["gpu_seconds"]
            or spend.cpu_core_seconds >= b_run["cpu_core_seconds"]):
        return True
    if paired.tokens > 0 and spend.tokens >= paired.tokens:
        return True
    if paired.cpu_core_seconds > 0.0 and spend.cpu_core_seconds >= paired.cpu_core_seconds:
        return True
    if paired.gpu_seconds > 0.0 and spend.gpu_seconds >= paired.gpu_seconds:
        return True
    return False


def can_start_iteration(spend: ResourceSpend, n: int, tasks: int, s: int, b_run: dict) -> bool:
    if spend.tokens + n * tasks * s * TOK_L1 > b_run["tokens"]:
        return False
    return spend.gpu_seconds < b_run["gpu_seconds"] and spend.cpu_core_seconds < b_run["cpu_core_seconds"]


# --- the run ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class RunSpec:
    fold: int
    arm: str
    run_index: int
    run_id: str
    seeds: tuple[int, ...]
    train_tasks: tuple[str, ...]
    eval_tasks: tuple[str, ...]
    l0_spec: dict


class SearchRun:
    def __init__(self, spec: RunSpec, shared: Shared, paired_spend: ResourceSpend | None = None,
                 on_search_done: Callable[["SearchRun", dict], None] | None = None) -> None:
        self.spec = spec
        self.shared = shared
        self.cfg = shared.cfg
        self.paired = paired_spend
        self.on_search_done = on_search_done
        self.dir = self.cfg.root / "runs" / spec.run_id
        self.fw_dir = self.dir / "frameworks"
        self.it_dir = self.dir / "iterations"
        self.l1_dir = self.dir / "l1"
        self.saved_dir = self.dir / "saved"
        self.allowed = {"T_train": set(spec.train_tasks), "T_eval": set(spec.eval_tasks)}
        self._registry: Registry | None = None
        self._reg_lock = threading.Lock()
        if spec.arm == "independent" and paired_spend is None:
            raise ValueError("independent sampling requires the paired L0 run's spend")

    # -- public -------------------------------------------------------------------------------
    def execute(self) -> dict:
        result_path = self.dir / "result.json"
        if result_path.exists():
            result = read_json(result_path)
            self._light_verify(result)
            if self.on_search_done is not None:
                self.on_search_done(self, read_json(self.dir / "search_done.json"))
            return result
        self._prepare()
        search = self._search_phase()
        if self.on_search_done is not None:
            self.on_search_done(self, search)
        final = self._final_report(search["frameworks"])
        election = self._election_phase(search)
        saved = self._save_objects(search, election)
        result = {
            "version": RESULT_VERSION,
            "completed": True,
            "finished_utc": now_utc(),
            "run_id": self.spec.run_id,
            "fold": self.spec.fold,
            "arm": self.spec.arm,
            "run_index": self.spec.run_index,
            "mode": self.cfg.mode,
            "seeds": list(self.spec.seeds),
            "t_train": list(self.spec.train_tasks),
            "t_eval": list(self.spec.eval_tasks),
            "outer_iterations_completed": search["outer_iterations_completed"],
            "search_spend": search["spend"],
            "paired_l0_spend": None if self.paired is None else self.paired.as_dict(),
            "cost_matched": (None if self.paired is None else
                             ResourceSpend(**search["spend"]).matched_against(self.paired)),
            "election_spend": election["election_spend"],
            "rq4_extra_spend": election["rq4_extra_spend"],
            "n_frameworks_evaluated": len(search["frameworks"]),
            "handed_over": election["handed_over"],
            "elected": election["elected"],
            "elected_framework_hash": election["elected_framework_hash"],
            "j_sel_eval": election["j_sel_eval"],
            "rq4_points": election["rq4_points"],
            "final_report_sha256": final["sha256"],
            "saved_objects": saved,
            "code": self.shared.code_info,
        }
        self.verify_outputs(result, search, election)
        atomic_write_json(result_path, result)
        return result

    # -- setup -------------------------------------------------------------------------------
    def _prepare(self) -> None:
        for d in (self.fw_dir, self.it_dir, self.l1_dir, self.saved_dir):
            d.mkdir(parents=True, exist_ok=True)
        meta = {
            "run_id": self.spec.run_id, "fold": self.spec.fold, "arm": self.spec.arm,
            "run_index": self.spec.run_index, "seeds": list(self.spec.seeds),
            "t_train": list(self.spec.train_tasks), "t_eval": list(self.spec.eval_tasks),
            "mode": self.cfg.mode, "outer_i": self.cfg.outer_i, "n": self.cfg.n, "n_e": self.cfg.n_e,
            "s": len(self.spec.seeds), "b_run": self.cfg.b_run,
            "caps": {"llm_tokens": LLM_TOKEN_CAP, "gpu_seconds": GPU_SECOND_CAP,
                     "cpu_core_seconds": CPU_SECOND_CAP, "hang_guard_s": HANG_GUARD_S},
            "pinned_llm": self.shared.code_info.get("pinned_llm"),
        }
        path = self.dir / "run_meta.json"
        if path.exists():
            old = read_json(path)
            if {k: old.get(k) for k in meta} != meta:
                raise RuntimeError(f"{self.spec.run_id}: run_meta.json differs from this launch's settings")
        else:
            atomic_write_json(path, meta)

    @property
    def registry(self) -> Registry:
        if self._registry is None:
            self._registry = Registry(self.dir / "registry")
        return self._registry

    # -- steps 2-5: the outer loop -----------------------------------------------------------
    def _search_phase(self) -> dict:
        done_path = self.dir / "search_done.json"
        if done_path.exists():
            return self._with_paths(read_json(done_path))
        arm = self.spec.arm
        is_independent = arm == "independent"
        frameworks: list[dict] = []
        spend = ResourceSpend()
        calls_after = 0
        t = 0
        while (self.it_dir / f"it{t + 1:02d}.done.json").exists():
            t += 1
            done = read_json(self.it_dir / f"it{t:02d}.done.json")
            frameworks.extend(self._with_paths({"frameworks": done["records"]})["frameworks"])
            spend = ResourceSpend(**done["spend_after"])
            calls_after = int(done["client_calls_after"])
        client = self.shared.backend.make_client(self.spec.run_id, self.shared.llm_gate, L0_CALL_CAP)
        client.calls = calls_after
        tasks, seeds = self.spec.train_tasks, self.spec.seeds

        while True:
            self._check_abort()
            if is_independent:
                if t > 0 and paired_budget_reached(spend, self.paired, self.cfg.b_run):
                    break
                if t >= INDEPENDENT_BATCH_CAP:
                    break
            elif t >= self.cfg.outer_i:
                break
            if not can_start_iteration(spend, self.cfg.n, len(tasks), len(seeds), self.cfg.b_run):
                break
            t += 1
            meta = self._l0_iteration(t, client, frameworks)
            spend.tokens += int(meta["l0_tokens"])
            rows = meta["frameworks"]
            results = self.evaluate("T_train", rows, tasks)
            records = [self._framework_record("T_train", row, tasks, results) for row in rows]
            for rec in records:
                spend.tokens += rec["tokens"]
                spend.gpu_seconds += rec["gpu_seconds"]
                spend.cpu_core_seconds += rec["cpu_core_seconds"]
            self._write_registry("T_train", rows, tasks, results)
            done = {
                "step": t,
                "records": [{k: v for k, v in r.items() if k != "path"} for r in records],
                "spend_after": spend.as_dict(),
                "client_calls_after": int(meta["client_calls_after"]),
                "finished_utc": now_utc(),
            }
            atomic_write_json(self.it_dir / f"it{t:02d}.done.json", done)
            frameworks.extend(records)
            calls_after = int(meta["client_calls_after"])

        if not frameworks:
            raise RuntimeError(f"{self.spec.run_id}: the search produced no framework")
        search = {
            "run_id": self.spec.run_id,
            "outer_iterations_completed": t,
            "spend": spend.as_dict(),
            "client_calls_after": calls_after,
            "frameworks": [{k: v for k, v in r.items() if k != "path"} for r in frameworks],
            "finished_utc": now_utc(),
        }
        atomic_write_json(done_path, search)
        return self._with_paths(search)

    def _with_paths(self, doc: dict) -> dict:
        doc = dict(doc)
        doc["frameworks"] = [dict(r, path=str(self.fw_dir / r["name"])) for r in doc["frameworks"]]
        return doc

    def _l0_seed(self, step: int) -> int:
        """L0 and no-feedback share a seed base per (fold, run, step), so their first iteration
        starts from the same draw (runs are paired by shared seeds, B.1). Independent sampling
        has its own base, as in the pilot."""
        base = 100_000 * self.spec.fold + 1_000 * self.spec.run_index + 10 * step
        return base + (500_000 if self.spec.arm == "independent" else 0)

    def _l0_iteration(self, t: int, client, earlier: list[dict]) -> dict:
        """Frameworks of outer iteration t: from the record if L0 already wrote them, else L0."""
        path = self.it_dir / f"it{t:02d}.json"
        if path.exists():
            meta = read_json(path)
            rows = [dict(r, path=str(self.fw_dir / r["name"])) for r in meta["frameworks"]]
            for row in rows:
                folder = Path(row["path"])
                if not folder.is_dir() or directory_hash(folder) != row["framework_hash"]:
                    raise MissingArtifact(f"{self.spec.run_id}: framework {row['name']} missing or changed")
            client.calls = int(meta["client_calls_after"])
            return dict(meta, frameworks=rows)
        history, report = self._agent_context(earlier)
        seed = self._l0_seed(t)
        t0 = time.perf_counter()

        def attempt():
            self._park_orphans(t)  # a failed attempt may have written some trees: keep them aside
            return write_iteration(client, self.spec.l0_spec, self.fw_dir, n=self.cfg.n, seed=seed,
                                   history=history, report=report)

        rows, tokens = with_infra_retry(self.shared, attempt, f"{self.spec.run_id} L0 iteration {t}")
        for pos, row in enumerate(rows):
            row["iteration"] = t
            row["position"] = pos
            row["t_1"], row["t_1_requested"] = parse_t1_detail(Path(row["path"]))
        meta = {
            "step": t,
            "seed": seed,
            "l0_tokens": int(tokens),
            "l0_wall_s": round(time.perf_counter() - t0, 3),
            "client_calls_after": int(client.calls),
            "saw_history": history is not None,
            "saw_report": report is not None,
            "report_sha256": None if report is None else hash_text(report),
            "frameworks": [{k: v for k, v in r.items() if k != "path"} for r in rows],
            "written_utc": now_utc(),
        }
        atomic_write_json(path, meta)
        return dict(meta, frameworks=rows)

    def _park_orphans(self, t: int) -> None:
        """Framework trees not in any recorded iteration (an L0 call that crashed) are moved
        aside, never deleted."""
        known = set()
        for p in self.it_dir.glob("it[0-9][0-9].json"):
            known.update(r["name"] for r in read_json(p)["frameworks"])
        strays = [c for c in self.fw_dir.iterdir() if c.is_dir() and c.name not in known]
        if strays:
            dest = self.dir / "orphans" / f"before-it{t:02d}-{time.time_ns()}"
            dest.mkdir(parents=True, exist_ok=True)
            for c in strays:
                shutil.move(str(c), str(dest / c.name))

    def _agent_context(self, earlier: list[dict]) -> tuple[str | None, str | None]:
        """What the next agent call may see (B.1). Only T_train material ever reaches it."""
        arm = self.spec.arm
        if arm == "independent" or not earlier:
            return None, None
        history = history_text(earlier)
        if arm == "l0":
            return history, filter_report(feedback_report(earlier, failures=REPORT_FAILURES), drop_numbers=False)
        report = filter_report(strip_scores(feedback_report(earlier)), drop_numbers=True)
        if contains_score(report):
            raise RuntimeError("the no-feedback report still carries a score")
        return history, report

    # -- L1 runs and scoring -----------------------------------------------------------------
    def _l1_path(self, bank: str, row: dict, task: str, seed: int) -> Path:
        return self.l1_dir / bank / f"{row['framework_hash'][:16]}-{row['name']}" / f"{task}-s{seed}.json"

    def evaluate(self, bank: str, rows: list[dict], tasks: tuple[str, ...]) -> dict:
        """Every (framework, task, seed) of `bank`: cached results, plus new L1 runs and scoring.

        LLM slots are held only while an L1 run executes; scoring runs in its own pool.
        """
        bad = [t for t in tasks if t not in self.allowed[bank]]
        if bad:
            from experiment.bank import SealError

            raise SealError(f"{self.spec.run_id}: {bad} are not this fold's {bank}")
        results: dict[tuple[str, str, int], dict] = {}
        pending: list[tuple[dict, str, int]] = []
        for row in rows:
            for task in tasks:
                for seed in self.spec.seeds:
                    path = self._l1_path(bank, row, task, seed)
                    if path.exists():
                        results[(row["name"], task, seed)] = read_json(path)
                    else:
                        pending.append((row, task, seed))
        if not pending:
            return results
        self._check_abort()
        l1_futures: dict[Future, tuple[dict, str, int]] = {}
        for row, task, seed in pending:
            fut = self.shared.l1_pool.submit(self._run_l1_with_retry, bank, row, task, seed)
            l1_futures[fut] = (row, task, seed)
        score_futures: dict[Future, tuple[str, str, int]] = {}
        first_error: BaseException | None = None
        for fut in as_completed(l1_futures):
            row, task, seed = l1_futures[fut]
            try:
                l1_res = fut.result()
            except BaseException as exc:  # noqa: BLE001 - keep scoring the rest, then raise
                if isinstance(exc, PinnedModelError):
                    self.shared.raise_abort(str(exc))
                first_error = first_error or exc
                continue
            sfut = self.shared.score_pool.submit(self._score_and_store, bank, row, task, seed, l1_res)
            score_futures[sfut] = (row["name"], task, seed)
        for sfut in as_completed(score_futures):
            try:
                results[score_futures[sfut]] = sfut.result()
            except BaseException as exc:  # noqa: BLE001
                first_error = first_error or exc
        if first_error is not None:
            raise first_error
        return results

    def _run_l1_with_retry(self, bank: str, row: dict, task: str, seed: int) -> dict:
        folder = Path(row["path"])
        if directory_hash(folder) != row["framework_hash"]:
            raise MissingArtifact(f"framework hash drifted for {folder}")
        request = {
            "fold": self.spec.fold,
            "bank": bank,
            "run_id": self.spec.run_id,
            "arm": self.spec.arm,
            "task": task,
            "seed": int(seed),
            "framework": row["name"],
            "framework_hash": row["framework_hash"],
            "framework_py": (folder / "framework.py").read_text(encoding="utf-8"),
            "prompts": (folder / "prompts.md").read_text(encoding="utf-8"),
            "t_1": int(row.get("t_1") or parse_t1(folder)),
            "token_cap": LLM_TOKEN_CAP,
            "record_iteration_code": True,
            "work_dir": str(self.dir / "work" / f"{bank}-{row['name']}-{task}-s{seed}"),
            "unit_tag": f"f{self.spec.fold}{self.spec.arm[:2]}r{self.spec.run_index}",
        }
        backoff = list(self.cfg.infra_backoff_s)
        attempt = 0
        while True:
            self._check_abort()
            with self.shared.llm_slots:
                res = self.shared.backend.run_l1(request)
            reason = l1_infra_failure(res)
            if reason is None:
                return res
            if attempt >= self.cfg.infra_retries:
                raise InfraError(f"{self.spec.run_id} {row['name']} {task} s{seed}: {reason}")
            self.shared.sleep(backoff[min(attempt, len(backoff) - 1)] if backoff else 0.0)
            attempt += 1

    def _score_and_store(self, bank: str, row: dict, task: str, seed: int, l1_res: dict) -> dict:
        fold = self.spec.fold

        def sel(code: str) -> dict:
            return self.shared.cached_score(fold=fold, bank=bank, task=task, code=code, op="sel")

        def full(code: str) -> dict:
            return self.shared.cached_score(fold=fold, bank=bank, task=task, code=code, op="score")

        scores = score_checkpoints(l1_res, sel, full)
        doc = {
            "bank": bank,
            "framework": row["name"],
            "framework_hash": row["framework_hash"],
            "iteration": row["iteration"],
            "position": row["position"],
            "task": task,
            "seed": int(seed),
            "l1": {k: l1_res.get(k) for k in (
                "status", "tokens", "llm_calls", "tool_calls", "t_1", "iterations_completed",
                "iterations", "returned", "run_l1_called", "cpu_core_seconds", "gpu_seconds",
                "wall_s", "stop", "error", "sandbox_uid")},
            "scores": scores,
            "finished_utc": now_utc(),
        }
        atomic_write_json(self._l1_path(bank, row, task, seed), doc)
        return doc

    def _framework_record(self, bank: str, row: dict, tasks: tuple[str, ...], results: dict) -> dict:
        grouped: dict[tuple[str, int], list[float]] = {}
        tsc: dict[str, dict[str, list[float]]] = {t: {} for t in tasks}
        gaps_over, gaps_sel, errors = [], [], {}
        tokens, cpu_s, gpu_s, cps = 0, 0.0, 0.0, 0
        runs, valid_runs = 0, 0
        error_counts: dict[str, int] = {}
        stop_counts: dict[str, int] = {}
        for task in tasks:
            for seed in self.spec.seeds:
                doc = results[(row["name"], task, seed)]
                sc, l1 = doc["scores"], doc["l1"]
                grouped[(task, seed)] = list(sc["checkpoints"])
                tsc[task][str(seed)] = list(sc["checkpoints"])
                gaps_over.append(overfit_gap(sc["s_eval"], sc["s_score"]))
                gaps_sel.append(selection_gap(sc["s_sel"], sc["s_score"]))
                tokens += int(l1.get("tokens") or 0)
                cpu_s += float(l1.get("cpu_core_seconds") or 0.0)
                gpu_s += float(l1.get("gpu_seconds") or 0.0)
                cps = max(cps, len(sc["checkpoints"]))
                runs += 1
                if run_has_valid_model(sc):
                    valid_runs += 1
                labels = set(sc["errors"])
                if l1.get("error"):
                    labels.add(f"l1:{l1['error']}")
                for label in labels:
                    error_counts[label] = error_counts.get(label, 0) + 1
                stop = str(l1.get("stop") or "completed")
                stop_counts[stop] = stop_counts.get(stop, 0) + 1
                if sc["errors"]:
                    errors.setdefault(task, sorted(set(errors.get(task, [])) | set(sc["errors"])))
        return {
            "name": row["name"],
            "path": row.get("path"),
            "framework_hash": row["framework_hash"],
            "iteration": int(row["iteration"]),
            "position": int(row["position"]),
            "t_1": int(row.get("t_1") or 6),
            "t_1_requested": row.get("t_1_requested"),
            "bank": bank,
            "j_sel": float(j_sel(grouped)),
            "overfit_gap": float(statistics.fmean(gaps_over)),
            "selection_gap": float(statistics.fmean(gaps_sel)),
            "checkpoint_count": cps,
            "task_seed_checkpoints": tsc,
            "tokens": tokens,
            "cpu_core_seconds": round(cpu_s, 4),
            "gpu_seconds": round(gpu_s, 4),
            "errors": errors,
            "runs": runs,
            "valid_runs": valid_runs,
            "error_counts": dict(sorted(error_counts.items())),
            "stop_counts": dict(sorted(stop_counts.items())),
        }

    # -- registry ------------------------------------------------------------------------------
    def _save_once(self, fields: dict, payload: dict) -> None:
        """Idempotent save: an identity already on disk with the same content is skipped; a
        different content under the same identity is an error (identities are immutable)."""
        reg = self.registry
        key = (str(fields["run"]), int(fields["step"]), str(fields["framework"]), str(fields["task"]),
               int(fields["seed"]), int(fields["checkpoint"]), str(fields["model"]))
        existing: Identity | None = reg._records.get(key)  # noqa: SLF001 - read-only lookup
        if existing is not None:
            frozen = json.loads(canonical(payload))
            if existing.content_hash != content_hash(frozen):
                raise ValueError(f"registry identity {key} already saved with other content")
            return
        reg.save_model(fields, payload)

    def _write_registry(self, bank: str, rows: list[dict], tasks: tuple[str, ...], results: dict) -> None:
        with self._reg_lock:
            for row in rows:
                folder = Path(row["path"])
                files = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in FILES}
                for task in tasks:
                    for seed in self.spec.seeds:
                        doc = results[(row["name"], task, seed)]
                        base = {"run": self.spec.run_id, "step": int(row["iteration"]), "framework": row["name"],
                                "framework_hash": row["framework_hash"], "task": task, "bank": bank,
                                "seed": int(seed)}
                        self._save_once(dict(base, checkpoint=0, t_c=0, model="framework", iteration_built=0,
                                             parent=""),
                                        {"kind": "framework", "directory_hash": row["framework_hash"], "files": files})
                        sc = doc["scores"]
                        codes = {}
                        for item in doc["l1"].get("iterations") or []:
                            if item.get("check") == "pass" and str(item.get("code") or "").strip():
                                codes[int(item["iteration"])] = str(item["code"])
                        sel_by_it = {m["iteration"]: m for m in sc["models"]}
                        for it, code in sorted(codes.items()):
                            self._save_once(dict(base, checkpoint=0, t_c=0, model=f"it{it:02d}", iteration_built=it,
                                                 parent=row["framework_hash"]),
                                            {"kind": "fit_predict", "code": code,
                                             "s_sel": sel_by_it.get(it, {}).get("s_sel")})
                        indices = sc["checkpoint_indices"] or [0]
                        for c, (tc, chosen, s_score) in enumerate(
                                zip(indices, sc["selected_iterations"], sc["checkpoints"]), start=1):
                            self._save_once(
                                dict(base, checkpoint=c, t_c=int(tc), model="selected",
                                     iteration_built=int(chosen or 0), parent=row["framework_hash"],
                                     bit_identical=(sc["bit_identical"] if c == len(indices) else None)),
                                {"kind": "selection", "selected_model": None if chosen is None else f"it{chosen:02d}",
                                 "code_sha256": None if chosen is None else sha256_text(codes[chosen]),
                                 "s_sel": None if chosen is None else sel_by_it[chosen]["s_sel"],
                                 "s_score": s_score, "failure": chosen is None})

    # -- step 5 end: L0's final report ---------------------------------------------------------
    def _final_report(self, frameworks: list[dict]) -> dict:
        txt, sha_path = self.dir / "final_report.txt", self.dir / "final_report.sha256"
        if txt.exists() and sha_path.exists():
            text = txt.read_text(encoding="utf-8")
            digest = sha_path.read_text(encoding="utf-8").strip()
            if hash_text(text) != digest:
                raise MissingArtifact(f"{self.spec.run_id}: final report does not match its hash")
            return {"sha256": digest}
        arm = self.spec.arm
        if arm == "independent":
            visible = "T_train only. No earlier framework and no score.\n"
        elif arm == "no_feedback":
            visible = filter_report(strip_scores(feedback_report(frameworks)), drop_numbers=True)
        else:
            visible = filter_report(feedback_report(frameworks, failures=REPORT_FAILURES), drop_numbers=False)
        client = self.shared.backend.make_client(self.spec.run_id, self.shared.llm_gate, L0_CALL_CAP)
        done = read_json(self.dir / "search_done.json")
        client.calls = int(done["client_calls_after"])
        seed = 900_000 + 10_000 * self.spec.fold + 100 * self.spec.run_index + client.calls
        text, tokens = with_infra_retry(
            self.shared, lambda: final_report_text(client, self.spec.l0_spec, visible, seed, n=self.cfg.n),
            f"{self.spec.run_id} final report")
        text = filter_report(text, drop_numbers=arm != "l0")
        if arm != "l0" and contains_score(text):
            text = strip_scores(text)
        digest = hash_text(text)
        atomic_write_text(txt, text)
        atomic_write_text(sha_path, digest + "\n")
        atomic_write_json(self.dir / "final_report.meta.json",
                          {"tokens": int(tokens), "seed": seed, "sha256": digest, "written_utc": now_utc()})
        return {"sha256": digest}

    # -- steps 6-7 and the RQ4 points -----------------------------------------------------------
    def _election_phase(self, search: dict) -> dict:
        frameworks = search["frameworks"]
        n_e = self.cfg.n_e
        cands = [Candidate(id=f["name"], score=float(f["j_sel"]), cost=0.0, iteration=int(f["iteration"]),
                           position=int(f["position"])) for f in frameworks]
        handed = handover(cands, min(n_e, len(cands)))
        points: list[tuple[int, list[Candidate]]] = []
        if self.spec.arm in RQ4_ARMS:
            for t in checkpoint_iterations(int(search["outer_iterations_completed"])):
                pool = [c for c in cands if c.iteration <= t]
                points.append((t, handover(pool, min(n_e, len(pool)))))
        order: list[str] = []
        for c in handed + [c for _, top in points for c in top]:
            if c.id not in order:
                order.append(c.id)
        by_name = {f["name"]: f for f in frameworks}
        rows = [by_name[name] for name in order]
        results = self.evaluate("T_eval", rows, self.spec.eval_tasks)
        evals = {row["name"]: self._framework_record("T_eval", row, self.spec.eval_tasks, results) for row in rows}
        self._write_registry("T_eval", rows, self.spec.eval_tasks, results)

        def elect_from(top: list[Candidate]) -> Candidate:
            return elect([Candidate(id=c.id, score=evals[c.id]["j_sel"], cost=0.0, iteration=c.iteration,
                                    position=c.position) for c in top])

        winner = elect_from(handed)
        handed_ids = {c.id for c in handed}
        # F17: no validity floor in the election. Flag it when no handed-over framework built a
        # valid model on T_eval: the winner is then only the first of a tie at -log 2.
        validity = {name: {"valid_runs": int(evals[name].get("valid_runs") or 0),
                           "runs": int(evals[name].get("runs") or 0)} for name in order}
        no_valid = all_failed([validity[c.id]["valid_runs"] for c in handed])

        def spend_of(names) -> dict:
            s = ResourceSpend()
            for name in names:
                s.tokens += evals[name]["tokens"]
                s.gpu_seconds += evals[name]["gpu_seconds"]
                s.cpu_core_seconds += evals[name]["cpu_core_seconds"]
            return s.as_dict()

        rq4 = []
        for j, (t, top) in enumerate(points):
            star = elect_from(top)
            rq4.append({
                "all_failed": all_failed([validity[c.id]["valid_runs"] for c in top]),
                "point": j,
                "outer_iteration": t,
                "top_n_e": [c.id for c in top],
                "elected": star.id,
                "elected_framework_hash": by_name[star.id]["framework_hash"],
                "j_sel_train": by_name[star.id]["j_sel"],
                "j_sel_eval": evals[star.id]["j_sel"],
                "feedback_gap": by_name[star.id]["j_sel"] - evals[star.id]["j_sel"],
            })
        election = {
            "handed_over": [c.id for c in handed],
            "elected": winner.id,
            "elected_framework_hash": by_name[winner.id]["framework_hash"],
            "all_handed_over_failed": no_valid,
            "t_eval_validity": validity,
            "j_sel_eval": {name: evals[name]["j_sel"] for name in order},
            "eval_records": {name: {k: v for k, v in rec.items() if k != "path"} for name, rec in evals.items()},
            "rq4_points": rq4,
            "election_spend": spend_of(handed_ids),
            "rq4_extra_spend": spend_of([n for n in order if n not in handed_ids]),
            "evaluated_on_t_eval": order,
        }
        atomic_write_json(self.dir / "election.json", election)
        return election

    # -- saved re-runnable objects (M10 / M11) ---------------------------------------------------
    def _save_objects(self, search: dict, election: dict) -> dict:
        by_name = {f["name"]: f for f in search["frameworks"]}
        roles: dict[str, list[str]] = {}
        for name in election["handed_over"]:
            roles.setdefault(name, []).append("handed_over")
        roles.setdefault(election["elected"], []).append("elected")
        for pt in election["rq4_points"]:
            roles.setdefault(pt["elected"], []).append(f"rq4_elected_point_{pt['point']}")
            for name in pt["top_n_e"]:
                roles.setdefault(name, []).append(f"rq4_top_point_{pt['point']}")
        out = {}
        for name, rls in roles.items():
            out[name] = self._save_object(by_name[name], sorted(set(rls)), election)
        return out

    def _save_object(self, fw: dict, roles: list[str], election: dict) -> dict:
        src = Path(fw["path"])
        if not src.is_dir() or directory_hash(src) != fw["framework_hash"]:
            raise MissingArtifact(f"{self.spec.run_id}: framework tree {fw['name']} missing or changed")
        dest = self.saved_dir / fw["framework_hash"]
        files_dir = dest / "framework"
        if not files_dir.exists():
            tmp = dest / ".framework.tmp"
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            for name in FILES:
                shutil.copy2(src / name, tmp / name)
            os.replace(tmp, files_dir)
        if directory_hash(files_dir) != fw["framework_hash"]:
            raise MissingArtifact(f"{self.spec.run_id}: saved copy of {fw['name']} does not match its hash")
        code = dict(self.shared.code_info)
        pinned = code.pop("pinned_llm", None)
        env = code.pop("environment", None)
        if not pinned or not pinned.get("model_id") or not pinned.get("cutoff_wording"):
            raise MissingArtifact("pinned LLM and cutoff are missing from the launch record")
        if self.cfg.mode == "full" and not (env and env.get("lock_sha256")):
            raise MissingArtifact("the environment lock hash is missing (full launch)")
        obj = {
            "kind": "m9_framework_object",
            "version": 1,
            "run_id": self.spec.run_id,
            "fold": self.spec.fold,
            "arm": self.spec.arm,
            "run_index": self.spec.run_index,
            "mode": self.cfg.mode,
            "name": fw["name"],
            "framework_hash": fw["framework_hash"],
            "files": {name: hashlib.sha256((files_dir / name).read_bytes()).hexdigest() for name in FILES},
            "entry": "framework.py: run(api, budget, seed)",
            "t_1": int(fw["t_1"]),
            "iteration": int(fw["iteration"]),
            "position": int(fw["position"]),
            "roles": roles,
            "j_sel_train": fw["j_sel"],
            "j_sel_eval": election["j_sel_eval"].get(fw["name"]),
            "seeds": list(self.spec.seeds),
            "pinned_llm": pinned,
            "temperature": pinned.get("temperature"),
            "budget": {"per_l1_run": {"llm_tokens": LLM_TOKEN_CAP, "gpu_seconds": GPU_SECOND_CAP,
                                      "cpu_core_seconds": CPU_SECOND_CAP, "hang_guard_s": HANG_GUARD_S,
                                      "cpu_cores": 2, "memory": "4G"},
                       "b_run": self.cfg.b_run, "n_e": self.cfg.n_e},
            "environment": env,
            "code": code,
        }
        obj_path = dest / "object.json"
        digest = sha256_text(canonical(obj))
        if obj_path.exists():
            # Written by an earlier attempt of this run (same framework hash): keep it if it
            # verifies. Its code record may name an older commit; the launch lock pins the code.
            old = read_json(obj_path)
            digest = sha256_text(canonical(old))
            if digest != (dest / "object.sha256").read_text(encoding="utf-8").strip():
                raise MissingArtifact(f"{dest}: object.json does not match object.sha256")
            if old.get("framework_hash") != obj["framework_hash"] or old.get("run_id") != obj["run_id"]:
                raise MissingArtifact(f"{dest}: a saved object already exists for another framework or run")
        else:
            atomic_write_json(obj_path, obj)
            atomic_write_text(dest / "object.sha256", digest + "\n")
        return {"path": str(dest.relative_to(self.cfg.root)), "object_sha256": digest, "roles": roles}

    # -- verification -------------------------------------------------------------------------------
    def verify_outputs(self, result: dict, search: dict, election: dict) -> None:
        """Fail loudly if anything the test phase needs is missing or does not verify."""
        problems: list[str] = []
        txt = self.dir / "final_report.txt"
        if not txt.exists() or hash_text(txt.read_text(encoding="utf-8")) != result["final_report_sha256"]:
            problems.append("final report missing or hash mismatch")
        for fw in search["frameworks"]:
            folder = Path(fw["path"])
            if not folder.is_dir() or directory_hash(folder) != fw["framework_hash"]:
                problems.append(f"framework tree {fw['name']}")
        need = {election["elected"], *election["handed_over"]}
        for pt in election["rq4_points"]:
            need.add(pt["elected"])
            need.update(pt["top_n_e"])
        for name in need:
            entry = result["saved_objects"].get(name)
            if entry is None:
                problems.append(f"saved object for {name}")
                continue
            problems.extend(self._verify_object(self.cfg.root / entry["path"], entry["object_sha256"]))
        reg = Registry(self.dir / "registry")  # a fresh load, as a later process would
        expected = 0
        for bank, names, tasks in (("T_train", [f["name"] for f in search["frameworks"]], self.spec.train_tasks),
                                   ("T_eval", election["evaluated_on_t_eval"], self.spec.eval_tasks)):
            by_name = {f["name"]: f for f in search["frameworks"]}
            for name in names:
                fw = by_name[name]
                for task in tasks:
                    for seed in self.spec.seeds:
                        expected += 1
                        try:
                            ident = reg.get(run=self.spec.run_id, step=int(fw["iteration"]), framework=name,
                                            task=task, seed=int(seed), checkpoint=0, model="framework")
                            if ident.bank != bank or ident.framework_hash != fw["framework_hash"]:
                                problems.append(f"registry framework record {name} {task} s{seed}")
                            reg.get(run=self.spec.run_id, step=int(fw["iteration"]), framework=name,
                                    task=task, seed=int(seed), checkpoint=1, model="selected")
                        except (KeyError, ValueError) as exc:
                            problems.append(f"registry {bank} {name} {task} s{seed}: {exc}")
                        if not self._l1_path(bank, dict(fw), task, seed).exists():
                            problems.append(f"L1 result {bank} {name} {task} s{seed}")
        if problems:
            raise MissingArtifact(f"{self.spec.run_id}: {len(problems)} problem(s): {problems[:5]}")
        result["registry_checked"] = {"framework_records": expected}

    @staticmethod
    def _verify_object(dest: Path, want: str) -> list[str]:
        try:
            obj = read_json(dest / "object.json")
        except (OSError, ValueError):
            return [f"{dest}: object.json unreadable"]
        out = []
        if sha256_text(canonical(obj)) != want:
            out.append(f"{dest}: object hash mismatch")
        files_dir = dest / "framework"
        if not files_dir.is_dir() or directory_hash(files_dir) != obj.get("framework_hash"):
            out.append(f"{dest}: framework files missing or changed")
        return out

    def _light_verify(self, result: dict) -> None:
        problems = []
        txt = self.dir / "final_report.txt"
        if not txt.exists() or hash_text(txt.read_text(encoding="utf-8")) != result["final_report_sha256"]:
            problems.append("final report")
        for entry in result["saved_objects"].values():
            problems.extend(self._verify_object(self.cfg.root / entry["path"], entry["object_sha256"]))
        if problems:
            raise MissingArtifact(f"{self.spec.run_id}: completed run no longer verifies: {problems[:5]}")

    def _check_abort(self) -> None:
        if self.shared.abort.is_set():
            raise Aborted("; ".join(self.shared.abort_reason) or "aborted")
