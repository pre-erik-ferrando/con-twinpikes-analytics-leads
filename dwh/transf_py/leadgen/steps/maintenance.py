"""REPROCESS_RULES, CUSTOMER_REMATCH, Salesforce's status effects and the validation helpers.

- REPROCESS_RULES: re-applies the filter and the customer match with the current configuration, with no
  new capture, crawl or model call (free). Mandatory after activating a new profile (review DT.4.4).
  New candidates without a verdict count as UNSURE until the next ENRICH (DT.5.3).
- There is no rescoring run any more (SCORE_ONLY stays in the domain for old runs): the score is computed
  live in SQL (dbt view lgn_f2_score) with the current configuration, so a change of points or bands shows
  at once; an exported lead keeps the score frozen at its export (export_lead_out).
- CUSTOMER_REMATCH (DF.6, DT.5): after loading a new extract, re-matches every lead not excluded, published
  ones included. Matching ones become Excluded in validation (customer) and are not exported again; a published
  one leaves Published (lgn_v_lead.des_status). A Salesforce "already customer" keeps it Published (DT.8.4).
"""
from __future__ import annotations

import json

from .. import runs
from ..config import precheck
from ..domain import ENGINE_EXCLUDED, TERMINAL_RUN_STATES
from ..matching import MatchConfig, apply_verdicts, match
from ..state import (RunContext, aliases, business_views, current_validations, customer_index, latest, published_ids,
                     resume_context, sync_human_decisions)
from ..store import ENGINE_VIEWS
from .capture import RunFailed
from .common import (current_web, deciding_matches, facts_from_google, facts_with_web, is_customer, lead_cards,
                     mark_auto_excluded, match_row, run_filter)


def _start(store, run_type, country, profile, by, request) -> tuple[RunContext, object]:
    ctx = RunContext(store, runs.new_id("run"), run_type, country, profile, by)
    ctx.set_state("REQUESTED", request=request)
    sync_human_decisions(ctx)
    ctx.freeze_snapshot()
    ctx.set_state("SNAPSHOT_FROZEN")
    return ctx, ctx.config()


def _rematch(ctx, cfg, ids: set[int], match_pass: str) -> dict[int, object]:
    """Pass 1 with Google data, or pass 2 with the stored web facts when the lead was enriched;
    stored verdicts are reused, new candidates count as UNSURE."""
    store = ctx.store
    index, extracts = customer_index(store, ctx.country)
    mc = MatchConfig.from_config(cfg)
    ext = ",".join(sorted(e["extract_id"] for e in extracts.values())) or None
    views = business_views(store, ctx.country, ids)
    web = current_web(store, ctx.country, ctx.profile, ids)
    prev = deciding_matches(store, ctx.country, ids)
    legal = cfg.legal_forms()
    out, rows = {}, []
    for b, v in views.items():
        facts = facts_with_web(v, web[b], legal) if b in web else facts_from_google(v)
        res = match(facts, index, mc)
        if res.outcome == "CANDIDATES":
            # Verdicts the model already gave: DIFFERENT for every candidate of a NO_MATCH row, or the
            # verdict on the one customer of a CUSTOMER row. Any other candidate is new: UNSURE.
            old = prev.get(b) or {}
            known: dict[str, str] = {}
            if old.get("verdict") == "DIFFERENT":
                known = {c["customer_code"]: "DIFFERENT" for c in json.loads(old.get("candidates_json") or "[]")}
            elif old.get("verdict") in ("SAME", "UNSURE") and old.get("customer_code"):
                known = {old["customer_code"]: old["verdict"]}
            res = apply_verdicts(res, {c.ref: known.get(c.customer.customer_code, "UNSURE") for c in res.candidates})
        out[b] = res
        rows.append(match_row(ctx, res, match_pass, ext))
    store.insert("customer_match_out", rows)
    return out


