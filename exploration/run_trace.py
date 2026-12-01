"""Every intermediate step of a real run, read back from ClickHouse: given a capture batch, its capture and
enrichment runs, table by table, plus one section per business. Read-only, free.

    python exploration/run_trace.py cb_66cb495f9b90

Output in traces/<capture_batch_id>/ (gitignored: it holds leads and customer names):
    01_capture/<table>.csv   search log (with each Apify call), the items, normalised places, identity, filter (current), 1st match
    02_enrich/<table>.csv    crawls, pages (text size, no HTML), model requests and answers, 2nd match, and
                             the score (lgn_f_score: frozen at export or live; lgn_f2_score_component)
    trace.md, trace_es.md    the inputs, a summary (funnel, cost, client share, new per term), then one section per business: Google -> filter -> Fluidra client? (Google info)
                             -> crawling -> Fluidra client? (crawling) -> model -> score
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dwh" / "transf_py"))

from leadgen.state import business_views  # noqa: E402
from leadgen.store import ClickHouseStore  # noqa: E402

MAX_CELL = 20000


def load_env() -> None:
    f = ROOT / ".env"
    if not f.is_file():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        v = "" if v.startswith("#") else v.split(" #", 1)[0].strip().strip("\"'")
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v)


def cell(v):
    if isinstance(v, (list, tuple, dict)):
        v = json.dumps(v, ensure_ascii=False, default=str)
    s = "" if v is None else str(v)
    return s if len(s) <= MAX_CELL else s[:MAX_CELL] + f"… [{len(s)} chars]"


def save(folder: Path, table: str, rows: list[dict], drop=()) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    cols = [c for c in (rows[0] if rows else {}) if c not in drop]
    with (folder / f"{table}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows({c: cell(r.get(c)) for c in cols} for r in rows)
    return len(rows)


def latest(rows: list[dict], key: str) -> dict:
    out = {}
    for r in sorted(rows, key=lambda r: str(r.get("inserted_at") or r.get("loaded_at") or "")):
        out[r[key]] = r
    return out


# every fixed text of trace.md (en) and trace_es.md (es); data and the model's own texts are written as stored
T = {
    "en": {
        "title": "Run trace", "runs": "Capture {cap}; enrichment {enr}.", "none": "none",
        "inputs": "Inputs", "summary": "Summary",
        "params": {"country": "country", "profile": "profile", "area_ids": "area_ids", "terms": "terms",
                   "language": "language", "max_places_per_search": "max_places_per_search",
                   "config_snapshot": "config_snapshot"},
        "funnel": "**Funnel**: {items} Google results → {places} places → {bids} businesses → {passed} pass the "
                  "filter → {clients} Fluidra clients → {leads} leads ({valid} VALID, {review} REVIEW){nv}",
        "not_valid": "; {n} NOT_VALID", "ratings": "**Ratings**", "cost": "**Cost**",
        "per_valid": "; {v} per VALID lead", "money": lambda x: f"${x:.2f}", "pct": lambda x: f"{x:.0%}",
        "share": "**Already Fluidra's**: {share} of the pool businesses found (clients / clients + VALID leads)",
        "terms": "**Terms** (in run order, new = not found by an earlier term)", "term": "{t} {new} new of {res}", "term1": "{t} 1 new of {res}",
        "excluded": "excluded by the filter", "client_g": "Fluidra client (Google info)",
        "client_w": "Fluidra client (crawling)", "not_scored": "not scored",
        "listings": " ({n} listings, master shown)", "district": "district", "reviews": ("review", "reviews"),
        "filter": "**Filter** (current configuration)", "m1": "**Fluidra client? from Google info**",
        "m2": "**Fluidra client? from crawling**",
        "legal_name": "legal name", "address": "address", "not_checked": "not checked", "register": "register",
        "contact": "contact", "phone": "phone", "shop": "online shop", "pages": ("page", "pages"),
        "gives": "the website gives", "nothing": "nothing usable",
        "model": "**Model**", "type": "type", "brands": "brands", "dropped": "dropped claims",
        "score": "(type, brands, zone, digital, contact, reviews = {b})",
        "customer_by": "CUSTOMER by {s} — {r}", "cands": "CANDIDATES, sent to the model: {n}{d}",
        "cands_no": "NO_MATCH — similar names, ruled out by the model (DIFFERENT): {n}{d}",
        "no_match": "NO_MATCH — no customer of the country shares VAT, register, phone or domain, and none has "
                    "a similar name",
        "cand_name": "name", "more": ", and {n} more not sent",
    },
    "es": {
        "title": "Traza de ejecución", "runs": "Captación {cap}; enriquecimiento {enr}.", "none": "ninguno",
        "inputs": "Entradas", "summary": "Resumen",
        "params": {"country": "país", "profile": "perfil", "area_ids": "áreas", "terms": "términos",
                   "language": "idioma", "max_places_per_search": "máximo de fichas por búsqueda",
                   "config_snapshot": "snapshot de configuración",
                   "approve_stale_extract": "extracto de clientes antiguo aprobado", "subdivide": "subdividir",
                   "import_file_id": "fichero importado", "approve_cost_usd": "coste aprobado (USD)",
                   "retry_of": "reintento de"},
        "funnel": "**Embudo**: {items} resultados de Google → {places} fichas → {bids} empresas → {passed} pasan "
                  "el filtro → {clients} clientes de Fluidra → {leads} leads ({valid} VALID, {review} REVIEW){nv}",
        "not_valid": "; {n} NOT_VALID", "ratings": "**Ratings**", "cost": "**Coste (USD)**",
        "per_valid": "; {v} por lead VALID", "money": lambda x: f"{x:.2f}".replace(".", ","),
        "pct": lambda x: f"{x * 100:.0f} %",
        "share": "**Ya son de Fluidra**: {share} de las empresas de piscinas encontradas (clientes / clientes + "
                 "leads VALID)",
        "terms": "**Términos** (en orden de ejecución; nuevas = no encontradas por un término anterior)",
        "term": "{t} {new} nuevas de {res}", "term1": "{t} 1 nueva de {res}",
        "excluded": "excluida por el filtro", "client_g": "cliente de Fluidra (info de Google)",
        "client_w": "cliente de Fluidra (crawling)", "not_scored": "sin puntuar",
        "listings": " ({n} fichas, se muestra la maestra)", "district": "distrito", "reviews": ("reseña", "reseñas"),
        "filter": "**Filtro** (configuración actual)", "m1": "**¿Cliente de Fluidra? según la info de Google**",
        "m2": "**¿Cliente de Fluidra? según el crawling**",
        "legal_name": "razón social", "address": "dirección", "not_checked": "sin comprobar",
        "register": "registro", "contact": "contacto", "phone": "teléfono", "shop": "tienda online",
        "pages": ("página", "páginas"), "gives": "la web aporta", "nothing": "nada utilizable",
        "model": "**Modelo**", "type": "tipo", "brands": "marcas", "dropped": "afirmaciones descartadas",
        "score": "(tipo, marcas, zona, digital, contacto, reseñas = {b})",
        "customer_by": "CUSTOMER por {s} — {r}", "cands": "CANDIDATES, enviados al modelo: {n}{d}",
        "cands_no": "NO_MATCH — nombres parecidos, descartados por el modelo (DIFFERENT): {n}{d}",
        "no_match": "NO_MATCH — ningún cliente del país comparte VAT, registro, teléfono ni dominio, y ninguno "
                    "tiene un nombre parecido",
        "cand_name": "nombre", "more": ", y {n} más no enviados",
    },
}


REASON_ES = {"VAT": "el VAT coincide", "Commercial register": "el registro mercantil coincide",
             "Phone": "el teléfono coincide", "Domain": "el dominio coincide",
             "Fluidra entity": "la entidad Fluidra coincide", "Name and location": "nombre y ubicación coinciden",
             "Model verdict": "el veredicto del modelo coincide", "Sales Ops validation": "la validación de Sales Ops coincide",
             "Salesforce status (discarded, already a customer)":
                 "el estado en Salesforce (descartado, ya cliente) coincide"}
REASON_RE = re.compile(r"^(?P<label>.+?) matches customer (?P<code>\S+)(?: \(subsidiary (?P<sub>[^)]+)\))?, (?P<rest>.*)$")


def reason(text: str, t: dict) -> str:
    """matching.reason_text in the trace's language (the engine writes it in English)."""
    text = " ".join(str(text or "").split())
    m = REASON_RE.match(text)
    if t is T["en"] or not m:
        return text
    sub = f" (filial {m['sub']})" if m["sub"] else ""
    return f"{REASON_ES.get(m['label'], m['label'] + ' coincide')} con el cliente {m['code']}{sub}, {m['rest']}"


