"""CAPTURE (review DT.9): Google Maps capture, normalization, identity, filter and first customer
match. Creates a capture batch and estimates the cost of enriching it. Old phase A of the v2.2 run.

IMPORT_LIST (review DT.3.5) [PROPUESTA]: one query per row of an own list (name + country, and the city
if given), at most 3 results; the result with the highest name similarity (>= import_match_min_similarity)
or matching phone/domain is kept; below the threshold the row is UNMATCHED, two tied rows AMBIGUOUS.
Matched listings enter a capture batch with source IMPORT and follow the normal flow.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from rapidfuzz.fuzz import token_sort_ratio

from .. import apify, cost, llm, runs
from ..config import precheck
from ..geo import outline_geojson
from ..identity import Business, Listing, assign, resolve_alias
from ..normalize import (name_keys, normalize_category, normalize_phone, normalize_postal_code, normalize_text,
                         registrable_domain)
from ..state import (resume_context, RunContext, business_views, customer_index, extract_age_days, links, aliases,
                     launch_source, sync_human_decisions, current_validations)
from ..store import ENGINE_VIEWS
from .common import (area_index, current_web, enrich_estimates, enrichable, facts_from_google, lead_cards, mark_auto_excluded, place_text,
                     run_filter, run_match)


@dataclass
class CaptureRequest:
    country: str
    profile: str
    area_ids: list[str]
    terms: list[str]
    requested_by: str
    max_places_per_search: int | None = None
    subdivide: bool = False
    import_rows: list[dict] = field(default_factory=list)     # IMPORT_LIST only
    import_file_id: str | None = None
    approve_stale_extract: bool = False                        # audited override of the block without an extract
    approve_cost_usd: float | None = None                      # Apify estimate approved with the request
    retry_of: str | None = None                                # a FAILED/CANCELLED capture: reuse its paid calls
    request_id: str | None = None                              # the biz_run_request row it comes from
    parent_run_id: str | None = None                           # the COMPLETE run it belongs to (steps/complete.py)


class RunFailed(Exception):
    pass


def _fail(ctx: RunContext, message: str):
    ctx.set_state("FAILED", message)
    raise RunFailed(message)


def _running_areas(store, exclude_run: str) -> dict[str, list[str]]:
    states = runs.in_progress(runs.current_states(store.select("pipeline_run")))
    first_own = min(store.select("pipeline_run", {"run_id": exclude_run}) or [{}], key=lambda r: r.get("inserted_at", 0))
    own = {exclude_run: json.loads(first_own.get("request_json") or "{}").get("parent_run_id")}
    out = {}
    for run_id, st in states.items():
        if run_id == exclude_run or st["run_type"] not in ("CAPTURE", "IMPORT_LIST", "COMPLETE"):
            continue
        first = min(store.select("pipeline_run", {"run_id": run_id}), key=lambda r: r["inserted_at"])
        req = json.loads(first.get("request_json") or "{}")
        if run_id == own.get(exclude_run) or req.get("parent_run_id") == exclude_run:
            continue                                         # its own COMPLETE run, or a COMPLETE run's capture
        out[run_id] = req.get("area_ids", [])
    return out


def start(store, run_type: str, req: CaptureRequest) -> tuple[RunContext, object]:
    """REQUESTED -> SNAPSHOT_FROZEN -> checks. Returns the context and the run's configuration."""
    ctx = RunContext(store, runs.new_id("run"), run_type, req.country, req.profile, req.requested_by,
                     capture_batch_id=runs.new_id("cb"),
                     launched_from=launch_source(store, req.request_id, req.parent_run_id))
    ctx.set_state("REQUESTED", request={k: v for k, v in req.__dict__.items() if k != "import_rows"})
    sync_human_decisions(ctx)
    ctx.freeze_snapshot()
    ctx.set_state("SNAPSHOT_FROZEN")
    cfg = ctx.config()
    pre = precheck(cfg, req.area_ids if run_type == "CAPTURE" else None,
                   req.terms if run_type == "CAPTURE" else None, needs_scoring=False)
    for w in pre.warnings:
        ctx.log.append(f"warning: {w}")
    if pre.blocking:
        _fail(ctx, "precheck: " + "; ".join(pre.blocking))
    missing = store.missing_views(ENGINE_VIEWS)
    if missing:
        _fail(ctx, f"the engine's views {', '.join(missing)} are not in the database: run `python leadgen.py dbt`")

    conflicts = runs.area_conflicts(req.area_ids, _running_areas(store, ctx.run_id), cfg.search_areas())
    if conflicts:
        c = conflicts[0]
        _fail(ctx, f"area {c.area_id} overlaps {c.other_area_id} of run {c.run_id}, still in progress")

    # Customer extract (definition v3.3 DT.5). An old one only warns (the client's flow, 17-12-2026: a capture launched
    # from Intelek never stops for it). With none at all there is no customer match: the run waits in NEEDS_APPROVAL
    # (DT.9.2) unless the approval comes with the request (--approve-stale-extract).
    ctx.needs_approval = []                                              # type: ignore[attr-defined]
    problem, warning = extract_check(store, cfg, req.country)
    if warning:
        ctx.log.append(f"warning: {warning}")
    if problem:
        if req.approve_stale_extract:
            store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT",
                                               "approved_by": req.requested_by, "comment": problem}])
            ctx.log.append(f"warning: {problem}; approved by {req.requested_by}: customer match skipped")
        else:
            ctx.needs_approval.append(f"{problem}: approve-extract {ctx.run_id}")
    return ctx, cfg