def run_reprocess(store, country: str, profile: str, by: str, capture_batch_id: str | None = None,
                  request_id: str | None = None) -> tuple[RunContext, dict]:
    ctx, cfg = _start(store, "REPROCESS_RULES", country, profile, by,
                      {"capture_batch_id": capture_batch_id, "request_id": request_id})
    pre = precheck(cfg, needs_scoring=True)
    missing = store.missing_views(ENGINE_VIEWS)
    if missing:
        pre.blocking.append(f"the engine's views {', '.join(missing)} are not in the database: run "
                            "`python leadgen.py dbt`")
    if pre.blocking:
        ctx.set_state("FAILED", "precheck: " + "; ".join(pre.blocking))
        raise RunFailed(ctx.log[-1])
    ctx.set_state("RUNNING")
    try:
        if capture_batch_id:
            ids = {r["business_id"] for r in store.select("capture_batch_lead", {"capture_batch_id": capture_batch_id})}
        else:
            ids = {r["business_id"] for r in store.select("capture_batch_lead", {"country": country})
                   if r.get("profile") == profile}
        views = business_views(store, country, ids)
        decisions = run_filter(ctx, set(views))
        included = {b for b, d in decisions.items() if d["decision"] == "INCLUDE"}
        n_incl = len(included)
        _rematch(ctx, cfg, included, "CAPTURE")
        ids = included
        web = current_web(store, country, profile, ids)
        matches = deciding_matches(store, country, ids)
        scored = {b for b in views if web.get(b, {}).get("validation") in ("VALID", "REVIEW")
                  and not is_customer(matches.get(b))}
        mark_auto_excluded(store, country, profile)
        summary = {"businesses": len(views), "included": n_incl, "scored": len(scored),
                   "note": "scores are live: lgn_f2_score, with the current configuration"}
    except Exception as e:                    # noqa: BLE001
        ctx.set_state("FAILED", f"{type(e).__name__}: {e}")
        raise
    ctx.set_state("CLOSED", json.dumps(summary))
    return ctx, summary


def run_rematch(store, country: str, by: str, profile: str = "POOL_SPECIALIST") -> tuple[RunContext, dict]:
    ctx, cfg = _start(store, "CUSTOMER_REMATCH", country, profile, by, {"country": country})
    ctx.set_state("RUNNING")
    try:
        # Pending and Approved: every lead not excluded, in ANY profile (the customer match is per
        # business, not per profile); published leads too: a match disqualifies them (DF.6).
        # `profile` only labels the run.
        included = {b for (b, _p), r in store.filter_decisions(country, None, any_profile=True).items()
                    if r["decision"] == "INCLUDE"}
        before = deciding_matches(store, country, included)
        res = _rematch(ctx, cfg, included, "REMATCH")
        for p in sorted({r["profile"] for r in store.select("biz_lead_validation", {"country": country})}):
            mark_auto_excluded(store, country, p)
        published = published_ids(store, country)
        newly = [b for b, r in res.items() if r.outcome == "CUSTOMER" and not is_customer(before.get(b))]
        summary = {"rematched": len(res), "new_customers": len(newly),
                   "published_disqualified": len([b for b in newly if b in published])}
    except Exception as e:                    # noqa: BLE001
        ctx.set_state("FAILED", f"{type(e).__name__}: {e}")
        raise
    ctx.set_state("CLOSED", json.dumps(summary))
    return ctx, summary


# --------------------------------------------------------------------------- validation (CLI while Intelek cannot write)
def _second(ts):
    """biz_lead_validation.captured_at is stored to the second (Intelek drops milliseconds)."""
    return ts.replace(microsecond=0) if ts is not None else None


