"""COMPLETE run (definition v3.3: DT.9.1 to DT.9.5, Annex A biz_run_request): one run, one cost estimate and
approval at the start, phase A and phase B.

The run Intelek sees is the COMPLETE run: its states are DT.9.2's (REQUESTED, SNAPSHOT_FROZEN, NEEDS_APPROVAL,
PHASE_A_RUNNING, AWAITING_BATCHES, PHASE_B_RUNNING, CLOSED, FAILED, CANCELLED) and the approval goes to its
run_id. It does its work with the engine's capture and enrichment, as two runs of its own (parent_run_id in
their request), given the COMPLETE run's approvals so they never stop on their own:

- start: snapshot, precheck, customer extract age and the estimate of the whole run (Apify + model, DT.9.5);
  above cost_approval_threshold_usd, or with an old extract, it waits in NEEDS_APPROVAL;
- phase A: capture, filter, first match, then the enrichment's crawl, preparation and sending to the model;
- AWAITING_BATCHES while the model works in BATCH mode;
- phase B: collection, second match, score; CLOSED.

If the counted tokens exceed what was approved by more than cost_overrun_ratio, the enrichment stops and the
COMPLETE run goes back to NEEDS_APPROVAL; its new approval is passed on (DT.9.5).

The estimate at the start does not know how many businesses will pass the filter: it counts every result of
every search (queries x results cap) as a lead for the model, the upper bound.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from .. import cost, llm, runs
from ..config import precheck
from ..state import RunContext, customer_index, extract_age_days, resume_context
from ..store import ENGINE_VIEWS
from .capture import (CaptureRequest, RunFailed, _extract_problem, _queries, _running_areas, resume_capture,
                      run_capture)
from .enrich import EnrichRequest, resume_enrich, run_enrich


@dataclass
class CompleteRequest:
    country: str
    profile: str
    area_ids: list[str]
    terms: list[str]
    requested_by: str
    max_places_per_search: int | None = None
    subdivide: bool = False
    llm_mode: str = "AUTO"
    request_id: str | None = None


@dataclass
class Engine:
    """What the steps need to call the outside world (the real ones in leadgen.py, fakes in the tests)."""
    capturer: object
    provider: object
    crawler: object
    vat_checker: object = None
    check_provider: object = None


def _fail(ctx: RunContext, message: str):
    ctx.set_state("FAILED", message)
    raise RunFailed(message)


def _approvals(store, run_id: str) -> tuple[float | None, bool]:
    """(latest COST amount, extract approved) of a run."""
    rows = store.select("biz_run_approval", {"run_id": run_id})
    costs = sorted((a for a in rows if a["approval_type"] == "COST"), key=lambda a: a["inserted_at"])
    amount = float(costs[-1].get("approved_amount_usd") or 0) or None if costs else None
    return amount, any(a["approval_type"] == "STALE_CUSTOMER_EXTRACT" for a in rows)


def _children(store, run_id: str) -> dict[str, dict]:
    """run_type -> current row of the COMPLETE run's capture and enrichment."""
    rows = store.select("pipeline_run")
    mine = {r["run_id"] for r in rows if json.loads(r.get("request_json") or "{}").get("parent_run_id") == run_id}
    return {r["run_type"]: r for r in runs.current_states([r for r in rows if r["run_id"] in mine]).values()}


def _estimate(store, run_id: str) -> float:
    return sum(float(r["amount_usd"]) for r in store.select("cost_ledger", {"run_id": run_id})
               if r["kind"] == "ESTIMATED")