def extract_check(store, cfg, country: str) -> tuple[str | None, str | None]:
    """(problem, warning) of the country's customer extract: none at all needs an approval; one older than
    customer_extract_max_age_days only warns."""
    _, extracts = customer_index(store, country)
    age = extract_age_days(extracts, country, store.now())
    if age is None:
        return f"no customer extract for {country}", None
    max_age = cfg.param("customer_extract_max_age_days")
    if age > max_age:
        return None, (f"the customer list of {country} is {age:.0f} days old (> {max_age}): "
                      "some leads may already be customers")
    return None, None


def _hold(ctx: RunContext) -> dict:
    """NEEDS_APPROVAL (DT.9.2): nothing is spent until every approval is in biz_run_approval; then `resume`."""
    msg = "; ".join(ctx.needs_approval) + f"; then resume {ctx.run_id}"     # type: ignore[attr-defined]
    ctx.set_state("NEEDS_APPROVAL", msg)
    return {"run_id": ctx.run_id, "state": ctx.state, "needs_approval": msg}


def missing_approvals(ctx: RunContext, cfg) -> list[str]:
    """What a waiting capture still needs: the extract approval if there is still no extract, and
    a COST approval of at least the Apify estimate if it is above the threshold."""
    store = ctx.store
    approvals = store.select("biz_run_approval", {"run_id": ctx.run_id})
    out = []
    problem, _ = extract_check(store, cfg, ctx.country)
    if problem and not any(a["approval_type"] == "STALE_CUSTOMER_EXTRACT" for a in approvals):
        out.append(f"{problem}: approve-extract {ctx.run_id}")
    est = sum(float(r["amount_usd"]) for r in store.select("cost_ledger", {"run_id": ctx.run_id})
              if r["provider"] == "APIFY" and r["kind"] == "ESTIMATED")
    approved = max((float(a["approved_amount_usd"]) for a in approvals
                    if a["approval_type"] == "COST" and a.get("approved_amount_usd") is not None), default=None)
    if cost.needs_approval(est, float(cfg.param("cost_approval_threshold_usd")), approved):
        out.append(f"Apify estimate {est:.2f} USD is above the approval threshold: "
                   f"approve-cost {ctx.run_id} --amount {est:.2f}")
    return out


def resume_capture(store, capturer: apify.Capturer, run_id: str) -> tuple[RunContext, dict]:
    """A capture or import list waiting in NEEDS_APPROVAL goes on once its approvals are in."""
    ctx = resume_context(store, run_id)
    if ctx.state not in ("NEEDS_APPROVAL", "AWAITING_COST_APPROVAL"):
        return ctx, {"run_id": run_id, "state": ctx.state, "message": "nothing to resume"}
    cfg = ctx.config()
    missing = missing_approvals(ctx, cfg)
    if missing:
        return ctx, {"run_id": run_id, "state": ctx.state, "message": "; ".join(missing)}
    req = CaptureRequest(**ctx.request)                                  # type: ignore[attr-defined]
    if ctx.run_type == "IMPORT_LIST":
        req.import_rows = import_list_rows(store, req.import_file_id)
        return _import(ctx, cfg, req, capturer)
    max_places = int(req.max_places_per_search or cfg.param("default_max_places_per_search", 50))
    outlines = area_outlines(store, cfg, ctx.country, req.area_ids, req.subdivide)
    return _search(ctx, cfg, req, capturer, reusable_calls(store, req.retry_of), _queries(cfg, req), outlines,
                   max_places)