def to_review(store, capture_batch_id: str) -> list[int]:
    """Scored leads of the batch whose current decision is Pending or none, not excluded nor customer."""
    batches = store.select("capture_batch", {"capture_batch_id": capture_batch_id})
    if not batches:
        raise ValueError(f"capture batch {capture_batch_id} not found")
    batch = batches[0]
    country, profile = batch["country"], batch["profile"]
    al = aliases(store)       # an absorbed business is reviewed as the one that absorbed it, in its own batch
    ids = {r["business_id"] for r in store.select("capture_batch_lead", {"capture_batch_id": capture_batch_id})
           if r["business_id"] not in al}
    web = current_web(store, country, profile, ids)
    scored = {b for b in ids if web.get(b, {}).get("validation") in ("VALID", "REVIEW")}   # what lgn_f2_score scores
    vals = current_validations(store, country, profile)
    matches = deciding_matches(store, country, scored)
    return sorted(b for b in scored if vals.get(b, {}).get("decision", "Pending") == "Pending"
                  and not is_customer(matches.get(b)))


def _decide(store, batch: dict, ids: list[int], by: str, values: dict) -> None:
    """A decision of Sales Ops on these leads, in the row each one has in biz_lead_validation (one row per lead, found
    16-12-2026: a second row let Sales Ops edit the old one). A lead without a row gets one; so does, after a merge, a
    lead whose current decision is in the absorbed business's row, because its own older row would not count."""
    values = {**dict.fromkeys(("exclusion_reason", "subsidiary_code", "customer_code", "duplicate_of", "active_filter")),
              **values, "reviewed_by": by}
    country, profile = batch["country"], batch["profile"]
    own: dict[int, dict] = {}
    for v in store.select("biz_lead_validation", {"country": country, "profile": profile}):
        old = own.get(v["business_id"])
        if old is None or (v["row_created_at"], v["reviewed_by"]) >= (old["row_created_at"], old["reviewed_by"]):
            own[v["business_id"]] = v
    current = current_validations(store, country, profile)
    rows = {b: own[b]["row"] for b in ids if b in own and current.get(b, own[b])["row"] == own[b]["row"]}
    if rows:
        store.update("biz_lead_validation", sorted(rows.values()), values)
    new = [b for b in ids if b not in rows]
    cards = lead_cards(store, country, profile, new)
    store.insert("biz_lead_validation", [{
        "business_id": b, **cards[b], "profile": profile, "country": country, "run_id": batch["run_id"],
        "capture_batch_id": batch["capture_batch_id"], "captured_at": _second(batch["captured_at"]), **values} for b in new])


def approve_rest(store, capture_batch_id: str, by: str, visible: list[int] | None = None,
                 active_filter: str | None = None) -> int:
    """Approves the Pending leads of the batch: only those shown (`visible`) or, with visible=None,
    "Approve the rest of the batch" (review DT.8: explicit scope, audited)."""
    batch = store.select("capture_batch", {"capture_batch_id": capture_batch_id})[0]
    mark_auto_excluded(store, batch["country"], batch["profile"])    # what the engine excludes today is not approved
    pending = to_review(store, capture_batch_id)
    ids = [b for b in pending if visible is None or b in set(visible)]
    _decide(store, batch, ids, by, {"decision": "Approved", "active_filter": active_filter,
                                    "approval_scope": "REST_OF_BATCH" if visible is None else "LEAD"})
    return len(ids)


def record_validated(store, country: str, profile: str, run_id: str) -> int:
    """lead_validated_out: the date of every decision that changed since the last save (the client's, 16-12-2026).
    Intelek edits the decision in place and leaves no date, so it is when Save Validation ran. A lead reopened
    since is recorded as Pending, so its next decision gets a new date. Returns the decisions dated."""
    log = sorted(store.select("lead_validated_out"), key=lambda r: r["save_no"])
    seen = {(r["validation_row"], r["business_id"]): r["decision"] for r in log}
    save_no, now = (log[-1]["save_no"] if log else 0) + 1, store.now()
    # Excluded in … is the engine's, not a decision of Sales Ops: no date, like Pending
    current = [{**v, "decision": "Pending" if v["decision"] in ENGINE_EXCLUDED else v["decision"]}
               for v in current_validations(store, country, profile).values()]
    rows = [{"save_no": save_no, "validation_row": v["row"], "business_id": v["business_id"], "country": country, "profile": profile,
             "decision": v["decision"], "validated_at": None if v["decision"] == "Pending" else now, "run_id": run_id}
            for v in current
            if v["decision"] != seen.get((v["row"], v["business_id"]), "Pending")]
    store.insert("lead_validated_out", rows)
    return sum(1 for r in rows if r["decision"] != "Pending")


