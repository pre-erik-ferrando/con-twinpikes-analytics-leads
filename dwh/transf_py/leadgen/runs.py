"""Run control (DT.9 as revised): run types, state transitions and area locking.

ops.pipeline_run keeps one row per state change; the current state of a run is its latest row.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from .domain import TERMINAL_RUN_STATES

# Allowed transitions. NEEDS_APPROVAL (DT.9.2): a capture whose cost or customer extract needs an approval,
# an enrichment whose cost does (AWAITING_COST_APPROVAL, its former name, in older runs); AWAITING_BATCHES
# only in BATCH mode.
TRANSITIONS = {
    "REQUESTED": {"SNAPSHOT_FROZEN", "FAILED", "CANCELLED"},
    "SNAPSHOT_FROZEN": {"RUNNING", "NEEDS_APPROVAL", "PHASE_A_RUNNING", "FAILED", "CANCELLED"},
    "NEEDS_APPROVAL": {"RUNNING", "PHASE_A_RUNNING", "FAILED", "CANCELLED"},
    "AWAITING_COST_APPROVAL": {"RUNNING", "FAILED", "CANCELLED"},
    "RUNNING": {"AWAITING_BATCHES", "NEEDS_APPROVAL", "COLLECTING", "CLOSED", "FAILED", "CANCELLED"},
    "AWAITING_BATCHES": {"COLLECTING", "PHASE_B_RUNNING", "FAILED", "CANCELLED"},
    "COLLECTING": {"AWAITING_BATCHES", "CLOSED", "FAILED", "CANCELLED"},
    # a COMPLETE run (DT.9.2): SNAPSHOT_FROZEN -> [NEEDS_APPROVAL] -> PHASE_A_RUNNING -> [AWAITING_BATCHES]
    # -> PHASE_B_RUNNING -> CLOSED; NEEDS_APPROVAL again if the counted tokens exceed what was approved
    "PHASE_A_RUNNING": {"NEEDS_APPROVAL", "AWAITING_BATCHES", "PHASE_B_RUNNING", "FAILED", "CANCELLED"},
    "PHASE_B_RUNNING": {"AWAITING_BATCHES", "CLOSED", "FAILED", "CANCELLED"},
    "CLOSED": set(), "FAILED": set(), "CANCELLED": set(),
}


class TransitionError(Exception):
    pass


def check_transition(current: str | None, new: str) -> None:
    if current is None:
        if new != "REQUESTED":
            raise TransitionError(f"a run starts in REQUESTED, not {new}")
        return
    if new not in TRANSITIONS[current]:
        raise TransitionError(f"{current} -> {new} is not allowed")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def current_states(rows: list[dict]) -> dict[str, dict]:
    """run_id -> its latest pipeline_run row."""
    out: dict[str, dict] = {}
    for r in rows:
        cur = out.get(r["run_id"])
        if cur is None or r["inserted_at"] >= cur["inserted_at"]:
            out[r["run_id"]] = r
    return out


def ancestors(area_id: str, areas: dict[str, dict]) -> set[str]:
    out, seen = set(), set()
    cur = areas.get(area_id, {}).get("parent_area_id")
    while cur and cur not in seen:
        seen.add(cur)
        out.add(cur)
        cur = areas.get(cur, {}).get("parent_area_id")
    return out


@dataclass
class LockConflict:
    run_id: str
    area_id: str
    other_area_id: str


def area_conflicts(requested: list[str], running: dict[str, list[str]], areas: dict[str, dict]) -> list[LockConflict]:
    """A new run is rejected only if it shares areas with a run in progress: the same area, one that
    contains it or one it contains (DT.9.3). Runs on different areas go in parallel."""
    out = []
    for run_id, their in running.items():
        for a in requested:
            a_up = ancestors(a, areas)
            for b in their:
                if a == b or b in a_up or a in ancestors(b, areas):
                    out.append(LockConflict(run_id, a, b))
    return out


def new_requests(store) -> list[dict]:
    """The rows of biz_run_request (DT.9.1) no run has taken yet, oldest first. A run records the request it
    comes from in its request (request_json.request_id), so each request is launched once."""
    taken = set()
    for r in store.select("pipeline_run", {"state": "REQUESTED"}):
        rid = json.loads(r.get("request_json") or "{}").get("request_id")
        if rid:
            taken.add(str(rid))
    rows = [r for r in store.select("biz_run_request") if str(r["request_id"]) not in taken]
    return sorted(rows, key=lambda r: r["requested_at"])


def to_continue(store) -> list[dict]:
    """The runs the orchestrator continues by itself (DT.9.1, DT.9.4), oldest first: waiting in NEEDS_APPROVAL
    with an approval written in Intelek since it stopped (biz_run_approval; resume checks it is enough),
    waiting for the model's batches (AWAITING_BATCHES), or a COMPLETE run in one of its phases. The capture
    and enrichment of a COMPLETE run (parent_run_id) are left to it."""
    rows = store.select("pipeline_run")
    states = current_states(rows)
    children = {r["run_id"] for r in rows if json.loads(r.get("request_json") or "{}").get("parent_run_id")}
    last_approval: dict[str, object] = {}
    for a in store.select("biz_run_approval"):
        if a["run_id"] not in last_approval or a["inserted_at"] > last_approval[a["run_id"]]:
            last_approval[a["run_id"]] = a["inserted_at"]
    out = [r for r in states.values() if r["run_id"] not in children and (
           r["state"] in ("AWAITING_BATCHES", "PHASE_A_RUNNING", "PHASE_B_RUNNING")
           or (r["state"] == "NEEDS_APPROVAL" and r["run_id"] in last_approval
               and last_approval[r["run_id"]] >= r["inserted_at"]))]
    return sorted(out, key=lambda r: r["inserted_at"])


def in_progress(states: dict[str, dict]) -> dict[str, dict]:
    return {k: v for k, v in states.items() if v["state"] not in TERMINAL_RUN_STATES}