def _queries(cfg, req: CaptureRequest) -> list[tuple[str, dict, str]]:
    """(term, area, language): every selected term x selected area, with the terms in the area's
    language (a configured term in another language is not sent to that area; a free-text term is)."""
    areas = cfg.search_areas()
    configured = {}
    for t in cfg.search_terms():
        configured.setdefault(t["term"], set()).add(t["language"])
    out = []
    for a in req.area_ids:
        area = areas[a]
        langs = [x.strip() for x in (area.get("default_language") or "de").replace("/", ",").split(",") if x.strip()]
        for lang in langs:      # bilingual subregions (Brussels, Verviers): one query per language
            for term in req.terms:
                if term in configured and lang not in configured[term]:
                    continue
                out.append((term, area, lang))
    return out


def area_outlines(store, cfg, country: str, area_ids: list[str], with_children: bool) -> dict[str, dict]:
    """area_id -> the outline sent to Apify (simplified GeoJSON), from the official boundaries in
    reference_geo: the area's own boundary at its level, or else the union of its children's (a STATE is
    its districts). An outline already in actor_fields (BE/NL pilot) wins. Areas without one are left out."""
    areas = cfg.search_areas()
    tol = float(cfg.param("apify_outline_tolerance_deg", 0.001))
    geo = {lvl: {a.admin_code: a.polygons for a in area_index(store, country, lvl).areas}
           for lvl in ("SUBREGION", "MUNICIPALITY")}
    children: dict[str, list[str]] = {}
    for a in areas.values():
        if a.get("parent_area_id"):
            children.setdefault(a["parent_area_id"], []).append(a["area_id"])

    def polygons(area_id: str, depth: int = 0) -> list:
        a = areas[area_id]
        own = geo.get(a.get("level") or "", {}).get(a.get("admin_code"))
        if own or depth > 3:
            return own or []
        return [p for k in children.get(area_id, []) for p in polygons(k, depth + 1)]

    wanted, i = list(area_ids), 0
    while with_children and i < len(wanted):      # every area below the requested ones (--subdivide)
        wanted += [k for k in children.get(wanted[i], []) if k not in wanted]
        i += 1
    out = {}
    for area_id in dict.fromkeys(wanted):
        given = json.loads(areas[area_id].get("actor_fields") or "{}").get("customGeolocation")
        outline = given or outline_geojson(polygons(area_id), tol)
        if outline:
            out[area_id] = outline
    return out


def normalize_items(ctx: RunContext, cfg, items: list[tuple[str, dict]]) -> list[dict]:
    """(query_id, actor item) -> place_norm_out rows (one per place_id, last item wins)."""
    legal = cfg.legal_forms()
    builders = cfg.shared_domains("SITE_BUILDER")
    shared = cfg.shared_domains()
    sub_idx = area_index(ctx.store, ctx.country, "SUBREGION")
    mun_idx = area_index(ctx.store, ctx.country, "MUNICIPALITY")
    rows = {}
    for _qid, item in items:
        f = apify.item_fields(item)
        if not f["place_id"]:
            continue
        ae, a = name_keys(f["name"], legal)
        e164, kind = normalize_phone(f["phone_raw"], ctx.country)
        dom = registrable_domain(f["website"], builders)
        sub = sub_idx.locate(f["longitude"], f["latitude"])
        mun = mun_idx.locate(f["longitude"], f["latitude"])
        rows[f["place_id"]] = {
            "run_id": ctx.run_id, "place_id": f["place_id"], "country": ctx.country, "name": f["name"],
            "name_key_ae": ae, "name_key_a": a, "address": f["address"], "street": f["street"], "city": f["city"],
            "postal_code_raw": None if f["postal_code_raw"] is None else str(f["postal_code_raw"]),
            "postal_code": normalize_postal_code(f["postal_code_raw"], ctx.country),
            "phone_raw": f["phone_raw"], "phone_e164": e164, "phone_type": kind, "website": f["website"],
            "domain": None if dom in shared else dom, "latitude": f["latitude"], "longitude": f["longitude"],
            "subregion_code": sub.admin_code if sub else None, "municipality_code": mun.admin_code if mun else None,
            "main_category": f["main_category"], "categories": f["categories"],
            "owner_description": f["owner_description"],
            "reviews_count": int(f["reviews_count"]) if f["reviews_count"] is not None else None,
            "rating": float(f["rating"]) if f["rating"] is not None else None,
            "is_closed_permanently": int(f["is_closed_permanently"]),
            "is_closed_temporarily": int(f["is_closed_temporarily"]), "scraped_at": f["scraped_at"],
            **filter_texts(f["name"], f["owner_description"], f["categories"])}
    ctx.store.insert("place_norm_out", list(rows.values()))
    return list(rows.values())