def reject(store, capture_batch_id: str, business_id: int, reason: str, by: str, customer_code: str | None = None,
           subsidiary_code: str | None = None, duplicate_of: int | None = None, comment: str | None = None) -> None:
    batch = store.select("capture_batch", {"capture_batch_id": capture_batch_id})[0]
    cfg = RunContext(store, "", "", batch["country"], batch["profile"], by).config()
    r = cfg.validation_reasons().get(reason)
    if r is None:
        raise ValueError(f"unknown rejection reason {reason}")
    if r.get("requires_customer_code") and not customer_code:
        raise ValueError(f"{reason} needs the customer code")
    if r.get("requires_duplicate_of") and not duplicate_of:
        raise ValueError(f"{reason} needs the business that stays (duplicate_of)")
    _decide(store, batch, [business_id], by, {
        "decision": "Rejected", "exclusion_reason": reason, "customer_code": customer_code,
        "subsidiary_code": subsidiary_code, "duplicate_of": duplicate_of, "comment": comment, "approval_scope": "LEAD"})


def cancel_run(store, run_id: str, by: str) -> dict:
    """A run left unfinished (killed, or waiting for something that will not come) ends CANCELLED: its areas
    are free again and a new enrich can start on its batch. Batches already at the model's provider are not
    stopped: they are listed so they can be cancelled there."""
    ctx = resume_context(store, run_id)
    if ctx.state in TERMINAL_RUN_STATES:
        raise ValueError(f"run {run_id} is already {ctx.state}")
    before = ctx.state
    open_batches = [r["external_id"] or r["batch_id"]
                    for r in latest(store.select("llm_batch", {"run_id": run_id}), ("batch_id",)).values()
                    if r["status"] in ("PREPARING", "SUBMITTED")]
    ctx.set_state("CANCELLED", f"cancelled by {by} (was {before})")
    if ctx.run_type == "COMPLETE":                 # its capture and enrichment go with it
        rows = store.select("pipeline_run")
        kids = {r["run_id"] for r in rows if json.loads(r.get("request_json") or "{}").get("parent_run_id") == run_id}
        for kid, cur in runs.current_states([r for r in rows if r["run_id"] in kids]).items():
            if cur["state"] not in TERMINAL_RUN_STATES:
                open_batches += cancel_run(store, kid, by)["batches_left_at_provider"]
    return {"run_id": run_id, "was": before, "batches_left_at_provider": open_batches}


def reopen(store, capture_batch_id: str, business_id: int, by: str) -> None:
    """Approved or Rejected -> Pending, only before export (review DT.8). Reopening sets the lead's row
    back to Pending; reopening an ALREADY_CUSTOMER rejection also retracts the customer correction it created, so the
    automatic match decides again, and reopening a DUPLICATE one undoes the merge (UNALIAS)."""
    batch = store.select("capture_batch", {"capture_batch_id": capture_batch_id})[0]
    if business_id in published_ids(store, batch["country"]):
        raise ValueError("a Published lead cannot go back to Pending (if its upload failed, confirm the "
                         "export FAILED first)")
    own = [r for r in store.select("biz_lead_validation", {"business_id": business_id, "profile": batch["profile"]})]
    own_last = max(own, key=lambda r: (r["row_created_at"], r["reviewed_by"])) if own else {}
    if (own_last.get("decision") == "Rejected" and own_last.get("exclusion_reason") == "DUPLICATE"
            and business_id in aliases(store)):
        store.insert("business_identity_out", [{"kind": "UNALIAS", "business_id": business_id,
                                                "other_business_id": None, "reason": "HUMAN_REOPEN",
                                                "run_id": batch["run_id"]}])
    cur = current_validations(store, batch["country"], batch["profile"]).get(business_id) or {}
    if cur.get("decision") == "Rejected" and cur.get("exclusion_reason") == "ALREADY_CUSTOMER":
        store.insert("customer_match_out", [{
            "run_id": batch["run_id"], "business_id": business_id, "country": batch["country"],
            "profile": batch["profile"], "match_pass": "MANUAL", "origin": "HUMAN", "outcome": "RETRACTED",
            "signal": "HUMAN", "reason_text": f"Sales Ops reopened the lead ({by}): not a customer correction any more"}])
    _decide(store, batch, [business_id], by, {"decision": "Pending", "approval_scope": "LEAD"})
    mark_auto_excluded(store, batch["country"], batch["profile"])