def start(store, engine: Engine, req: CompleteRequest) -> tuple[RunContext, dict]:
    """DT.9.1's start: snapshot, checks and the estimate of the whole run; then phase A, or NEEDS_APPROVAL."""
    ctx = RunContext(store, runs.new_id("run"), "COMPLETE", req.country, req.profile, req.requested_by)
    ctx.set_state("REQUESTED", request=dict(req.__dict__))
    ctx.freeze_snapshot()
    ctx.set_state("SNAPSHOT_FROZEN")
    cfg = ctx.config()
    pre = precheck(cfg, req.area_ids, req.terms, needs_scoring=True)
    ctx.log += [f"warning: {w}" for w in pre.warnings]
    if pre.blocking:
        _fail(ctx, "precheck: " + "; ".join(pre.blocking))
    missing = store.missing_views(ENGINE_VIEWS)
    if missing:
        _fail(ctx, f"the engine's views {', '.join(missing)} are not in the database: run `python leadgen.py dbt`")
    conflicts = runs.area_conflicts(req.area_ids, _running_areas(store, ctx.run_id), cfg.search_areas())
    if conflicts:
        _fail(ctx, f"areas already being captured: {conflicts}")
    max_places = int(req.max_places_per_search or cfg.param("default_max_places_per_search", 50))
    creq = CaptureRequest(req.country, req.profile, req.area_ids, req.terms, req.requested_by, max_places,
                          req.subdivide)
    n_queries = len(_queries(cfg, creq))
    apify = cost.capture_cost(n_queries, max_places, cost.Prices.from_config(cfg))
    leads = n_queries * max_places               # upper bound: every result reaches the model
    mode = llm.choose_mode(req.llm_mode, leads, int(cfg.param("llm_direct_max_requests", 50)))
    model = cost.enrich_estimate(cfg, leads, mode)
    store.insert("cost_ledger", [
        {"run_id": ctx.run_id, "provider": "APIFY", "kind": "ESTIMATED", "amount_usd": apify,
         "detail": f"{n_queries} queries x {max_places} places"},
        {"run_id": ctx.run_id, "provider": "LLM", "kind": "ESTIMATED", "amount_usd": model,
         "detail": f"up to {leads} leads, mode {mode}"}])
    need = _missing(store, ctx, cfg)
    if need:
        ctx.set_state("NEEDS_APPROVAL", "; ".join(need))
        return ctx, {"run_id": ctx.run_id, "state": ctx.state, "estimate_usd": round(apify + model, 2),
                     "needs_approval": "; ".join(need)}
    return _drive(ctx, cfg, engine)


def _missing(store, ctx: RunContext, cfg) -> list[str]:
    """What the COMPLETE run still needs before phase A: the extract approval, and a COST approval of at least
    the estimate if it is above the threshold (DT.9.5)."""
    amount, extract_ok = _approvals(store, ctx.run_id)
    out = []
    _, extracts = customer_index(store, ctx.country)
    problem = _extract_problem(extract_age_days(extracts, ctx.country, store.now()),
                               cfg.param("customer_extract_max_age_days"), ctx.country)
    if problem and not extract_ok:
        out.append(f"{problem}: approve-extract {ctx.run_id}")
    est = _estimate(store, ctx.run_id)
    if cost.needs_approval(est, float(cfg.param("cost_approval_threshold_usd")), amount):
        out.append(f"estimated {est:.2f} USD (Apify and model) is above the approval threshold: "
                   f"approve-cost {ctx.run_id} --amount {est:.2f}")
    return out


def advance(store, engine: Engine, run_id: str, batches: bool = True) -> tuple[RunContext, dict]:
    """The COMPLETE run one step further: after its approval, or while its phases run (`poll`)."""
    ctx = resume_context(store, run_id)
    if ctx.run_type != "COMPLETE":
        raise ValueError(f"{run_id} is not a COMPLETE run")
    if ctx.state in ("CLOSED", "FAILED", "CANCELLED"):
        return ctx, {"run_id": run_id, "state": ctx.state, "message": "nothing to do"}
    cfg = ctx.config()
    kids = _children(store, run_id)
    if ctx.state == "NEEDS_APPROVAL" and not kids:
        need = _missing(store, ctx, cfg)
        if need:
            return ctx, {"run_id": run_id, "state": ctx.state, "message": "; ".join(need)}
    return _drive(ctx, cfg, engine, batches)