def filter_texts(name, owner_description, categories) -> dict:
    """The normalized texts the filter (SQL, lgn_f_rule_evaluation) compares with the rules, which
    biz_cfg_* stores normalized the same way: title and owner description (normalize_text), categories
    (normalize_category, without empties or repeats)."""
    cats = [normalize_category(c) for c in (categories or []) if c]
    return {"name_norm": normalize_text(name), "owner_description_norm": normalize_text(owner_description),
            "categories_norm": list(dict.fromkeys(c for c in cats if c))}


def link_identities(ctx: RunContext, cfg, places: list[dict]) -> set[int]:
    """Assigns business_id to every new listing (DT.4.2). Returns the businesses of these listings."""
    store = ctx.store
    known = links(store)                         # all countries: a place_id is linked once, ever
    al = aliases(store)
    new = [p for p in places if p["place_id"] not in known]
    # current businesses of the country, rebuilt from their listings
    existing: dict[int, Business] = {}
    if new:
        for bid, v in business_views(store, ctx.country).items():
            existing[bid] = Business(bid, str(v.first_seen_at or ""), list(v.place_ids), set(v.phones),
                                     {v.master.get("name_key_ae") or ""},
                                     [(v.master["latitude"], v.master["longitude"])]
                                     if v.master.get("latitude") is not None else [])
    hashes = store.hash64([p["place_id"] for p in new])
    now = str(store.now())
    res = assign([Listing(p["place_id"], p["name_key_ae"], p["phone_e164"], p["latitude"], p["longitude"], now)
                  for p in new], list(existing.values()), dict(known), lambda pid: hashes[pid],
                 float(cfg.param("merge_name_similarity_min", 30)), float(cfg.param("merge_max_distance_m", 500)),
                 now)
    store.insert("business_link_out", [{"place_id": l["place_id"], "business_id": l["business_id"],
                                        "link_reason": l["link_reason"], "country": ctx.country, "run_id": ctx.run_id}
                                       for l in res.links])
    store.insert("business_identity_out",
                 [{"kind": "ALIAS", "business_id": a["old_id"], "other_business_id": a["surviving_id"],
                   "reason": a["reason"], "run_id": ctx.run_id} for a in res.aliases]
                 + [{"kind": "MERGE_SUSPECT", "business_id": s["business_id"], "other_business_id": None,
                     "place_id": s["place_id"], "reason": s["reason"], "run_id": ctx.run_id} for s in res.merge_suspects])
    known.update({l["place_id"]: l["business_id"] for l in res.links})
    al.update({a["old_id"]: a["surviving_id"] for a in res.aliases})
    return {resolve_alias(known[p["place_id"]], al) for p in places}


def evaluate_capture(ctx: RunContext, cfg, business_ids: set[int], source: str, area_ids: list[str],
                     terms: list[str], import_file_id: str | None = None) -> dict:
    """Filter, first customer match (Google data only), capture batch and enrichment estimate."""
    store = ctx.store
    views = business_views(store, ctx.country, business_ids)
    # the batch first: the filter (SQL) evaluates the businesses of the profile's capture batches
    store.insert("capture_batch", [{"capture_batch_id": ctx.capture_batch_id, "run_id": ctx.run_id,
                                    "country": ctx.country, "profile": ctx.profile, "source": source,
                                    "area_ids": area_ids, "terms": terms, "import_file_id": import_file_id,
                                    "snapshot_id": ctx.snapshot_id, "requested_by": ctx.requested_by,
                                    "launched_from": ctx.launched_from}])
    store.insert("capture_batch_lead", [{"capture_batch_id": ctx.capture_batch_id, "business_id": b,
                                         "country": ctx.country, "profile": ctx.profile, "run_id": ctx.run_id}
                                        for b in sorted(views)])
    decisions = run_filter(ctx, set(views))
    included = sorted(b for b, d in decisions.items() if d["decision"] == "INCLUDE")
    matches = run_match(ctx, cfg, [facts_from_google(views[b]) for b in included], "CAPTURE")
    to_enrich = [b for b in included if matches[b].outcome != "CUSTOMER"]
    mark_rows(ctx, to_enrich)
    mark_auto_excluded(store, ctx.country, ctx.profile)      # a lead found again may be excluded now
    batch_row(ctx, cfg, views, area_ids)
    mode = llm.choose_mode(cfg.param("llm_mode_default", "AUTO") or "AUTO", len(to_enrich),
                           int(cfg.param("llm_direct_max_requests", 50)))
    est = cost.enrich_estimate(cfg, len(to_enrich), mode)
    store.insert("cost_ledger", [{"run_id": ctx.run_id, "provider": "LLM", "kind": "ESTIMATED", "amount_usd": est,
                                  "detail": f"enrichment estimate for {len(to_enrich)} leads of {ctx.capture_batch_id}"}])
    summary = {"capture_batch_id": ctx.capture_batch_id, "found": len(views),
               "excluded_by_filter": len(views) - len(included),
               "excluded_as_customer": sum(1 for b in included if matches[b].outcome == "CUSTOMER"),
               "pending_enrichment": len(to_enrich), "enrichment_estimate_usd": est}
    _, warning = extract_check(store, cfg, ctx.country)
    return {"warning": warning, **summary} if warning else summary      # first in the run's message (lgn_v_run_summary)


