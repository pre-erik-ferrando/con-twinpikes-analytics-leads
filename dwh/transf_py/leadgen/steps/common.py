"""What the run types share: geography, filter and customer match of a set of businesses. The filter and
the score are computed in SQL (dbt views lgn_f_rule_evaluation and lgn_f2_score) and read through the
store (filter_decisions, lead_scores)."""
from __future__ import annotations

import re

from .. import ddl
from ..config import Config, latest_by_key, scoped
from ..domain import ENGINE_EXCLUDED, EXCLUDED_IN
from ..geo import AdminArea, AreaIndex, polygons_from_geojson
from ..matching import CustomerIndex, LeadFacts, MatchConfig, MatchResult, match, resolve_priority
from ..normalize import email_domain, name_keys, normalize_postal_code, normalize_text, registrable_domain
from ..identity import resolve_alias
from ..state import BusinessView, RunContext, aliases, business_views, current_validations, customer_index, is_suppressed, latest, \
    permanent_exclusions, suppressed


# --------------------------------------------------------------------------- geography
def area_index(store, country: str, level: str) -> AreaIndex:
    rows = store.select("reference_geo", {"country": country, "admin_level": level})
    latest_rows = latest([{**r, "inserted_at": r.get("loaded_at")} for r in rows], ("admin_code",))
    areas = []
    for r in latest_rows.values():
        try:
            polys = polygons_from_geojson(r["geometry_json"])
        except (ValueError, TypeError, KeyError):
            continue
        areas.append(AdminArea(country, level, r["admin_code"], r.get("admin_name") or "", r.get("parent_code"), polys))
    return AreaIndex(areas)


def subregion_languages(cfg: Config) -> dict[str, str]:
    """subregion admin_code -> its first default language (Google category names arrive in it)."""
    out = {}
    for a in cfg.search_areas().values():
        if a.get("level") == "SUBREGION" and a.get("default_language"):
            out[a["admin_code"]] = a["default_language"].replace("/", ",").split(",")[0].strip()
    return out


# --------------------------------------------------------------------------- filter
def run_filter(ctx: RunContext, business_ids: set[int]) -> dict[int, dict]:
    """The relevance filter (DT.4.4) of these businesses for the run's profile, computed in SQL by the dbt
    view lgn_f_rule_evaluation with the current configuration. The businesses must already be in a capture
    batch of the profile (capture_batch_lead): that is what the view evaluates."""
    return latest_filter(ctx.store, ctx.country, ctx.profile, business_ids)


def latest_filter(store, country: str, profile: str | None, business_ids: set[int] | None = None) -> dict[int, dict]:
    """business_id -> the current filter decision (lgn_f_rule_evaluation) for the profile."""
    return {b: r for (b, _p), r in store.filter_decisions(country, profile, business_ids).items()}


# --------------------------------------------------------------------------- customer match
_PC_CITY = re.compile(r"\b(?:[A-Z]{1,2}-)?(\d{4,5}|\d{4}\s?[A-Z]{2})\s+([^\d,]+)")


def postal_city_from_address(address: str | None, country: str) -> tuple[str | None, str | None]:
    """Postal code and city out of a written address (the legal_address the website publishes)."""
    if not address:
        return None, None
    m = None
    for m in _PC_CITY.finditer(address):
        pass
    if not m:
        return None, None
    return normalize_postal_code(m.group(1), country), normalize_text(m.group(2)) or None


def facts_from_google(v: BusinessView) -> LeadFacts:
    m = v.master
    return LeadFacts(v.business_id, v.country, m.get("name_key_ae") or "", m.get("name_key_a") or "",
                     m.get("postal_code"), normalize_text(m.get("city")) or None, set(v.phones), set(v.domains),
                     latitude=m.get("latitude"), longitude=m.get("longitude"))


def facts_with_web(v: BusinessView, wv: dict, legal_forms: list[str]) -> LeadFacts:
    """Second pass (DT.5.4): Google data plus what the website gave (VAT, register, phone and email
    domain published, legal name and legal address)."""
    f = facts_from_google(v)
    if wv.get("vat_id"):
        f.vat_ids.add(wv["vat_id"])
    if wv.get("register_id"):
        f.register_ids.add(wv["register_id"])
    if wv.get("phone_e164"):
        f.phones.add(wv["phone_e164"])
    if email_domain(wv.get("email")):
        f.domains.add(email_domain(wv["email"]))
    if wv.get("final_domain"):
        f.domains.add(wv["final_domain"])
    if wv.get("legal_name"):
        ae, a = name_keys(wv["legal_name"], legal_forms)
        f.name_key_ae, f.name_key_a = ae or f.name_key_ae, a or f.name_key_a
    pc, city = postal_city_from_address(wv.get("legal_address"), v.country)
    f.postal_code, f.city_norm = pc or f.postal_code, city or f.city_norm
    return f