def match_text(m: dict, t: dict) -> str:
    """One customer-match row in words: who it matched and by what, or why nobody."""
    cands = json.loads(m.get("candidates_json") or "[]")
    names = "; ".join(f"{c['customer_code']} {' '.join(str(c['customer_name']).split())} "
                      f"({t['cand_name']} {c['similarity']})" for c in cands)
    n_drop = int(m.get("n_candidates_dropped") or 0)
    dropped = t["more"].format(n=n_drop) if n_drop else ""
    if m.get("outcome") == "CUSTOMER":
        return t["customer_by"].format(s=m.get("signal"), r=reason(m.get("reason_text"), t))
    if m.get("outcome") == "CANDIDATES":
        return t["cands"].format(n=names, d=dropped)
    if m.get("outcome") == "NO_MATCH" and cands:
        return t["cands_no"].format(n=names, d=dropped)
    if m.get("outcome") == "NO_MATCH":
        return t["no_match"]
    return f"{m.get('outcome')} — {m.get('reason_text') or ''}"


def inputs(runs, searches, t: dict) -> list[str]:
    """What the capture was asked for: its request (non-empty options), language and cap from the search log,
    and the configuration snapshot, one parameter per line."""
    rows = sorted((r for r in runs if r["run_type"] == "CAPTURE"), key=lambda r: str(r["inserted_at"]))
    if not rows:
        return []
    req = next((json.loads(r["request_json"]) for r in rows if r.get("request_json")), {})
    opts = {k: v for k, v in req.items() if v not in (None, False, [], "") and k != "requested_by"}
    if searches:
        opts["language"] = ", ".join(sorted({str(x["language"]) for x in searches}))
        opts["max_places_per_search"] = ", ".join(sorted({str(x["max_places"]) for x in searches}))
    snap = next((r["snapshot_id"] for r in rows if r.get("snapshot_id")), None)
    if snap:
        opts["config_snapshot"] = snap
    return ([f"## {t['inputs']}", ""]
            + [f"- **{t['params'].get(k, k)}**: {', '.join(map(str, v)) if isinstance(v, list) else v}"
               for k, v in opts.items()]
            + [""])