def batch_row(ctx: RunContext, cfg, views: dict, area_ids: list[str]) -> None:
    """The batch's row in biz_capture_batch, with enrich = No: Sales Ops marks it Yes in Intelek for Enrich to analyse
    its leads, except the ones they exclude first (the client's, 16-12-2026). Without leads to enrich it says so from
    the start: Enriched if they were all analysed before, Nothing to enrich if it has none."""
    ok = set(enrichable(ctx.store, ctx.country, ctx.profile, set(views)))
    left = ok - set(current_web(ctx.store, ctx.country, ctx.profile, ok))             # found again: analysed already
    est = [enrich_estimates(cfg, views[b].master.get("website")) for b in left]
    known = all(None not in e.values() for e in est)
    areas = cfg.search_areas()
    # (region, subregion) of each area searched; a whole region has no subregion
    places = [(a.get("region_name"), a.get("area_name")) if a.get("level") == "SUBREGION" else (a.get("area_name"), None)
              for a in (areas[i] for i in area_ids if i in areas)]
    names = [place_text(ctx.country, r, s) if s else f"{ctx.country} - {r}" for r, s in places]

    def joined(values) -> str | None:
        return "; ".join(dict.fromkeys(v for v in values if v)) or None
    batch = ctx.store.select("capture_batch", {"capture_batch_id": ctx.capture_batch_id})[0]
    ctx.store.insert("biz_capture_batch", [{
        "capture_batch_id": ctx.capture_batch_id, "country_region_subregion": joined(names),
        "country": ctx.country, "region": joined(r for r, _ in places), "subregion": joined(s for _, s in places),
        "profile": ctx.profile, "captured_at": batch["captured_at"].replace(microsecond=0),
        "leads_to_enrich": len(left),
        "estimated_cost_usd": round(sum(e["estimated_cost_usd"] for e in est), 2) if known else None,
        "estimated_seconds": sum(int(e["estimated_seconds"]) for e in est) if known else None,
        "enrich": "No" if left else "Enriched" if ok else "Nothing to enrich", "requested_by": ctx.requested_by,
        "launched_from": ctx.launched_from}])


def mark_rows(ctx: RunContext, business_ids: list[int]) -> None:
    """One Pending row in biz_lead_validation per lead to enrich, so Sales Ops excludes the ones it does not want
    before the batch is enriched (the client's, 15-12-2026). A lead that has a row already (found again in a
    later batch) keeps it: its decision stays, and it is not listed twice."""
    current = current_validations(ctx.store, ctx.country, ctx.profile)
    ids = [b for b in business_ids if b not in current]
    cards = lead_cards(ctx.store, ctx.country, ctx.profile, ids, ctx.config())
    batch = ctx.store.select("capture_batch", {"capture_batch_id": ctx.capture_batch_id})
    captured_at = batch[0]["captured_at"].replace(microsecond=0) if batch else None   # to the second (ddl)
    ctx.store.insert("biz_lead_validation", [{
        "business_id": b, **cards[b], "profile": ctx.profile, "country": ctx.country, "run_id": ctx.run_id,
        "capture_batch_id": ctx.capture_batch_id, "captured_at": captured_at, "decision": "Pending",
        "reviewed_by": ctx.requested_by} for b in ids])