def match_row(ctx: RunContext, res: MatchResult, match_pass: str, extract_ids: str | None) -> dict:
    c = res.customer
    return {"run_id": ctx.run_id, "business_id": res.business_id, "country": ctx.country, "profile": ctx.profile,
            "match_pass": match_pass, "origin": "AUTO", "outcome": res.outcome,
            "signal": res.signal, "subsidiary_code": c.subsidiary_code if c else None,
            "customer_code": c.customer_code if c else None, "customer_name": c.customer_name if c else None,
            "similarity": res.similarity, "verdict": res.verdict, "candidates_json": res.candidates_json(),
            "n_candidates_dropped": res.n_candidates_dropped, "reason_text": res.reason_text,
            "extract_id": extract_ids}


def run_match(ctx: RunContext, cfg: Config, facts: list[LeadFacts], match_pass: str,
              index: CustomerIndex | None = None, extracts: dict | None = None) -> dict[int, MatchResult]:
    if index is None and extracts is None:
        index, extracts = customer_index(ctx.store, ctx.country)
    mc = MatchConfig.from_config(cfg)
    ext = ",".join(sorted(e["extract_id"] for e in (extracts or {}).values())) or None
    out = {f.business_id: match(f, index, mc) for f in facts}
    ctx.store.insert("customer_match_out", [match_row(ctx, r, match_pass, ext) for r in out.values()])
    return out


def deciding_matches(store, country: str, business_ids: set[int] | None = None) -> dict[int, dict]:
    """business_id -> the match row that decides (human/Salesforce > hard > model > soft), taken among the
    LATEST automatic pass, the LATEST Sales Ops correction (none if it is RETRACTED: Sales Ops reopened the
    lead) and every Salesforce correction."""
    al = aliases(store)
    by: dict[int, dict[int, list[dict]]] = {}           # surviving business -> its own id or absorbed -> rows
    for r in store.select("customer_match_out", {"country": country}):
        bid = resolve_alias(r["business_id"], al)
        if business_ids is None or bid in business_ids:
            by.setdefault(bid, {}).setdefault(r["business_id"], []).append({**r, "business_id": bid})
    out = {}
    for bid, per_id in by.items():
        pool = []
        for rs in per_id.values():                       # the latest pass and correction of each id
            pool += [r for r in rs if r["origin"] == "SALESFORCE"]
            human = [r for r in rs if r["origin"] == "HUMAN"]
            last_human = max(human, key=lambda r: r["inserted_at"]) if human else None
            if last_human and last_human["outcome"] != "RETRACTED":
                pool.append(last_human)
            auto = [r for r in rs if r["origin"] == "AUTO"]
            pool += [max(auto, key=lambda r: r["inserted_at"])] if auto else []
        out[bid] = resolve_priority(pool)
    return out


def is_customer(row: dict | None) -> bool:
    return bool(row) and row["outcome"] == "CUSTOMER"


def current_web(store, country: str, profile: str | None, business_ids: set[int] | None = None) -> dict[int, dict]:
    """business_id -> its latest website analysis, under the surviving business (lgn_d_enrichment)."""
    al = aliases(store)
    rows = [{**r, "business_id": resolve_alias(r["business_id"], al)}
            for r in store.select("web_validation_out", {"country": country}) if r.get("profile") == profile]
    rows = [r for r in rows if business_ids is None or r["business_id"] in business_ids]
    return {k[0]: v for k, v in latest(rows, ("business_id",), by="enriched_at").items()}


def enrich_estimates(cfg, website: str | None) -> dict:
    """Estimated cost and time of enriching one lead (DF: Sales Ops sees both before launching): the averages of past
    runs, in biz_cfg_run_parameter; 0 without a website of its own (nothing to download, no model call unless it has
    customer candidates). None if the parameter is missing: never a value of the code."""
    builders = cfg.shared_domains("SITE_BUILDER")
    domain = registrable_domain(website, builders)
    if not domain or domain in cfg.shared_domains() - builders:
        return {"estimated_cost_usd": 0.0, "estimated_seconds": 0}
    return {"estimated_cost_usd": cfg.param("enrich_cost_per_lead_usd"),
            "estimated_seconds": cfg.param("enrich_seconds_per_lead")}