def summary(outs, val, searches, costs, n_items, n_places, t: dict) -> list[str]:
    """A few numbers to judge the run: funnel, cost, how much of the market is already Fluidra's, terms.
    `outs`: business -> (outcome code, rating)."""
    leads = [b for b, (o, _) in outs.items() if o == "lead"]
    valid = [b for b in leads if val.get(b, {}).get("validation") == "VALID"]
    clients = sum(o in ("client_g", "client_w") for o, _ in outs.values())
    passed = sum(o != "excluded" for o, _ in outs.values())
    not_valid = sum(val.get(b, {}).get("validation") == "NOT_VALID" for b, (o, _) in outs.items()
                    if o == "not_scored")
    ratings = Counter(r for o, r in outs.values() if o == "lead")
    cost = Counter()
    for c in costs:
        if c["kind"] == "ACTUAL":
            cost[c["provider"]] += float(c["amount_usd"] or 0)
    total = sum(cost.values())
    share = f"{clients}/{clients + len(valid)} ({t['pct'](clients / (clients + len(valid)))})" if clients + len(valid) else "-"
    ordered = sorted(searches, key=lambda s: str(s.get("started_at") or ""))
    areas = list(dict.fromkeys(s["area_id"] for s in ordered))

    def term_list(rows):
        return ", ".join(t["term1" if int(s["n_new"]) == 1 else "term"].format(t=s["term"], new=s["n_new"], res=s["n_results"])
                         + (" (SATURATED)" if s.get("is_saturated") else "") for s in rows)
    terms = (term_list(ordered) if len(areas) <= 1 else
             "; ".join(f"{a}: {term_list([s for s in ordered if s['area_id'] == a])}" for a in areas))
    return [f"## {t['summary']}", "",
            "- " + t["funnel"].format(items=n_items, places=n_places, bids=len(outs), passed=passed,
                                      clients=clients, leads=len(leads), valid=len(valid),
                                      review=len(leads) - len(valid),
                                      nv=t["not_valid"].format(n=not_valid) if not_valid else ""),
            f"- {t['ratings']}: " + (", ".join(f"{k} {ratings[k]}" for k in ("HOT", "WARM", "COLD") if ratings[k])
                                     or "-"),
            f"- {t['cost']}: {t['money'](total)} ("
            + ", ".join(f"{k} {t['money'](v)}" for k, v in sorted(cost.items())) + ")"
            + (t["per_valid"].format(v=t["money"](total / len(valid))) if valid else ""),
            "- " + t["share"].format(share=share),
            f"- {t['terms']}: {terms or '-'}", ""]


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("capture_batch_id")
    ns = a.parse_args()
    load_env()
    st = ClickHouseStore()
    cb = ns.capture_batch_id
    out = ROOT / "traces" / cb

    runs = st.select("pipeline_run", {"capture_batch_id": cb})
    cap = sorted({r["run_id"] for r in runs if r["run_type"] == "CAPTURE"})
    enr = sorted({r["run_id"] for r in runs if r["run_type"] == "ENRICH"})
    if not cap:
        sys.exit(f"no capture run for {cb}")
    print(f"{cb}: capture {cap}, enrich {enr}")
    s1, s2 = out / "01_capture", out / "02_enrich"
    n = {}
    n["pipeline_run"] = save(out, "pipeline_run", sorted(runs, key=lambda r: str(r["inserted_at"])))
    searches = st.select("search_query_log", {"capture_batch_id": cb})
    n["search_query_log"] = save(s1, "search_query_log", searches)
    n["gmaps_place"] = save(s1, "gmaps_place", st.select("gmaps_place", {"run_id": cap}))
    places = st.select("place_norm_out", {"run_id": cap})
    n["place_norm_out"] = save(s1, "place_norm_out", places)
    links = st.select("business_link_out", {"run_id": cap})
    n["business_link_out"] = save(s1, "business_link_out", links)
    batch = st.select("capture_batch", {"capture_batch_id": cb})[0]
    bids = {r["business_id"] for r in st.select("capture_batch_lead", {"capture_batch_id": cb})}
    # the filter is computed in SQL with the current configuration (lgn_f_rule_evaluation)
    rules = list(st.filter_decisions(batch["country"], batch["profile"], bids).values())
    n["lgn_f_rule_evaluation"] = save(s1, "lgn_f_rule_evaluation", rules)
    # first pass: the latest one, whichever run wrote it (capture, or reprocess after a configuration change)
    m1 = [r for r in st.select("customer_match_out", {"business_id": sorted(bids)}) if r["match_pass"] == "CAPTURE"]
    n["customer_match_out (capture)"] = save(s1, "customer_match_out", m1)
    n["capture_batch_lead"] = save(s1, "capture_batch_lead", st.select("capture_batch_lead", {"capture_batch_id": cb}))

    crawls, reqs, resps, valid, m2, scores, comps = [], [], [], [], [], [], []
    if enr:
        crawls = st.select("web_crawl", {"run_id": enr})
        n["web_crawl"] = save(s2, "web_crawl", crawls)
        pages = st.select("web_page", {"crawl_id": [c["crawl_id"] for c in crawls]},
                          columns=["crawl_id", "url", "depth", "status_code", "content_type", "text_chars",
                                   "content_hash", "fetched_at"]) if crawls else []
        n["web_page"] = save(s2, "web_page", pages)
        reqs = st.select("llm_request", {"run_id": enr})
        n["llm_request"] = save(s2, "llm_request", reqs)
        resps = st.select("llm_response", {"custom_id": [r["custom_id"] for r in reqs]}) if reqs else []
        n["llm_response"] = save(s2, "llm_response", resps)
        valid = st.select("web_validation_out", {"run_id": enr})
        n["web_validation_out"] = save(s2, "web_validation_out", valid)
        m2 = st.select("customer_match_out", {"run_id": enr})
        n["customer_match_out (enrich)"] = save(s2, "customer_match_out", m2)
        # the score is computed in SQL: the one shown (frozen at export, else live) and the live buckets
        bids = [r["business_id"] for r in st.select("capture_batch_lead", {"capture_batch_id": cb})]
        q = st.client.query
        cols = ["business_id", "country", "profile", "total", "rating", "breakdown", "score_source", "export_id"]
        scores = [dict(zip(cols, r)) for r in q(f"SELECT {', '.join(cols)} FROM fld_bizlgn.lgn_f_score "
                                                "WHERE business_id IN %(b)s", parameters={"b": bids}).result_rows]
        n["lgn_f_score"] = save(s2, "lgn_f_score", scores)
        ccols = ["business_id", "factor", "bucket_code", "points", "input_value"]
        comps = [dict(zip(ccols, r)) for r in q(f"SELECT {', '.join(ccols)} FROM fld_bizlgn.lgn_f2_score_component "
                                                "WHERE business_id IN %(b)s", parameters={"b": bids}).result_rows]
        n["lgn_f2_score_component"] = save(s2, "lgn_f2_score_component", comps)
    costs = st.select("cost_ledger", {"run_id": cap + enr})
    n["cost_ledger"] = save(out, "cost_ledger", costs)
    for k, v in n.items():
        print(f"  {k}: {v} rows")

    # one section per business
    place_of = latest(places, "place_id")
    bid_places: dict[int, list[str]] = {}
    for l in links:
        bid_places.setdefault(l["business_id"], []).append(l["place_id"])
    rule = latest(rules, "business_id")
    match1, match2 = latest(m1, "business_id"), latest(m2, "business_id")
    val, score = latest(valid, "business_id"), latest(scores, "business_id")
    crawl_of = {}                     # domain -> its latest crawl in this enrichment
    for c in sorted(crawls, key=lambda c: str(c.get("loaded_at") or "")):
        crawl_of[c["domain"]] = c

    def outcome(bid):
        """(code, rating): where the business ended."""
        if rule.get(bid, {}).get("decision") == "EXCLUDE":
            return "excluded", None
        if match1.get(bid, {}).get("outcome") == "CUSTOMER":
            return "client_g", None
        if match2.get(bid, {}).get("outcome") == "CUSTOMER":
            return "client_w", None
        if bid in score:
            return "lead", score[bid]["rating"]
        return "not_scored", None

    # the business as the filter and the score see it: master listing, every listing's categories, most reviews
    views = business_views(st, batch["country"], set(bid_places))
    outs = {b: outcome(b) for b in bid_places}
    # leads first, best score first; then the rest by outcome
    order = sorted(bid_places, key=lambda b: (outs[b][0] != "lead", outs[b][0],
                                              -float(score.get(b, {}).get("total") or 0)))
    for lang, fname in (("en", "trace.md"), ("es", "trace_es.md")):
        t = T[lang]
        lines = [f"# {t['title']} {cb}", "",
                 t["runs"].format(cap=", ".join(cap), enr=", ".join(enr) or t["none"]), ""]
        lines += inputs(runs, searches, t)
        lines += summary(outs, val, searches, costs, n["gmaps_place"], len(place_of), t)
        for bid in order:
            lines += business(bid, outs[bid], t, views, place_of, bid_places, rule, match1, match2, val, score,
                              crawl_of)
        (out / fname).write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{len(order)} businesses -> {(out / 'trace.md').relative_to(ROOT)} and trace_es.md")
    return 0