def check_capture_cost(ctx: RunContext, cfg, req: CaptureRequest, n_queries: int, max_places: int) -> float:
    """Apify estimate before any call (DT.9.5): every query returns its cap. Above
    cost_approval_threshold_usd the run needs an approval of at least the estimate: given with the request
    (--approve-cost), or afterwards while it waits in NEEDS_APPROVAL. Subdividing adds queries on top:
    those stay under the run's spending cap (apify_max_total_charge_usd)."""
    est = cost.capture_cost(n_queries, max_places, cost.Prices.from_config(cfg))
    ctx.store.insert("cost_ledger", [{"run_id": ctx.run_id, "provider": "APIFY", "kind": "ESTIMATED", "amount_usd": est,
                                      "detail": f"{n_queries} queries x {max_places} places"}])
    if cost.needs_approval(est, float(cfg.param("cost_approval_threshold_usd")), req.approve_cost_usd):
        ctx.needs_approval.append(f"Apify estimate {est:.2f} USD for {n_queries} queries is above the approval "
                                  f"threshold: approve-cost {ctx.run_id} --amount {est:.2f}")
    if req.approve_cost_usd is not None:
        ctx.store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "COST",
                                               "approved_amount_usd": req.approve_cost_usd,
                                               "approved_by": req.requested_by, "comment": "Apify capture"}])
    return est


def reusable_calls(store, run_id: str | None) -> dict[tuple, apify.ActorRun]:
    """The actor calls a FAILED or CANCELLED capture already paid for, by (term, area, language, pass), with
    their items from gmaps_place: a retry reads them instead of calling Apify again."""
    if not run_id:
        return {}
    cur = runs.current_states(store.select("pipeline_run", {"run_id": run_id})).get(run_id)
    if cur is None or cur["run_type"] != "CAPTURE" or cur["state"] not in ("FAILED", "CANCELLED"):
        raise ValueError(f"only a FAILED or CANCELLED capture can be retried; {run_id} is "
                         f"{cur['run_type'] + ' ' + cur['state'] if cur else 'not found'}")
    items: dict[str, list[dict]] = {}
    for r in store.select("gmaps_place", {"run_id": run_id}):
        items.setdefault(r["query_id"], []).append(json.loads(r["item_json"]))
    return {(q["term"], q["area_id"], q["language"], int(q["pass_no"])):
            apify.ActorRun(q["apify_run_id"], q["status"], items.get(q["query_id"], []), 0.0, q["started_at"],
                           q["finished_at"])
            for q in store.select("search_query_log", {"run_id": run_id})}


def run_capture(store, capturer: apify.Capturer, req: CaptureRequest) -> tuple[RunContext, dict]:
    reuse = reusable_calls(store, req.retry_of)
    ctx, cfg = start(store, "CAPTURE", req)
    max_places = int(req.max_places_per_search or cfg.param("default_max_places_per_search", 50))
    queries = _queries(cfg, req)
    outlines = area_outlines(store, cfg, ctx.country, req.area_ids, req.subdivide)
    missing = [a for a in dict.fromkeys(req.area_ids) if a not in outlines]
    if missing:      # by name alone Apify returns nothing: stop before spending
        _fail(ctx, f"no boundary for areas {', '.join(missing)}: load them with load-geo "
                   f"(the search is sent as the area's outline)")
    new_calls = [q for q in queries if (q[0], q[1]["area_id"], q[2], 1) not in reuse]   # a retry pays the rest only
    check_capture_cost(ctx, cfg, req, len(new_calls), max_places)
    if ctx.needs_approval:                                               # type: ignore[attr-defined]
        return ctx, _hold(ctx)
    return _search(ctx, cfg, req, capturer, reuse, queries, outlines, max_places)