# --------------------------------------------------------------------------- Salesforce status (DT.8.4)
def current_sf_status(store, country: str) -> dict[str, dict]:
    """lead_code -> its current state in Salesforce (lgn_d_sf_status, is_current: the latest month, the
    latest import within it)."""
    return {r["lead_code"]: r for r in store.read_view("lgn_d_sf_status", {"country": country, "is_current": 1})}


def apply_sf_status(store, country: str) -> int:
    """v3.3 DT.8.4: a lead currently DISCARDED with ALREADY_CUSTOMER counts as a failure of the automatic
    match: a SALESFORCE match without customer code (the file does not bring it). The exclusion itself
    needs no step: lgn_f_exclusion reads it from the file. CONVERTED, WORKING and NURTURING change
    nothing: the lead stays Published. Idempotent per lead; returns the new matches."""
    done = {r["business_id"] for r in store.select("customer_match_out", {"country": country})
            if r.get("origin") == "SALESFORCE"}
    matches = []
    for code, r in current_sf_status(store, country).items():
        if r["status"] != "DISCARDED" or r.get("discard_reason") != "ALREADY_CUSTOMER" or r["business_id"] in done:
            continue
        done.add(r["business_id"])
        matches.append({"run_id": "salesforce", "business_id": r["business_id"], "country": country,
                        "profile": None, "match_pass": "MANUAL", "origin": "SALESFORCE", "outcome": "CUSTOMER",
                        "signal": None, "customer_code": None,
                        "reason_text": f"Salesforce status {r['status_month']}: discarded, already a customer"})
    store.insert("customer_match_out", matches)
    # a lead discarded in Salesforce is excluded for good (lgn_f_exclusion): its Pending rows say so now, not at the
    # next capture or enrichment, so Save Validation never approves it
    for profile in sorted({v["profile"] for v in store.select("biz_lead_validation", {"country": country})
                           if v.get("profile")}):
        mark_auto_excluded(store, country, profile)
    return len(matches)


# --------------------------------------------------------------------------- normalization
def renormalize_places(store, country: str) -> int:
    """Rewrites the filter's normalized texts (name_norm, owner_description_norm, categories_norm) of the
    country's listings whose current row differs from what capture.filter_texts gives today: after a change
    in normalize.py, or for listings captured before these columns existed. Insert-only: a copy of the
    current row, stamped by the server now (a timestamp computed here could land before the original when
    the client's and the server's time zones differ). No Apify, no website, no model. Returns the listings
    rewritten."""
    from ..state import latest_places
    from .capture import filter_texts

    out = []
    for r in latest_places(store, country).values():
        texts = filter_texts(r.get("name"), r.get("owner_description"), r.get("categories"))
        if any((r.get(k) or ([] if k == "categories_norm" else "")) != v for k, v in texts.items()):
            row = {k: v for k, v in r.items() if k != "inserted_at"}
            out.append({**row, **texts})
    store.insert("place_norm_out", out)
    return len(out)