def place_text(country: str, region: str | None, subregion: str | None) -> str | None:
    """"AT - Salzburg - Hallein", as lgn_v_run_lead; None without a region or subregion."""
    return f"{country} - {region} - {subregion}" if region and subregion else None


def lead_cards(store, country: str, profile: str | None, business_ids, cfg=None) -> dict[int, dict]:
    """business_id -> name, phone, website, region, subregion (and the three places in one), enriched_at and score as lgn_v_lead shows them, the enrich mark and the
    estimated cost and time of enriching it
    (master listing; the website's phone before Google's), copied into each biz_lead_validation row so Sales Ops sees whom
    it decides on (the client's, 15-12-2026)."""
    ids = set(business_ids)
    if not ids:
        return {}
    views = business_views(store, country, ids)
    web = current_web(store, country, profile, ids)
    # a run passes its own configuration (its estimates then add up to the batch's); otherwise the live one
    cfg = cfg or RunContext(store, "", "", country, profile or "", "").config()
    areas = {a["admin_code"]: a for a in cfg.search_areas().values() if a.get("level") == "SUBREGION"}
    facts = store.lead_facts(country, profile, set(web))
    out = {}
    for b in ids:
        m = views[b].master if b in views else {}
        area = areas.get(m.get("subregion_code")) or {}
        out[b] = {"name": m.get("name"), "phone": web.get(b, {}).get("phone_e164") or m.get("phone_e164"),
                  "website": m.get("website"), "region": area.get("region_name"), "subregion": area.get("area_name"),
                  "country_region_subregion": place_text(country, area.get("region_name"), area.get("area_name")),
                  "enriched_at": facts.get(b, {}).get("enriched_at"), "score": facts.get(b, {}).get("score"),
                  "enrich": "Enriched" if b in facts else "No",    # a new row of an analysed lead says so
                  **enrich_estimates(cfg, m.get("website"))}
    return out


def capture_batch_leads(store, capture_batch_id: str) -> set[int]:
    return {r["business_id"] for r in store.select("capture_batch_lead", {"capture_batch_id": capture_batch_id})}


def enrichable(store, country: str, profile: str | None, leads: set[int]) -> list[int]:
    """Of these leads, the ones an enrichment takes: included by the filter, not a customer after the first match, not
    excluded by Sales Ops (or Salesforce) nor suppressed. Analysed already or not."""
    included = {b for b, r in latest_filter(store, country, profile, leads).items() if r["decision"] == "INCLUDE"}
    matches = deciding_matches(store, country, included)
    excl = permanent_exclusions(store, country, profile)
    sup = suppressed(store)
    views = business_views(store, country, included)
    return sorted(b for b in included if not is_customer(matches.get(b)) and b not in excl
                  and b in views and not is_suppressed(views[b], sup))


AUTO_EXCLUSION_MAP = "AUTO_EXCLUSION_REASON"     # biz_cfg_value_map: "stage.rule" or "stage" -> a few words


def exclusion_phase(gate: str, match: dict | None) -> str:
    """The phase a gate belongs to (domain.EXCLUDED_IN; ours, 24-12-2026), by the gate, not by a date: the filter is
    capture's (it is live, also after a rule changes) except PREVIOUSLY_EXCLUDED, decided in validation (Sales Ops' Rejected in
    another profile, a discard in Salesforce); a customer match, the pass that found it (CAPTURE, also REPROCESS_RULES;
    ENRICH; REMATCH and Sales Ops' or Salesforce's MANUAL are validation's); a NOT_VALID website, enrichment's; a discard
    in Salesforce, validation's. Same rule as lgn_v_lead.des_status."""
    if gate == "CUSTOMER_MATCH":
        return {"CAPTURE": "CAPTURE", "ENRICH": "ENRICH"}.get((match or {}).get("match_pass"), "VALIDATION")
    return {"NOT_VALID": "ENRICH", "SALESFORCE_EXCLUSION": "VALIDATION",
            "PREVIOUSLY_EXCLUDED": "VALIDATION"}.get(gate, "CAPTURE")