def _search(ctx: RunContext, cfg, req: CaptureRequest, capturer: apify.Capturer, reuse: dict, queries: list,
            outlines: dict, max_places: int) -> tuple[RunContext, dict]:
    store = ctx.store
    ctx.set_state("RUNNING")
    try:
        cap_usd = float(cfg.param("apify_max_total_charge_usd"))
        sweep_passes = int(cfg.param("sweep_max_passes", 3))
        sweep_min_new = float(cfg.param("sweep_min_new_ratio", 0.05))
        children: dict[str, list[dict]] = {}
        for a in cfg.search_areas().values():
            if a.get("parent_area_id"):
                children.setdefault(a["parent_area_id"], []).append(a)
        seen_before = set(r["place_id"] for r in store.select("place_norm_out", {"country": ctx.country},
                                                              columns=["place_id"]))
        items, seen_run, spent = [], set(), 0.0
        queue = [(t, a, lang, 1) for t, a, lang in queries]
        while queue:
            term, area, lang, pass_no = queue.pop(0)
            if spent >= cap_usd:
                ctx.log.append("warning: Apify spending cap reached; remaining queries skipped")
                break
            qid = runs.new_id("q")
            fields = json.loads(area.get("actor_fields") or "{}")
            if area["area_id"] in outlines:
                fields["customGeolocation"] = outlines[area["area_id"]]
            elif not fields.get("customGeolocation"):       # a child queued by --subdivide without a boundary
                ctx.log.append(f"warning: no boundary for {area['area_id']}; skipped")
                continue
            actor_in = apify.actor_input(term, fields, lang, max_places)
            per_query_cap = max(0.5, (cap_usd - spent) / max(1, len(queue) + 1))
            result = reuse.pop((term, area["area_id"], lang, pass_no), None)     # paid by the failed run: cost 0
            if result is None:
                result = capturer.run(actor_in, per_query_cap)
            spent += result.cost_usd or 0.0
            store.insert("gmaps_place", [{"run_id": ctx.run_id, "apify_run_id": result.apify_run_id, "query_id": qid,
                                          "place_id": it.get("placeId"), "item_json": apify.dumps(it)}
                                         for it in result.items])
            ids = {it.get("placeId") for it in result.items if it.get("placeId")}
            n_new = len(ids - seen_before - seen_run)
            seen_run |= ids
            items += [(qid, it) for it in result.items]
            saturated = apify.is_saturated(len(result.items), max_places)
            kids = children.get(area["area_id"], [])
            at_leaf = saturated and not kids
            if saturated and req.subdivide:
                if kids:
                    queue += [(term, k, lang, 1) for k in kids]
                elif pass_no < sweep_passes and len(ids) and n_new / len(ids) >= sweep_min_new:
                    queue.append((term, area, lang, pass_no + 1))
            if at_leaf:
                ctx.log.append(f"warning: '{term}' saturated at leaf area {area['area_id']}")
            store.insert("search_query_log", [{
                "run_id": ctx.run_id, "query_id": qid, "capture_batch_id": ctx.capture_batch_id,
                "country": ctx.country,
                "profile": ctx.profile, "term": term, "area_id": area["area_id"], "language": lang,
                "max_places": max_places, "pass_no": pass_no, "n_results": len(result.items), "n_new": n_new,
                "is_saturated": int(saturated), "is_saturated_at_leaf": int(at_leaf),
                **actor_call(result, capturer, actor_in)}])
        store.insert("cost_ledger", [{"run_id": ctx.run_id, "provider": "APIFY", "kind": "ACTUAL", "amount_usd": spent,
                                      "detail": f"{len(items)} items"}])
        places = normalize_items(ctx, cfg, items)
        bids = link_identities(ctx, cfg, places)
        summary = evaluate_capture(ctx, cfg, bids, "SEARCH", req.area_ids, req.terms)
    except RunFailed:
        raise
    except BaseException as e:                # any error, Ctrl-C too, ends the run in FAILED with its reason
        ctx.set_state("FAILED", f"{type(e).__name__}: {e}; `capture-areas --retry {ctx.run_id}` reuses what was paid")
        raise
    ctx.set_state("CLOSED", json.dumps(summary))
    return ctx, summary


def actor_call(result, capturer, actor_in: dict) -> dict:
    """The actor call's columns of search_query_log: the complete input sent, its cost and status."""
    return {"apify_run_id": result.apify_run_id, "actor_build": capturer.build, "input_json": apify.dumps(actor_in),
            "status": result.status, "cost_usd": result.cost_usd, "started_at": result.started_at,
            "finished_at": result.finished_at}


# --------------------------------------------------------------------------- IMPORT_LIST
def title_variants(title: str | None) -> list[str]:
    """The Google title and, if it has one, the part before a " - " or " | " slogan: listings like
    "Pool Partner Graz - Pools & Poolzubehör" are "Pool Partner Graz" in a list."""
    t = title or ""
    head = re.split(r"\s+[-|–]\s+", t, maxsplit=1)[0].strip()
    return [t, head] if head and head != t else [t]