def business(bid, oc, t, views, place_of, bid_places, rule, match1, match2, val, score, crawl_of) -> list[str]:
    """One business's section: Google -> filter -> client? -> crawling -> client? -> model -> score."""
    code, _ = oc
    s = score.get(bid)
    head = f"LEAD {s['rating']} ({s['total']})" if code == "lead" else t[code]
    v = views.get(bid)
    p = v.master if v else place_of.get(bid_places[bid][0], {})
    n = len(v.place_ids) if v else 1
    cats = ", ".join(v.categories) if v else p.get("main_category")
    reviews = (v.reviews_count if v else p.get("reviews_count")) or 0
    lines = [f"## {p.get('name')} — {head}", "",
             f"1. **Google**{t['listings'].format(n=n) if n > 1 else ''}: {p.get('address')} | {cats} | "
             f"web {p.get('website') or '-'} | tel {p.get('phone_e164') or '-'} | "
             f"{t['district']} {p.get('subregion_code') or '-'} | {reviews} {t['reviews'][reviews != 1]}"]
    r = rule.get(bid, {})
    lines.append(f"2. {t['filter']}: {r.get('decision')} ({r.get('stage') or '-'}, "
                 f"{r.get('rule')}, `{r.get('trigger_value') or ''}`)")
    m = match1.get(bid)
    if m:
        lines.append(f"3. {t['m1']}: {match_text(m, t)}")
    w = val.get(bid)
    if w:
        c = crawl_of.get(w.get("domain") or "", {})
        site = w.get("domain") or "-"
        if w.get("final_domain") and w.get("final_domain") != w.get("domain"):
            site += f" → {w['final_domain']}"
        found = [f"{t['legal_name']} {w['legal_name']}" if w.get("legal_name") else None,
                 f"{t['address']} {w['legal_address']}" if w.get("legal_address") else None,
                 f"VAT {w['vat_id']} ({w.get('vat_check_status') or t['not_checked']})" if w.get("vat_id") else None,
                 f"{t['register']} {w['register_id']}" if w.get("register_id") else None,
                 f"{t['contact']} {w['contact_name']}" + (f" ({w['contact_role']})" if w.get("contact_role") else "")
                 if w.get("contact_name") else None,
                 f"email {w['email']}" if w.get("email") else None,
                 f"{t['phone']} {w['phone_e164']}" if w.get("phone_e164") else None,
                 t["shop"] if w.get("has_ecommerce") else None]
        pages = f", {c['n_pages']} {t['pages'][int(c['n_pages']) != 1]} ({c.get('render_method') or '-'})" if c else ""
        lines.append(f"4. **Crawling**: {site}: {w.get('crawl_status')}{pages} | {t['gives']}: "
                     f"{'; '.join(x for x in found if x) or t['nothing']}")
    m = match2.get(bid)
    if m:
        lines.append(f"5. {t['m2']}: {match_text(m, t)}")
    if w:
        lines.append(f"6. {t['model']}: {w.get('validation')} — {w.get('validation_reason_text') or ''} | "
                     f"{t['type']} {w.get('company_type')} | {t['brands']} {w.get('detected_brands')} | Fluidra "
                     f"{w.get('fluidra_brands')} | {t['dropped']} {w.get('n_unsupported_claims')}")
    if s:
        lines.append(f"7. **Score**: {s.get('total')} → {s.get('rating')} {t['score'].format(b=s.get('breakdown'))}")
    lines.append("")
    return lines


if __name__ == "__main__":
    sys.exit(main())