def _drive(ctx: RunContext, cfg, engine: Engine, batches: bool = True) -> tuple[RunContext, dict]:
    store = ctx.store
    req = CompleteRequest(**{k: v for k, v in ctx.request.items()})      # type: ignore[attr-defined]
    amount, extract_ok = _approvals(store, ctx.run_id)
    kids = _children(store, ctx.run_id)
    if ctx.state != "PHASE_A_RUNNING" and "ENRICH" not in kids:
        ctx.set_state("PHASE_A_RUNNING")
    try:
        cap = kids.get("CAPTURE")
        if cap is None:
            c, _ = run_capture(store, engine.capturer, CaptureRequest(
                req.country, req.profile, req.area_ids, req.terms, req.requested_by, req.max_places_per_search,
                req.subdivide, approve_stale_extract=extract_ok, approve_cost_usd=amount,
                request_id=req.request_id, parent_run_id=ctx.run_id))
            cap = {"run_id": c.run_id, "state": c.state, "capture_batch_id": c.capture_batch_id, "message": None}
        elif cap["state"] == "NEEDS_APPROVAL":         # not expected: it was given the COMPLETE run's approvals
            c, _ = resume_capture(store, engine.capturer, cap["run_id"])
            cap = {**cap, "state": c.state}
        if cap["state"] != "CLOSED":
            return _follow(ctx, cap, "capture")
        ctx.capture_batch_id = cap["capture_batch_id"]
        enr = kids.get("ENRICH")
        if enr is None:
            e, _ = run_enrich(store, engine.provider, engine.crawler, EnrichRequest(
                cap["capture_batch_id"], req.requested_by, req.llm_mode or "AUTO", request_id=req.request_id,
                approve_cost_usd=amount, parent_run_id=ctx.run_id), engine.vat_checker, engine.check_provider)
            enr = {"run_id": e.run_id, "state": e.state}
        elif enr["state"] == "NEEDS_APPROVAL" and amount is not None:
            child_amount, _ = _approvals(store, enr["run_id"])
            if child_amount is None or amount > child_amount:          # the COMPLETE run's new approval
                store.insert("biz_run_approval", [{"run_id": enr["run_id"], "approval_type": "COST",
                                                   "approved_amount_usd": amount, "approved_by": req.requested_by,
                                                   "comment": f"approved on {ctx.run_id}"}])
                e, _ = resume_enrich(store, engine.provider, engine.crawler, enr["run_id"], engine.vat_checker,
                                     engine.check_provider)
                enr = {"run_id": e.run_id, "state": e.state}
        elif enr["state"] == "AWAITING_BATCHES" and batches:
            e, _ = resume_enrich(store, engine.provider, engine.crawler, enr["run_id"], engine.vat_checker,
                                 engine.check_provider)
            enr = {"run_id": e.run_id, "state": e.state}
        return _follow(ctx, enr, "enrichment")
    except RunFailed as e:
        if ctx.state not in ("FAILED", "CANCELLED"):
            ctx.set_state("FAILED", str(e))
        return ctx, {"run_id": ctx.run_id, "state": ctx.state, "message": str(e)}


def _follow(ctx: RunContext, child: dict, what: str) -> tuple[RunContext, dict]:
    """The COMPLETE run's state from its current step's (DT.9.2)."""
    s = child["state"]
    rows = ctx.store.select("pipeline_run", {"run_id": child["run_id"]})
    msg = runs.current_states(rows)[child["run_id"]].get("message") if rows else None
    if ctx.state == "NEEDS_APPROVAL" and s not in ("NEEDS_APPROVAL", "FAILED", "CANCELLED"):
        ctx.set_state("PHASE_A_RUNNING", "approved")           # its step went on after the new approval
    if s in ("FAILED", "CANCELLED"):
        ctx.set_state("FAILED", f"{what} {child['run_id']} {s}: {msg}")
    elif s == "NEEDS_APPROVAL":
        if ctx.state != "NEEDS_APPROVAL":
            ctx.set_state("NEEDS_APPROVAL", f"{what}: {msg}; approve-cost {ctx.run_id} --amount …")
    elif s == "AWAITING_BATCHES":
        if ctx.state != "AWAITING_BATCHES":
            ctx.set_state("AWAITING_BATCHES", msg)
    elif s == "COLLECTING":
        if ctx.state != "PHASE_B_RUNNING":
            ctx.set_state("PHASE_B_RUNNING")
    elif s == "CLOSED" and what == "enrichment":
        if ctx.state != "PHASE_B_RUNNING":
            ctx.set_state("PHASE_B_RUNNING")
        ctx.set_state("CLOSED", msg)
    return ctx, {"run_id": ctx.run_id, "state": ctx.state, "capture_batch_id": ctx.capture_batch_id,
                 "step": what, "step_run_id": child["run_id"], "message": msg}