def pick_import_match(row: dict, items: list[dict], min_similarity: float, country: str,
                      legal_forms=()) -> tuple[str, dict | None]:
    """('MATCHED', item) | ('UNMATCHED', None) | ('AMBIGUOUS', None)."""
    want_ae, _ = name_keys(row.get("name"), legal_forms)
    want_phone, _ = normalize_phone(row.get("phone"), country)
    want_dom = registrable_domain(row.get("website"))
    scored = []
    for it in items:
        f = apify.item_fields(it)
        sim = max(token_sort_ratio(want_ae, name_keys(n, legal_forms)[0]) for n in title_variants(f["name"]))
        hard = (want_phone and normalize_phone(f["phone_raw"], country)[0] == want_phone) or (
            want_dom and registrable_domain(f["website"]) == want_dom)
        if hard or sim >= min_similarity:
            scored.append((1 if hard else 0, sim, it))
    if not scored:
        return "UNMATCHED", None
    scored.sort(key=lambda x: (-x[0], -x[1]))
    if len(scored) > 1 and scored[0][:2] == scored[1][:2]:
        return "AMBIGUOUS", None
    return "MATCHED", scored[0][2]


def run_import_list(store, capturer: apify.Capturer, req: CaptureRequest) -> tuple[RunContext, dict]:
    ctx, cfg = start(store, "IMPORT_LIST", req)
    check_capture_cost(ctx, cfg, req, len(req.import_rows), 3)        # one query per row, 3 results each
    if ctx.needs_approval:                                               # type: ignore[attr-defined]
        return ctx, _hold(ctx)
    return _import(ctx, cfg, req, capturer)


def import_list_rows(store, file_id: str | None) -> list[dict]:
    """The rows of a loaded import list, as load_import_list returned them (to resume a waiting run)."""
    from ..loaders import import_rows
    raw = sorted(store.select("upload_row", {"file_id": file_id}), key=lambda r: int(r["source_row_id"]))
    return import_rows([json.loads(r["row_json"]) for r in raw])


def _import(ctx: RunContext, cfg, req: CaptureRequest, capturer: apify.Capturer) -> tuple[RunContext, dict]:
    store = ctx.store
    ctx.set_state("RUNNING")
    try:
        min_sim = float(cfg.param("import_match_min_similarity", 85))
        legal = cfg.legal_forms()
        items, outcomes = [], {"MATCHED": 0, "UNMATCHED": [], "AMBIGUOUS": []}
        for row in req.import_rows:
            actor_in = apify.actor_input(row["name"], {}, cfg.param("apify_language", "de") or "de", 3,
                                         location_query=apify.import_location(row.get("city"), req.country))
            res = capturer.run(actor_in, float(cfg.param("apify_max_total_charge_usd")) / max(1, len(req.import_rows)))
            qid = runs.new_id("q")
            store.insert("search_query_log", [{
                "run_id": ctx.run_id, "query_id": qid, "capture_batch_id": ctx.capture_batch_id, "country": ctx.country,
                "profile": ctx.profile, "term": row["name"], "area_id": "", "language": actor_in.get("language") or "",
                "max_places": 3, "pass_no": 1, "n_results": len(res.items), "n_new": 0, "is_saturated": 0,
                "is_saturated_at_leaf": 0, **actor_call(res, capturer, actor_in)}])
            store.insert("gmaps_place", [{"run_id": ctx.run_id, "apify_run_id": res.apify_run_id, "query_id": qid,
                                          "place_id": it.get("placeId"), "item_json": apify.dumps(it)} for it in res.items])
            status, item = pick_import_match(row, res.items, min_sim, req.country, legal)
            if status == "MATCHED":
                outcomes["MATCHED"] += 1
                items.append((qid, item))
            else:
                outcomes[status].append(row.get("name"))
        places = normalize_items(ctx, cfg, items)
        bids = link_identities(ctx, cfg, places)
        summary = evaluate_capture(ctx, cfg, bids, "IMPORT", [], [], req.import_file_id)
        summary.update({"import_matched": outcomes["MATCHED"], "import_unmatched": outcomes["UNMATCHED"],
                        "import_ambiguous": outcomes["AMBIGUOUS"]})
    except RunFailed:
        raise
    except BaseException as e:                # Ctrl-C too: the run must not stay RUNNING
        ctx.set_state("FAILED", f"{type(e).__name__}: {e}")
        raise
    ctx.set_state("CLOSED", json.dumps(summary))
    return ctx, summary