def engine_exclusions(store, country: str, profile: str | None, leads: set[int]) -> dict[int, tuple[str, str]]:
    """Of these leads, the ones the engine excludes, as lgn_v_lead's Excluded in …: business_id -> (the gate that
    excluded it, its status). The gate is the first in lgn_v_lead_discarded's order: the filter ("TITLE_RULE.KA_CHAIN"),
    the customer match, a NOT_VALID website or a discard in Salesforce."""
    matches = deciding_matches(store, country, leads)
    web = current_web(store, country, profile, leads)
    flt = {b: r for b, r in latest_filter(store, country, profile, leads).items() if r["decision"] == "EXCLUDE"}
    sf = {b for b, why in permanent_exclusions(store, country, profile).items() if why.startswith("SALESFORCE:")}
    out = {}
    for b in leads:
        if b in flt:
            gate = f"{flt[b]['stage']}.{flt[b].get('rule') or ''}"
        elif is_customer(matches.get(b)):
            gate = "CUSTOMER_MATCH"
        elif web.get(b, {}).get("validation") == "NOT_VALID":
            gate = "NOT_VALID"
        elif b in sf:
            gate = "SALESFORCE_EXCLUSION"
        else:
            continue
        out[b] = (gate, EXCLUDED_IN[exclusion_phase(gate.split(".")[0], matches.get(b))])
    return out


def engine_excluded(store, country: str, profile: str | None, leads: set[int]) -> set[int]:
    """Of these leads, the ones the engine excludes (engine_exclusions)."""
    return set(engine_exclusions(store, country, profile, leads))


def auto_exclusion_reason(words: dict[str, str], gate: str) -> str:
    """A gate in a few words (biz_cfg_value_map AUTO_EXCLUSION_REASON): by "stage.rule", else by stage, else the gate."""
    return words.get(gate) or words.get(gate.split(".")[0]) or gate.rstrip(".")


def mark_auto_excluded(store, country: str, profile: str) -> None:
    """decision = Excluded in capture / enrichment / validation (engine_exclusions) on the Pending leads the engine
    excludes, with why in exclusion_reason (the client's, 18-12-2026), and Pending again, without a reason, on those it
    no longer does (the client's, 17-12-2026). Never touches what Sales Ops decided (Approved, Rejected)."""
    vals = {b: v for b, v in current_validations(store, country, profile).items()
            if v["decision"] == "Pending" or v["decision"] in ENGINE_EXCLUDED}
    out = engine_exclusions(store, country, profile, set(vals)) if vals else {}
    t = ddl.CONFIG_TABLES["biz_cfg_value_map"]
    words = {r["source_value"]: r["target_value"] for r in
             scoped(latest_by_key(store.select("biz_cfg_value_map", {"map_name": AUTO_EXCLUSION_MAP}), t.key), t.key, country)}
    changes: dict[tuple[str, str | None], list[int]] = {}
    for b, v in vals.items():
        if b not in out and v["decision"] == "Pending":
            continue                                    # still Pending: whatever Sales Ops wrote stays
        want = (out[b][1], auto_exclusion_reason(words, out[b][0])) if b in out else ("Pending", None)
        if (v["decision"], v.get("exclusion_reason")) != want:
            changes.setdefault(want, []).append(v["row"])
    for (decision, reason), rows in changes.items():
        store.update("biz_lead_validation", sorted(rows), {"decision": decision, "exclusion_reason": reason})


def batch_leads(store, country: str, profile: str | None, only_marked: bool = False) -> dict[int, tuple[dict, set[int]]]:
    """pk_row -> (row of biz_capture_batch, its leads), for the batches of country and profile not Enriched yet or, with
    only_marked, those Sales Ops marked enrich = Yes. An absorbed business counts as the one that stays."""
    al = aliases(store)
    rows = [r for r in store.select("biz_capture_batch", {"country": country, "profile": profile})
            if r["enrich"] == "Yes" or (not only_marked and r["enrich"] != "Enriched")]
    leads: dict[str, set[int]] = {}
    if rows:
        for r in store.select("capture_batch_lead", {"capture_batch_id": sorted({r["capture_batch_id"] for r in rows})}):
            leads.setdefault(r["capture_batch_id"], set()).add(resolve_alias(r["business_id"], al))
    return {r["row"]: (r, leads.get(r["capture_batch_id"], set())) for r in rows}
