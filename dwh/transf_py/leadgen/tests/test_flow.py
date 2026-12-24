"""End to end on the in-memory store: capture -> enrich -> validation -> export -> upload -> call
results -> monthly rematch, as Sales Ops would run them (DF.4)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from leadgen import ddl, prompt, seed_loader
from leadgen.domain import ENGINE_EXCLUDED, MATCH_PASSES
from leadgen.loaders import load_customers
from leadgen.llm import LLMResult
from leadgen.state import RunContext, current_validations, customer_index, latest, published_ids
from leadgen.steps import maintenance
from leadgen.steps.capture import CaptureRequest, RunFailed, resume_capture, run_capture, run_import_list
from leadgen.steps.enrich import EnrichRequest, resume_enrich, run_enrich
from leadgen.steps.export import confirm, run_export
from leadgen.steps.maintenance import apply_sf_status, approve_rest, reject, reopen, run_rematch, to_review

from .conftest import SITES, SQUARE, FakeCapturer, FakeProvider, _cfg_rows, answer, crawler, item

ITEMS = [
    item("p_huber", "Poolbau Huber", ["Schwimmbadbauer"], website="https://poolbau-huber.at", phone="+43662123456",
         reviews=40),
    item("p_hotel", "Hotel Post", ["Hotel"]),
    item("p_horn", "Hornbach Salzburg", ["Baumarkt", "Schwimmbadzubehörgeschäft"]),
    item("p_bau", "Mayr Bau", ["Bauunternehmen"], description="Wir bauen Pools und Schwimmteiche", reviews=3),
    item("p_cust", "Wasserwelt Kunde", ["Schwimmbadbauer"], phone="+43662999999"),
    item("p_dead", "Altpool", ["Schwimmbadbauer"], closed=True),
]


def _customers(store, tmp_path: Path):
    f = tmp_path / "customers_at.csv"
    f.write_text("customer_number,customer_name_original,Address,postal_code_normalized,city_normalized,country_code,"
                 "phone_normalized,vat_id_normalized,email_normalized,corporate_email_domain,Latitude,Longitude\n"
                 "C100,Wasserwelt GmbH,Weg 1,5020,Salzburg,AT,+43662999999,,,wasserwelt.at,\"47,8\",\"13,0\"\n"
                 "C999,Test Kunde,Weg 2,XXX,Salzburg,AT,0000000,,,,,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    return load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", store.now().date().isoformat(), "test")


def _capture(store, items=ITEMS, **kw):
    return run_capture(store, FakeCapturer(items),
                       CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau"], "sales.ops", 20,
                                      **{"approve_stale_extract": True, **kw}))


def test_full_flow(store, tmp_path):
    loaded = _customers(store, tmp_path)
    assert loaded["test_records"] == 1

    ctx, summary = _capture(store)
    assert summary["found"] == 6
    evals = {b: r for (b, _p), r in store.filter_decisions("AT", "POOL_SPECIALIST").items()}
    stages = sorted((r["stage"] or "INCLUDE") for r in evals.values())
    assert stages == ["CATEGORY_RULE", "CLOSED", "INCLUDE", "INCLUDE", "INCLUDE", "TITLE_RULE"]
    assert summary["excluded_as_customer"] == 1           # phone of customer C100 (hard signal)
    assert summary["pending_enrichment"] == 2
    places = {r["place_id"]: r for r in store.select("place_norm_out")}
    assert places["p_huber"]["subregion_code"] == "501" and places["p_huber"]["phone_e164"] == "+43662123456"

    prov = FakeProvider()
    ectx, es = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "sales.ops"))
    assert ectx.state == "CLOSED", ectx.log
    assert len(prov.sent) == 1                      # Mayr Bau has no website and no candidates: REVIEW, no model
    huber = next(r for r in store.select("web_validation_out") if r["domain"] == "poolbau-huber.at")
    assert huber["validation"] == "VALID" and huber["vat_id"] == "ATU12345678" and huber["has_ecommerce"] == 1
    assert huber["vat_check_status"] == "NOT_CHECKED"     # no VAT checker given
    # the score is computed in SQL (lgn_f2_score), checked on ClickHouse (tests_db): here only who is scored
    assert es["scored"] == 2 and es["by_rating"] == {"HOT": 0, "WARM": 0, "COLD": 0}
    mayr = next(r for r in store.select("web_validation_out") if r["business_id"] != huber["business_id"])
    assert (mayr["validation"], mayr["review_reason"]) == ("REVIEW", "NO_WEBSITE")

    batch = ctx.capture_batch_id
    pending = to_review(store, batch)
    assert set(pending) == {huber["business_id"], mayr["business_id"]}
    reject(store, batch, mayr["business_id"], "NOT_VALID", "sales.ops")
    assert approve_rest(store, batch, "sales.ops") == 1
    vals = current_validations(store, "AT", "POOL_SPECIALIST")
    assert vals[huber["business_id"]]["decision"] == "Approved"
    assert vals[huber["business_id"]]["approval_scope"] == "REST_OF_BATCH"
    assert (vals[huber["business_id"]]["name"], vals[mayr["business_id"]]["name"]) == ("Poolbau Huber", "Mayr Bau")
    assert vals[huber["business_id"]]["captured_at"] == \
        store.select("capture_batch", {"capture_batch_id": batch})[0]["captured_at"].replace(microsecond=0)

    xctx, xs = run_export(store, batch, "sales.ops", tmp_path / "exports")
    assert xs["exported"] == 1 and Path(xs["file"]).exists()
    from openpyxl import load_workbook
    ws = load_workbook(xs["file"]).active
    header = [c.value for c in ws[1]]
    row = dict(zip(header, [c.value for c in ws[2]]))
    assert row["Lead Source"] == "Web Scraping" and row["Owner Last Name"] == "Owner"
    assert row["Rating"] is None                     # no SQL engine in memory: the Rating is checked in tests_db
    assert row["Lead code"] == f"AT-{huber['business_id']}" and row["Currency"] == "EUR"
    assert row["E-Commerce"] == "True" and row["Category of Interest"] == "Pool Products & Services"
    assert huber["business_id"] in published_ids(store, "AT")                 # Published at export (DF.4)
    assert run_export(store, batch, "sales.ops", tmp_path / "exports")[1]["exported"] == 0     # exported once
    confirm(store, xs["export_id"], "UPLOADED", "sales.ops")
    assert huber["business_id"] in published_ids(store, "AT")

    # the human exclusion is remembered: the next capture discards Mayr Bau before anything is spent
    ctx2, _ = _capture(store)
    ev2 = {b: r for (b, _p), r in store.filter_decisions("AT", "POOL_SPECIALIST").items()}
    assert ev2[mayr["business_id"]]["stage"] == "PREVIOUSLY_EXCLUDED"

    # Salesforce's monthly status file: Huber was discarded in the call, already a customer (DT.8.4)
    from leadgen.loaders import load_sf_status
    sf = tmp_path / "lgn_sf_status_202611.csv"
    sf.write_text("Lead code,Salesforce ID,Company,Status,Status month,Subregion code,Discard reason\n"
                  f"AT-{huber['business_id']},00Q1,Huber,Discarded,2026-11,501,Already Fluidra client\n"
                  "AT-NL-002,,Old cockpit lead,Working,2026-11,501,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    res = load_sf_status(store, cfg, sf, "sales.ops")
    assert res["loaded"] == 1 and res["unknown_lead_codes"] == ["AT-NL-002"]
    assert apply_sf_status(store, "AT") == 1 and apply_sf_status(store, "AT") == 0   # idempotent
    m = [r for r in store.select("customer_match_out") if r["origin"] == "SALESFORCE"]
    assert m[0]["outcome"] == "CUSTOMER" and m[0]["customer_code"] is None          # the file has no code
    assert huber["business_id"] in published_ids(store, "AT")                        # stays Published


@pytest.mark.parametrize("fails_at", ["upload_row", "customer_norm_out", "upload_file"])
def test_a_customer_load_that_stops_halfway_leaves_the_previous_extract(store, tmp_path, monkeypatch, fails_at):
    first = _customers(store, tmp_path)["extract_id"]
    insert = store.insert

    def broken(table, rows):
        if table == fails_at:
            raise ConnectionError("VPN down")
        return insert(table, rows)

    monkeypatch.setattr(store, "insert", broken)
    with pytest.raises(ConnectionError):
        _customers(store, tmp_path)
    monkeypatch.setattr(store, "insert", insert)
    index, extracts = customer_index(store, "AT")
    assert index is not None and [e["extract_id"] for e in extracts.values()] == [first]
    assert _capture(store)[1]["excluded_as_customer"] == 1


def test_a_customer_file_with_no_customers_is_not_loaded(store, tmp_path):
    first = _customers(store, tmp_path)["extract_id"]
    f = tmp_path / "empty.csv"
    f.write_text((tmp_path / "customers_at.csv").read_text(encoding="utf-8").splitlines()[0] + "\n,Nobody" + "," * 10 + "\n",
                 encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    with pytest.raises(ValueError, match="no row has a customer code"):
        load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", None, "test")
    assert [r["file_id"] for r in store.select("upload_file")] == [first]


def test_rematch_disqualifies_unpublished_leads(store, tmp_path):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    f = tmp_path / "c.csv"
    f.write_text("customer_number,customer_name_original,Address,postal_code_normalized,city_normalized,country_code,"
                 "phone_normalized,vat_id_normalized,email_normalized,corporate_email_domain,Latitude,Longitude\n"
                 "C1,Huber,Weg,5020,Salzburg,AT,,ATU12345678,,,,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", store.now().date().isoformat(), "ops")
    _, s = run_rematch(store, "AT", "ops")
    assert s["new_customers"] == 1                         # the VAT from the website now matches
    _, x = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert x["exported"] == 0                              # disqualified: not exported


def test_rematch_disqualifies_published_leads(store, tmp_path):
    # DF.6: approved or published leads that turn out to be customers are disqualified
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    _, x = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    confirm(store, x["export_id"], "UPLOADED", "ops")
    f = tmp_path / "c.csv"
    f.write_text("customer_number,customer_name_original,Address,postal_code_normalized,city_normalized,country_code,"
                 "phone_normalized,vat_id_normalized,email_normalized,corporate_email_domain,Latitude,Longitude\n"
                 "C1,Huber,Weg,5020,Salzburg,AT,,ATU12345678,,,,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", store.now().date().isoformat(), "ops")
    _, s = run_rematch(store, "AT", "ops")
    assert s["new_customers"] == 1 and s["published_disqualified"] == 1


def test_batch_mode_and_resume(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    ectx, s = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert ectx.state == "AWAITING_BATCHES"
    rows = store.select("llm_batch", {"run_id": ectx.run_id})
    assert [r["status"] for r in rows] == ["PREPARING", "SUBMITTED"]     # write-ahead before the call
    ectx2, s2 = resume_enrich(store, prov, crawler(), ectx.run_id)
    assert ectx2.state == "CLOSED" and s2["scored"] == 1


def test_invalid_answer_is_retried_once_then_technical_review(store):
    ctx, _ = _capture(store, ITEMS[:1])
    bad = FakeProvider(default={"validation": "VALID"})                      # schema violation
    ectx, s = run_enrich(store, bad, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert len(bad.sent) == 2
    wv = store.select("web_validation_out", {"run_id": ectx.run_id})[0]
    assert (wv["validation"], wv["review_reason"]) == ("REVIEW", "TECHNICAL")


class FailingProvider(FakeProvider):
    """Answers like FakeProvider, except the businesses in `bad` (None: all), which get this error."""
    def __init__(self, error, bad=None):
        super().__init__()
        self.error, self.bad = error, bad

    def _res(self, r):
        if self.bad is None or int(r.custom_id.split("_")[0][1:]) in self.bad:
            self.sent.append(r)
            return LLMResult(r.custom_id, "ERRORED", error=self.error)
        return super()._res(r)


TWO = [ITEMS[0], item("p_two", "Poolbau Zwei", ["Schwimmbadbauer"], website="https://poolbau-zwei.at",
                      phone="+43662777777", reviews=4)]


@pytest.mark.parametrize("mode", ["DIRECT", "BATCH"])
@pytest.mark.parametrize("error", ["api_401: Incorrect API key provided: sk-abcd", "api_404: no such model",
                                   "rate_limited: insufficient_quota", "invalid_request: credit balance is too low"])
def test_a_model_that_cannot_be_used_fails_the_run_and_enriches_nothing(store, error, mode):
    ctx, _ = _capture(store, ITEMS[:1])
    req = EnrichRequest(ctx.capture_batch_id, "ops", llm_mode=mode)
    prov = FailingProvider(error)
    with pytest.raises(RunFailed) as e:
        ectx, _ = run_enrich(store, prov, crawler(), req)
        resume_enrich(store, prov, crawler(), ectx.run_id)
    assert "sk-abcd" not in str(e.value)
    last = max((r for r in store.select("pipeline_run") if r["run_type"] == "ENRICH"), key=lambda r: r["inserted_at"])
    assert last["state"] == "FAILED" and last["message"] == str(e.value)
    assert not store.select("web_validation_out")
    assert {v["enrich"] for v in store.select("biz_lead_validation")} == {"No"}
    assert store.select("biz_capture_batch")[0]["enrich"] != "Enriched"
    assert approve_rest(store, ctx.capture_batch_id, "ops") == 0        # Save Validation skips it
    _, s = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert s["enriched"] == 1 and approve_rest(store, ctx.capture_batch_id, "ops") == 1


@pytest.fixture
def two_sites(monkeypatch):
    monkeypatch.setitem(SITES, "https://poolbau-zwei.at", "<html><body><p>Poolbau Zwei baut Schwimmbecken in Linz</p></body></html>")


def test_credit_that_runs_out_halfway_fails_the_run_and_keeps_the_paid_answers(store, two_sites):
    ctx, _ = _capture(store, TWO)
    ids = sorted(v["business_id"] for v in store.select("biz_lead_validation"))
    assert len(ids) == 2
    with pytest.raises(RunFailed, match="no credit left"):
        run_enrich(store, FailingProvider("rate_limited: insufficient_quota", {ids[1]}), crawler(),
                   EnrichRequest(ctx.capture_batch_id, "ops"))
    good = FakeProvider()
    _, s = run_enrich(store, good, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert s["enriched"] == 2 and len(good.sent) == 1                   # only the one that had no answer


def test_one_lead_that_fails_is_a_technical_review(store, two_sites):
    ctx, _ = _capture(store, TWO)
    ids = sorted(v["business_id"] for v in store.select("biz_lead_validation"))
    ectx, _ = run_enrich(store, FailingProvider("api_500: oops", {ids[1]}), crawler(),
                         EnrichRequest(ctx.capture_batch_id, "ops"))
    assert ectx.state == "CLOSED"
    assert {r["business_id"]: r["review_reason"] for r in store.select("web_validation_out")}[ids[1]] == "TECHNICAL"


def test_a_broken_website_does_not_stop_the_run(store, two_sites, monkeypatch):
    """A link that is not a URL is skipped; a crawler that breaks leaves only that lead unreachable."""
    monkeypatch.setitem(SITES, "https://poolbau-huber.at",
                        SITES["https://poolbau-huber.at"].replace("<body>", '<body><a href="http://[domain]/x">x</a>'))
    ctx, _ = _capture(store, TWO)
    c = crawler()
    crawl = c.crawl

    def breaks(website):
        if "zwei" in website:
            raise RuntimeError("boom")
        return crawl(website)

    c.crawl = breaks
    ectx, s = run_enrich(store, FakeProvider(), c, EnrichRequest(ctx.capture_batch_id, "ops"))
    assert ectx.state == "CLOSED" and s["enriched"] == 2
    assert {r["domain"]: r["crawl_status"] for r in store.select("web_validation_out")} == {
        "poolbau-huber.at": "PARTIAL_ERROR", "poolbau-zwei.at": "UNREACHABLE"}   # its cart page is a 404
    assert any("poolbau-zwei.at: crawl failed (RuntimeError)" in x for x in ectx.log)


def test_a_missing_browser_does_not_stop_the_crawl():
    def no_browser(url, lim, allowed=None):
        raise RuntimeError("Executable doesn't exist")
    c = crawler()
    c.renderer, c.lim.render_text_threshold = no_browser, 10_000
    res = c.crawl("https://poolbau-huber.at")
    assert res.pages and "browser failed" in res.warning


def test_two_exports_at_once_do_not_send_the_same_leads(store, tmp_path):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    RunContext(store, "run_other", "EXPORT", "AT", "POOL_SPECIALIST", "ops").set_state("REQUESTED", request={})
    ectx, x = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert ectx.state == "FAILED" and "run_other is still running" in x["error"]
    assert not store.select("export_lead_out") and not list(tmp_path.glob("*.xlsx"))
    store.advance(minutes=16)                                           # it was killed: it does not block for good
    assert run_export(store, ctx.capture_batch_id, "ops", tmp_path)[1]["exported"] == 1


def test_cached_answer_is_not_paid_twice(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True))
    assert len(prov.sent) == 1


def test_cost_above_threshold_waits_for_approval(store):
    from leadgen.seed_loader import typed_rows, load
    load(store, {"biz_cfg_run_parameter": typed_rows("biz_cfg_run_parameter", [
        {"parameter": "cost_approval_threshold_usd", "value": "0.0001", "value_type": "FLOAT"}])}, "t", "t", "t",
         overwrite=True)
    ctx, _ = _capture(store, ITEMS[:1], approve_cost_usd=1)          # the capture is above the threshold too
    prov = FakeProvider()
    ectx, s = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert ectx.state == "NEEDS_APPROVAL" and not prov.sent
    assert resume_enrich(store, prov, crawler(), ectx.run_id)[1]["message"] == "no COST approval yet"
    store.insert("biz_run_approval", [{"run_id": ectx.run_id, "approval_type": "COST", "approved_amount_usd": 5,
                                       "approved_by": "boss"}])
    ectx2, _ = resume_enrich(store, prov, crawler(), ectx.run_id)
    assert ectx2.state == "CLOSED" and len(prov.sent) == 1


def test_overlapping_area_is_rejected_while_running(store):
    from leadgen.state import RunContext as R
    other = R(store, "run_busy", "CAPTURE", "AT", "POOL_SPECIALIST", "x")
    other.set_state("REQUESTED", request={"area_ids": ["AT-S-SALZBURG"]})
    with pytest.raises(RunFailed, match="overlaps"):
        _capture(store)


def test_stale_extract_only_warns(store, tmp_path):
    """The client's flow (17-12-2026): an old customer list does not stop the capture; its message says so."""
    _customers(store, tmp_path)
    store.advance(days=40)
    ctx, s = _capture(store, approve_stale_extract=False)
    assert ctx.state == "CLOSED" and "40 days old" in s["warning"]
    assert not store.select("biz_run_approval", {"run_id": ctx.run_id})
    closed = store.select("pipeline_run", {"run_id": ctx.run_id, "state": "CLOSED"})[0]
    assert json.loads(closed["message"])["warning"] == s["warning"]


def test_a_recent_extract_does_not_warn(store, tmp_path):
    _customers(store, tmp_path)
    ctx, s = _capture(store, approve_stale_extract=False)
    assert ctx.state == "CLOSED" and "warning" not in s


def test_capture_without_any_extract_waits_for_approval(store):
    ctx, s = _capture(store, approve_stale_extract=False)
    assert ctx.state == "NEEDS_APPROVAL" and "no customer extract" in s["needs_approval"]


def test_profile_without_rules_cannot_enrich(store):
    with pytest.raises(prompt.ProfileNotConfigured):
        prompt.system_template("AT", "HVAC")


def test_reprocess_rules_is_free_and_rescored(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    rctx, s = maintenance.run_reprocess(store, "AT", "POOL_SPECIALIST", "ops")
    assert rctx.state == "CLOSED" and s["scored"] == 1 and len(prov.sent) == 1


def test_every_table_written_exists_in_the_contract(store):
    assert set(store.tables) <= set(ddl.ALL_TABLES)


def _mayr_and_huber(store):
    """Huber (website, model) and Mayr Bau (no website, no candidates: REVIEW without the model)."""
    ctx, _ = _capture(store, [ITEMS[0], ITEMS[3]])
    return ctx, run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))


def test_review_without_model_is_scored_and_reviewable(store):
    ctx, (ectx, s) = _mayr_and_huber(store)
    mayr = next(r["business_id"] for r in store.select("web_validation_out") if r["review_reason"] == "NO_WEBSITE")
    assert mayr in to_review(store, ctx.capture_batch_id)
    assert s["enriched"] == 2 and s["review"] == 1


def test_review_without_model_is_scored_in_batch_mode(store):
    ctx, _ = _capture(store, [ITEMS[0], ITEMS[3]])
    prov = FakeProvider()
    ectx, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert ectx.state == "AWAITING_BATCHES"
    _, s = resume_enrich(store, prov, crawler(), ectx.run_id)
    assert s["scored"] == 2


def test_a_missing_extract_can_be_approved_with_the_request(store):
    ctx, _ = run_capture(store, FakeCapturer(ITEMS[:1]),
                         CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau"], "boss", 20,
                                        approve_stale_extract=True))
    assert ctx.state == "CLOSED"
    appr = store.select("biz_run_approval", {"run_id": ctx.run_id})
    assert [(a["approval_type"], a["approved_by"]) for a in appr] == [("STALE_CUSTOMER_EXTRACT", "boss")]


def _exported(store, tmp_path):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert xs["exported"] == 1
    bid = store.select("export_lead_out", {"export_id": xs["export_id"]})[0]["business_id"]
    return ctx.capture_batch_id, xs["export_id"], bid


def test_failed_export_lead_can_be_reopened(store, tmp_path):
    batch, export_id, bid = _exported(store, tmp_path)
    with pytest.raises(ValueError, match="confirm the export FAILED"):
        maintenance.reopen(store, batch, bid, "ops")
    store.advance(seconds=1)
    confirm(store, export_id, "FAILED", "ops")
    store.advance(seconds=1)
    maintenance.reopen(store, batch, bid, "ops")
    assert current_validations(store, "AT", "POOL_SPECIALIST")[bid]["decision"] == "Pending"


def test_suppressed_after_approval_is_not_exported(store, tmp_path):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    store.insert("biz_suppression_request", [{"domain": "poolbau-huber.at", "reason": "erasure",
                                              "requested_by": "intelek"}])
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert xs["exported"] == 0


@pytest.mark.parametrize("first,second", [("UPLOADED", "FAILED"), ("FAILED", "UPLOADED")])
def test_export_is_confirmed_only_once(store, tmp_path, first, second):
    _, export_id, bid = _exported(store, tmp_path)
    confirm(store, export_id, first, "ops")
    store.advance(seconds=1)
    with pytest.raises(ValueError, match="already"):
        confirm(store, export_id, second, "ops")
    assert (bid in published_ids(store, "AT")) == (first == "UPLOADED")


def _ledger(store, run_id, kind, provider="LLM"):
    return [r["amount_usd"] for r in store.select("cost_ledger", {"run_id": run_id, "provider": provider})
            if r["kind"] == kind]


def test_actual_llm_cost_counts_only_paid_calls_at_their_price(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()                                     # 1000 input / 300 output tokens per call
    e1, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert _ledger(store, e1.run_id, "ACTUAL") == [0.005]     # (1000 x 2 + 300 x 10) / 1e6, DIRECT
    e2, s2 = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True))
    assert len(prov.sent) == 1 and _ledger(store, e2.run_id, "ACTUAL") == [0.0]   # cached: nothing paid


def test_actual_llm_cost_applies_the_batch_discount(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    e, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    resume_enrich(store, prov, crawler(), e.run_id)
    assert _ledger(store, e.run_id, "ACTUAL") == [0.0025]


def test_actual_llm_cost_includes_retries(store):
    ctx, _ = _capture(store, ITEMS[:1])
    bad = FakeProvider(default={"validation": "VALID"})
    e, _ = run_enrich(store, bad, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert len(bad.sent) == 2 and _ledger(store, e.run_id, "ACTUAL") == [0.01]


def test_failed_rerun_does_not_hide_a_valid_cached_answer(store, monkeypatch):
    from . import conftest
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    # the website changes and the new answer fails twice (first attempt + retry)
    imp = "https://poolbau-huber.at/impressum"
    monkeypatch.setitem(conftest.SITES, imp, conftest.SITES[imp].replace("Max Huber", "Eva Huber"))
    store.advance(days=181)                                   # past web_cache_ttl_days: crawled again
    bad = FakeProvider(default={"validation": "VALID"})
    run_enrich(store, bad, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True))
    assert len(bad.sent) == 2
    monkeypatch.undo()
    store.advance(days=181)
    # back to the original content: the latest answer for this custom_id is the failed one, so it is asked again
    prov = FakeProvider()
    e3, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True))
    wv = store.select("web_validation_out", {"run_id": e3.run_id})[0]
    assert len(prov.sent) == 1 and wv["validation"] == "VALID"


def test_answers_of_another_model_are_not_reused(store):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    other = FakeProvider()
    other.model = "other-model"
    run_enrich(store, other, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True))
    assert len(other.sent) == 1


def test_a_request_without_answer_does_not_take_an_older_runs_answer(store):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    other = FakeProvider()
    other.model = "other-model"
    other.batch_results = lambda ext: []                             # the batch came back without its line
    ectx, _ = run_enrich(store, other, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH",
                                                                reread=True))
    resume_enrich(store, other, crawler(), ectx.run_id)
    assert len(other.sent) == 1                                      # retried directly, not the old answer


def test_capture_and_enrich_estimate_the_same(store):
    ctx, s = _capture(store)
    e, _ = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert s["pending_enrichment"] == 3
    assert _ledger(store, ctx.run_id, "ESTIMATED") == _ledger(store, e.run_id, "ESTIMATED")


def test_rematch_covers_every_profile(store, tmp_path):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    # the same business is a lead in another profile and is no longer included in POOL_SPECIALIST
    (bid, _p), = store.filter_decisions("AT", "POOL_SPECIALIST")
    store.decide(bid, "HVAC", "INCLUDE")
    store.decide(bid, "POOL_SPECIALIST", "EXCLUDE")
    f = tmp_path / "c.csv"
    f.write_text("customer_number,customer_name_original,Address,postal_code_normalized,city_normalized,country_code,"
                 "phone_normalized,vat_id_normalized,email_normalized,corporate_email_domain,Latitude,Longitude\n"
                 "C1,Huber,Weg,5020,Salzburg,AT,,ATU12345678,,,,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", store.now().date().isoformat(), "ops")
    _, s = run_rematch(store, "AT", "ops")
    assert s["new_customers"] == 1


def _threshold(store, usd):
    from leadgen.seed_loader import typed_rows, load
    load(store, {"biz_cfg_run_parameter": typed_rows("biz_cfg_run_parameter", [
        {"parameter": "cost_approval_threshold_usd", "value": str(usd), "value_type": "FLOAT"}])}, "t", "t", "t",
         overwrite=True)


def test_capture_estimates_apify_before_calling(store):
    ctx, _ = _capture(store, ITEMS[:1])
    assert _ledger(store, ctx.run_id, "ESTIMATED", "APIFY") == [0.14]        # 1 query x 20 places x 0.007


def test_no_customer_extract_waits_for_approval(store):
    # DT.5.1.3: a run needs a recent extract of its country, none at all too; DT.9.2: it waits in NEEDS_APPROVAL
    cap = FakeCapturer(ITEMS[:1])
    ctx, s = run_capture(store, cap, CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau"], "ops", 20))
    assert ctx.state == "NEEDS_APPROVAL" and "no customer extract for AT" in s["needs_approval"] and not cap.calls
    assert resume_capture(store, cap, ctx.run_id)[0].state == "NEEDS_APPROVAL"          # nothing approved yet
    store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT",
                                       "approved_by": "boss"}])
    assert resume_capture(store, cap, ctx.run_id)[0].state == "CLOSED" and cap.calls


def test_approval_with_the_request_does_not_wait(store):
    ctx, _ = _capture(store, ITEMS[:1])
    assert ctx.state == "CLOSED"
    assert store.select("biz_run_approval", {"run_id": ctx.run_id})[0]["comment"] == "no customer extract for AT"


def test_import_list_waits_for_approval_and_resumes_with_its_rows(store, tmp_path):
    from leadgen.loaders import load_import_list
    f = tmp_path / "list.csv"
    f.write_text("company_name,city\nPoolbau Huber,Salzburg\n", encoding="utf-8")
    file_id, rows = load_import_list(store, f, "AT", "POOL_SPECIALIST", "ops")
    cap = FakeCapturer(ITEMS[:1])
    ctx, _ = run_import_list(store, cap, CaptureRequest("AT", "POOL_SPECIALIST", [], [], "ops", import_rows=rows,
                                                        import_file_id=file_id))
    assert ctx.state == "NEEDS_APPROVAL" and not cap.calls
    store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT",
                                       "approved_by": "boss"}])
    ctx2, s = resume_capture(store, cap, ctx.run_id)
    assert ctx2.state == "CLOSED" and [c["locationQuery"] for c in cap.calls] == ["Salzburg, Austria"]


def test_capture_sends_the_area_outline_not_its_name(store):
    cap = FakeCapturer(ITEMS[:1])
    run_capture(store, cap, CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501", "AT-S-SALZBURG"], ["Poolbau"],
                                           "ops", 20, approve_stale_extract=True))
    district, state = cap.calls
    for sent in (district, state):        # by name alone Apify returns nothing (exploration/findings.md)
        assert (sent["countryCode"], sent["state"], sent["county"], sent["locationQuery"]) == ("", "", "", "")
    square = [[list(p) for p in SQUARE["coordinates"][0]]]
    assert district["customGeolocation"] == {"type": "MultiPolygon", "coordinates": [square]}
    assert state["customGeolocation"] == district["customGeolocation"]      # a state is its districts


def test_import_list_sends_city_and_country_as_free_text(store):
    cap = FakeCapturer(ITEMS[:1])
    rows = [{"name": "Poolbau Huber", "city": "Salzburg"}, {"name": "Poolbau Huber", "city": None}]
    ctx, summary = run_import_list(store, cap, CaptureRequest("AT", "POOL_SPECIALIST", [], [], "ops",
                                                              import_rows=rows, approve_stale_extract=True))
    assert [c["locationQuery"] for c in cap.calls] == ["Salzburg, Austria", "Austria"]
    for sent in cap.calls:        # a city by name in the structured fields returns nothing (findings.md)
        assert (sent["countryCode"], sent["city"]) == ("", "") and "customGeolocation" not in sent
    assert ctx.state == "CLOSED" and summary["import_matched"] == 2


def test_import_match_ignores_the_title_slogan():
    from leadgen.steps.capture import pick_import_match
    listing = item("p_pp", "Pool Partner Graz - Pools & Poolzubehör", ["Schwimmbadbauer"])
    assert pick_import_match({"name": "Pool Partner Graz"}, [listing], 85, "AT")[0] == "MATCHED"
    other = item("p_x", "Poolbau Huber - Pools & Poolzubehör", ["Schwimmbadbauer"])
    assert pick_import_match({"name": "Pool Partner Graz"}, [other], 85, "AT")[0] == "UNMATCHED"


def test_capture_without_boundary_fails_before_spending(store):
    rows = _cfg_rows()["biz_cfg_search_area"] + [
        {"country": "AT", "area_id": "AT-502", "parent_area_id": "AT-S-SALZBURG", "level": "SUBREGION",
         "admin_code": "502", "area_name": "Hallein", "default_language": "de",
         "actor_fields": json.dumps({"countryCode": "AT", "state": "Salzburg", "county": "Hallein"})}]
    typed = seed_loader.typed_rows("biz_cfg_search_area", [{k: (str(v) if v is not None else None)
                                                            for k, v in r.items()} for r in rows])
    seed_loader.load(store, {"biz_cfg_search_area": typed}, "test-502", "test", "synthetic", overwrite=True)
    store.advance(seconds=1)
    cap = FakeCapturer(ITEMS[:1])
    with pytest.raises(RunFailed, match="no boundary for areas AT-502"):
        run_capture(store, cap, CaptureRequest("AT", "POOL_SPECIALIST", ["AT-502"], ["Poolbau"], "ops", 20,
                                               approve_stale_extract=True))
    assert not cap.calls


def test_capture_above_threshold_waits_for_approval(store):
    _threshold(store, 0.1)
    cap = FakeCapturer(ITEMS[:1])
    ctx, s = _capture(store, ITEMS[:1], approve_cost_usd=0.10)              # approving less is not enough
    assert ctx.state == "NEEDS_APPROVAL" and "--amount 0.14" in s["needs_approval"]
    assert resume_capture(store, cap, ctx.run_id)[0].state == "NEEDS_APPROVAL" and not cap.calls   # nothing spent
    store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "COST", "approved_amount_usd": 0.14,
                                       "approved_by": "boss"}])
    assert resume_capture(store, cap, ctx.run_id)[0].state == "CLOSED" and cap.calls


def test_capture_cost_approved_with_the_request_does_not_wait(store):
    _threshold(store, 0.1)
    ctx, _ = _capture(store, ITEMS[:1], approve_cost_usd=0.14)
    assert ctx.state == "CLOSED"
    appr = store.select("biz_run_approval", {"run_id": ctx.run_id})
    assert sorted((a["approval_type"], a["approved_by"]) for a in appr) == [("COST", "sales.ops"),
                                                                           ("STALE_CUSTOMER_EXTRACT", "sales.ops")]


def test_reject_reason_must_be_known(store):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    bid = to_review(store, ctx.capture_batch_id)[0]
    with pytest.raises(ValueError, match="unknown"):
        reject(store, ctx.capture_batch_id, bid, "NO_SUCH_REASON", "ops")
    reject(store, ctx.capture_batch_id, bid, "KA_CHAIN", "ops")


def test_salesforce_status_current_month_and_checks(store, tmp_path):
    """DT.8.4: the latest month is the current state; a discard without reason also excludes; a zone that
    differs from the lead's is a warning; Working changes nothing."""
    from leadgen.loaders import load_sf_status
    from leadgen.steps.maintenance import current_sf_status
    ctx, _ = _capture(store, ITEMS[:2])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    codes = [r["lead_code"] for r in store.select("export_lead_out")]
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    head = "Lead code,Salesforce ID,Company,Status,Status month,Subregion code,Discard reason\n"
    nov = tmp_path / "lgn_sf_status_202611.csv"
    nov.write_text(head + "".join(f"{c},,X,Working,2026-11,999,\n" for c in codes), encoding="utf-8")
    res = load_sf_status(store, cfg, nov, "ops")
    assert res["loaded"] == len(codes) and res["zone_mismatch"] == codes          # 999 is not their zone
    assert apply_sf_status(store, "AT") == 0                                       # Working: nothing
    dec = tmp_path / "lgn_sf_status_202612.csv"
    dec.write_text(head + f"{codes[0]},,X,Discarded,12/2026,,\n", encoding="utf-8")     # any month format
    load_sf_status(store, cfg, dec, "ops")
    cur = current_sf_status(store, "AT")
    assert cur[codes[0]]["status"] == "DISCARDED" and cur[codes[0]]["status_month"] == "2026-12"
    assert apply_sf_status(store, "AT") == 0                                       # no reason: no customer match
    exclusions = store.read_view("lgn_f_exclusion", {"country": "AT"})
    assert [r["reason"] for r in exclusions if r["origin"] == "SALESFORCE"] == ["DISCARDED"]
    # for good (DT.8.4): a later month in Working does not bring it back
    jan = tmp_path / "lgn_sf_status_202701.csv"
    jan.write_text(head + f"{codes[0]},,X,Working,1/2027,,\n", encoding="utf-8")      # sorts after 12/2026
    load_sf_status(store, cfg, jan, "ops")
    assert [r["business_id"] for r in store.read_view("lgn_f_exclusion", {"country": "AT"})
            if r["origin"] == "SALESFORCE"] == [
        int(codes[0].split("-")[1])]


def test_salesforce_status_month_must_be_readable(store, tmp_path):
    from leadgen.loaders import load_sf_status
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    f = tmp_path / "s.csv"
    f.write_text("Lead code,Salesforce ID,Company,Status,Status month,Subregion code,Discard reason\n"
                 "AT-1,,X,Working,Nov 2026,,\nAT-2,,X,Working,,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="status month not readable"):
        load_sf_status(store, cfg, f, "ops")
    assert not store.select("upload_file")                                         # nothing landed


def test_salesforce_status_file_needs_its_columns(store, tmp_path):
    from leadgen.loaders import load_sf_status
    f = tmp_path / "s.csv"
    f.write_text("Lead code,Status\nAT-1,Working\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    with pytest.raises(ValueError, match="Company"):
        load_sf_status(store, cfg, f, "ops")


def test_enrich_runs_with_the_openai_provider(store):
    """The whole enrichment with OpenAIProvider over a fake client: same pipeline, same results."""
    from leadgen.llm import OpenAIProvider
    from .test_units import _FakeOpenAI, _oa_response
    ctx, _ = _capture(store, ITEMS[:1])
    fake = _FakeOpenAI(lambda p: _oa_response(json.dumps(answer()), cached=900))
    _, s = run_enrich(store, OpenAIProvider("gpt-6.2-sol", client=fake), crawler(),
                      EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="DIRECT"))
    assert fake.sent and fake.sent[0]["model"] == "gpt-6.2-sol" and fake.sent[0]["store"] is False
    assert s["scored"] >= 1
    resp = store.select("llm_response")
    assert resp and resp[0]["status"] == "SUCCEEDED"


def test_renormalize_fills_the_filter_texts(store):
    from leadgen.steps.maintenance import renormalize_places
    _capture(store, ITEMS[:2])
    assert renormalize_places(store, "AT") == 0                       # captured with them: nothing to do
    old = store.select("place_norm_out")[0]
    store.insert("place_norm_out", [{**{k: v for k, v in old.items() if k != "inserted_at"},
                                     "name_norm": "", "categories_norm": []}])       # as before the columns
    store.advance(seconds=1)
    assert renormalize_places(store, "AT") == 1 and renormalize_places(store, "AT") == 0
    from leadgen.state import latest_places
    assert latest_places(store, "AT")[old["place_id"]]["name_norm"] == old["name_norm"] != ""


def test_enrich_checks_the_vat_with_the_given_checker(store, tmp_path):
    class Checker:
        def __init__(self):
            self.asked = []

        def check(self, vat):
            self.asked.append(vat)
            return "VALID" if vat else "NOT_CHECKED"

    _customers(store, tmp_path)
    ctx, _ = _capture(store)
    checker = Checker()
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"), checker)
    huber = next(r for r in store.select("web_validation_out") if r["domain"] == "poolbau-huber.at")
    assert huber["vat_check_status"] == "VALID" and "ATU12345678" in checker.asked


# --------------------------------------------------------------------------- failures and recovery
def _param(store, name, value, value_type="INT"):
    from leadgen.seed_loader import load, typed_rows
    load(store, {"biz_cfg_run_parameter": typed_rows("biz_cfg_run_parameter", [
        {"parameter": name, "value": str(value), "value_type": value_type}])}, "t", "t", "t", overwrite=True)


def _paid(prov) -> int:
    """Requests that reached the provider in a batch."""
    return sum(len(reqs) for reqs in prov.batches.values())


def test_second_enrich_on_the_same_batch_waits_for_the_first(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    first, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    with pytest.raises(RunFailed, match="still AWAITING_BATCHES"):
        run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert _paid(prov) == 1
    assert resume_enrich(store, prov, crawler(), first.run_id)[0].state == "CLOSED"
    assert run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))[0].state == "CLOSED"
    assert _paid(prov) == 1                                         # the third run reuses the answer


class _FailingSubmit(FakeProvider):
    """The first submit fails, before reaching the provider or after (its id never recorded)."""
    def __init__(self, after: bool):
        super().__init__()
        self.after, self.failed = after, False

    def submit_batch(self, reqs, max_tokens, tag):
        if self.failed:
            return super().submit_batch(reqs, max_tokens, tag)
        self.failed = True
        if self.after:
            super().submit_batch(reqs, max_tokens, tag)
        raise ConnectionError("network down")


@pytest.mark.parametrize("after", [False, True])
def test_interrupted_submission_is_finished_by_resume_without_paying_twice(store, after):
    _param(store, "llm_batch_max_requests", 1)                      # one batch per lead
    two = ITEMS[:1] + [item("p_two", "Schwimmbad Zwei", ["Schwimmbadbauer"], phone="+43662777777",
                            website="https://poolbau-huber.at/impressum", lat=47.0, lng=15.4)]
    ctx, _ = _capture(store, two)
    prov = _FailingSubmit(after)
    ectx, s = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert ectx.state == "AWAITING_BATCHES" and "network down" in s["error"]
    ectx2, s2 = resume_enrich(store, prov, crawler(), ectx.run_id)
    sent = store.select("llm_request", {"run_id": ectx.run_id})
    assert ectx2.state == "CLOSED" and len(sent) == 2                # two leads for the model, in two batches
    assert _paid(prov) == 2                                          # each sent once
    assert not [r for r in store.select("llm_batch", {"run_id": ectx.run_id}) if r["mode"] == "DIRECT"]


def test_failure_reading_batches_is_retried_by_resume(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    ectx, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    real, calls = prov.batch_results, []

    def flaky(external_id):
        calls.append(external_id)
        if len(calls) == 1:
            raise ConnectionError("timeout")
        return real(external_id)
    prov.batch_results = flaky
    with pytest.raises(ConnectionError):
        resume_enrich(store, prov, crawler(), ectx.run_id)
    assert resume_context_state(store, ectx.run_id) == "AWAITING_BATCHES"
    assert resume_enrich(store, prov, crawler(), ectx.run_id)[0].state == "CLOSED"
    assert len(store.select("llm_response")) == 1


def resume_context_state(store, run_id):
    from leadgen.state import resume_context
    return resume_context(store, run_id).state


def test_cost_approval_without_amount_approves_nothing(store):
    _param(store, "cost_approval_threshold_usd", "0.0001", "FLOAT")
    ctx, _ = _capture(store, ITEMS[:1], approve_cost_usd=1)
    prov = FakeProvider()
    ectx, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    store.insert("biz_run_approval", [{"run_id": ectx.run_id, "approval_type": "COST", "approved_by": "boss"}])
    assert resume_enrich(store, prov, crawler(), ectx.run_id)[1]["message"] == "no COST approval yet"
    assert not prov.sent


class _FailingCapturer(FakeCapturer):
    def __init__(self, items, fail_on: int, error=ConnectionError):
        super().__init__(items)
        self.fail_on, self.error = fail_on, error

    def run(self, actor_in, max_charge_usd):
        if len(self.calls) + 1 == self.fail_on:
            self.calls.append(actor_in)
            raise self.error("Apify down")
        return super().run(actor_in, max_charge_usd)


def test_failed_capture_is_retried_paying_only_the_missing_calls(store):
    req = CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau", "Poolshop"], "ops", 20,
                         approve_stale_extract=True)
    with pytest.raises(ConnectionError):
        run_capture(store, _FailingCapturer(ITEMS, fail_on=2), req)
    failed = [r for r in store.select("pipeline_run") if r["state"] == "FAILED"][0]["run_id"]
    again = FakeCapturer(ITEMS)
    ctx, summary = run_capture(store, again, CaptureRequest(**{**req.__dict__, "retry_of": failed}))
    assert ctx.state == "CLOSED" and summary["found"] == 6
    assert [c["searchStringsArray"] for c in again.calls] == [["Poolshop"]]          # only the call that failed
    log = store.select("search_query_log", {"run_id": ctx.run_id})
    assert sorted(r["cost_usd"] for r in log) == [0.0, 0.25]
    with pytest.raises(ValueError, match="only a FAILED or CANCELLED capture"):
        run_capture(store, again, CaptureRequest(**{**req.__dict__, "retry_of": ctx.run_id}))


def test_interrupted_capture_fails_and_frees_its_areas(store):
    req = CaptureRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau"], "ops", 20, approve_stale_extract=True)
    with pytest.raises(KeyboardInterrupt):
        run_capture(store, _FailingCapturer(ITEMS, fail_on=1, error=KeyboardInterrupt), req)
    assert [r["state"] for r in store.select("pipeline_run")][-1] == "FAILED"
    assert run_capture(store, FakeCapturer(ITEMS), req)[0].state == "CLOSED"      # area not locked


def test_cancel_frees_a_stuck_enrich(store):
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    ectx, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    res = maintenance.cancel_run(store, ectx.run_id, "ops")
    assert res["was"] == "AWAITING_BATCHES" and res["batches_left_at_provider"] == ["msgbatch_1"]
    with pytest.raises(ValueError, match="already CANCELLED"):
        maintenance.cancel_run(store, ectx.run_id, "ops")
    assert run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))[0].state == "CLOSED"


def test_reopening_an_already_customer_rejection_undoes_the_correction(store):
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    bid = to_review(store, ctx.capture_batch_id)[0]
    store.advance(seconds=1)
    reject(store, ctx.capture_batch_id, bid, "ALREADY_CUSTOMER", "ops", customer_code="C100")
    _capture(store, ITEMS[:1])                                       # the next run stores the correction
    assert bid not in to_review(store, ctx.capture_batch_id)
    store.advance(seconds=1)
    maintenance.reopen(store, ctx.capture_batch_id, bid, "ops")      # a mistake: back To review
    assert bid in to_review(store, ctx.capture_batch_id)
    store.advance(seconds=1)
    reject(store, ctx.capture_batch_id, bid, "ALREADY_CUSTOMER", "ops", customer_code="C100")
    store.advance(seconds=1)
    _capture(store, ITEMS[:1])                                       # rejected again: customer again
    from leadgen.steps.common import deciding_matches
    assert deciding_matches(store, "AT", {bid})[bid]["outcome"] == "CUSTOMER"


def test_duplicate_rejection_merges_without_excluding_the_survivor_and_reopen_undoes_it(store):
    from leadgen.state import aliases
    two = ITEMS[:1] + [item("p_two", "Schwimmbad Zwei", ["Schwimmbadbauer"], phone="+43662777777",
                            website="https://poolbau-huber.at/impressum", lat=47.0, lng=15.4)]
    ctx, _ = _capture(store, two)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    a, b = to_review(store, ctx.capture_batch_id)
    store.advance(seconds=1)
    reject(store, ctx.capture_batch_id, a, "DUPLICATE", "ops", duplicate_of=b)
    store.advance(seconds=1)
    _capture(store, ITEMS[:1])                                       # the next run merges a into b
    assert aliases(store) == {a: b}
    assert current_validations(store, "AT", "POOL_SPECIALIST").get(b, {}).get("decision", "Pending") == "Pending"  # b untouched
    assert to_review(store, ctx.capture_batch_id) == [b]             # a is gone, b still to review
    store.advance(seconds=1)
    maintenance.reopen(store, ctx.capture_batch_id, a, "ops")        # a mistake: split them again
    assert aliases(store) == {}
    assert to_review(store, ctx.capture_batch_id) == sorted([a, b])
    store.advance(seconds=1)
    reject(store, ctx.capture_batch_id, a, "DUPLICATE", "ops", duplicate_of=b)
    store.advance(seconds=1)
    _capture(store, ITEMS[:1])                                       # rejected again: merged again
    assert aliases(store) == {a: b}


def test_a_lead_exported_before_a_merge_is_not_exported_again(store, tmp_path):
    from leadgen.state import published_ids
    two = ITEMS[:1] + [item("p_two", "Schwimmbad Zwei", ["Schwimmbadbauer"], phone="+43662777777",
                            website="https://poolbau-huber.at/impressum", lat=47.0, lng=15.4)]
    ctx, _ = _capture(store, two)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    a, b = to_review(store, ctx.capture_batch_id)
    approve_rest(store, ctx.capture_batch_id, "ops", visible=[a])
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert xs["exported"] == 1
    confirm(store, xs["export_id"], "UPLOADED", "ops")
    store.advance(seconds=1)
    store.insert("business_identity_out", [{"kind": "ALIAS", "business_id": a, "other_business_id": b,
                                            "reason": "SAME_PHONE", "run_id": "t"}])   # a later capture merges them
    assert b in published_ids(store, "AT")
    assert run_export(store, ctx.capture_batch_id, "ops", tmp_path)[1]["exported"] == 0


# --------------------------------------------------------------------------- second check (TWP, 30-11-2026)
class FakeChecker:
    name = "FAKE"

    def __init__(self, no=(), fail=False, model="fake-small"):
        self.no, self.fail, self.sent, self.model = set(no), fail, [], model

    def send_direct(self, reqs, max_tokens, concurrency):
        out = []
        for r in reqs:
            self.sent.append(r)
            bid = int(r.custom_id.split("_")[0][1:])
            text = "not json" if self.fail else json.dumps(
                {"verdict": "NO" if bid in self.no else "YES", "reason": "Sells garden furniture."})
            out.append(LLMResult(r.custom_id, "SUCCEEDED", text=text, stop_reason="end_turn",
                                 input_tokens=500, output_tokens=50))
        return out


def _web(store):
    return {r["business_id"]: r for r in latest(store.select("web_validation_out"), ("business_id",), by="enriched_at").values()}


def test_second_check_turns_a_no_into_not_valid_and_keeps_a_yes(store, tmp_path):
    _customers(store, tmp_path)
    ctx, _ = _capture(store)
    first = FakeChecker()
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"), None, first)
    valid = [b for b, r in _web(store).items() if r["validation"] == "VALID"]
    assert valid and len(first.sent) == len(valid)                    # only VALID leads are checked
    assert all("CANDIDATE CUSTOMERS" not in r.user and "WEBSITE CONTENT" in r.user for r in first.sent)

    no = valid[0]
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True),
               None, FakeChecker(no={no}, model="fake-small-2"))    # another model: not reused
    web = _web(store)
    assert web[no]["validation"] == "NOT_VALID" and web[no]["company_type"] is None
    assert web[no]["validation_reason_text"] == "Second check: Sells garden furniture."
    assert all(web[b]["validation"] == "VALID" for b in valid[1:])


def test_second_check_covers_review_with_content_and_never_upgrades(store, tmp_path):
    _customers(store, tmp_path)
    ctx, _ = _capture(store)
    review = FakeProvider(default=answer(validation="REVIEW", company_type="WEAK_UNVERIFIED"))
    checker = FakeChecker()
    run_enrich(store, review, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"), None, checker)
    web = _web(store)
    checked = {int(r.custom_id.split("_")[0][1:]) for r in checker.sent}
    with_content = {b for b, r in web.items() if r["validation"] == "REVIEW" and r["crawl_status"] != "NO_WEBSITE"}
    assert with_content and checked == with_content                   # REVIEW with a website: checked
    assert all(web[b]["validation"] == "REVIEW" for b in checked)      # a YES never makes it VALID
    assert all(b not in checked for b, r in web.items() if r["review_reason"] == "NO_WEBSITE")

    no = sorted(checked)[0]
    run_enrich(store, review, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True),
               None, FakeChecker(no={no}, model="fake-small-2"))
    assert _web(store)[no]["validation"] == "NOT_VALID"


def test_second_check_answers_are_reused(store, tmp_path):
    _customers(store, tmp_path)
    ctx, _ = _capture(store)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"), None, FakeChecker())
    again = FakeChecker()
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops", reread=True), None, again)
    assert again.sent == []


def test_second_check_failure_leaves_the_lead_valid_with_a_warning(store, tmp_path):
    _customers(store, tmp_path)
    ctx, _ = _capture(store)
    bad = FakeChecker(fail=True)
    ectx, _ = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"), None, bad)
    valid = [b for b, r in _web(store).items() if r["validation"] == "VALID"]
    assert valid and len(bad.sent) == 2 * len(valid)                  # one retry
    assert any("second check failed" in line for line in ectx.log)



def test_poll_picks_runs_waiting_for_batches_and_not_approved_ones(store):
    from leadgen.runs import to_continue
    _threshold(store, 0.1)
    ctx, _ = _capture(store, ITEMS[:1])
    assert ctx.state == "NEEDS_APPROVAL" and to_continue(store) == []        # waits for a person
    store.insert("biz_run_approval", [{"run_id": ctx.run_id, "approval_type": "COST", "approved_amount_usd": 0.14,
                                       "approved_by": "boss"}])
    assert to_continue(store) == []                                          # approved: `resume` continues it, not poll
    assert resume_capture(store, FakeCapturer(ITEMS[:1]), ctx.run_id)[0].state == "CLOSED"
    _threshold(store, 100)
    ectx, _ = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert [(r["run_id"], r["state"]) for r in to_continue(store)] == [(ectx.run_id, "AWAITING_BATCHES")]



def _complete(store, mode="DIRECT", request_id=None):
    from leadgen.steps import complete
    eng = complete.Engine(FakeCapturer(ITEMS[:1]), FakeProvider(), crawler())
    ctx, s = complete.start(store, eng, complete.CompleteRequest("AT", "POOL_SPECIALIST", ["AT-501"], ["Poolbau"],
                                                                "sales.ops", 20, llm_mode=mode, request_id=request_id))
    return eng, ctx, s


def _states(store, run_id):
    return [r["state"] for r in sorted(store.select("pipeline_run", {"run_id": run_id}), key=lambda r: r["inserted_at"])]


def test_complete_run_waits_once_for_its_approval_then_runs_both_phases(store):
    from leadgen.runs import to_continue
    from leadgen.steps import complete
    _threshold(store, 0.1)
    eng, ctx, s = _complete(store)
    assert ctx.state == "NEEDS_APPROVAL" and not eng.capturer.calls            # nothing spent yet
    assert "approve-extract" in s["needs_approval"] and "approve-cost" in s["needs_approval"]
    est = s["estimate_usd"]                                                    # Apify + model, one figure
    store.insert("biz_run_approval", [
        {"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT", "approved_by": "boss"},
        {"run_id": ctx.run_id, "approval_type": "COST", "approved_amount_usd": est, "approved_by": "boss"}])
    assert to_continue(store) == []                                            # approved: `resume` continues it
    ctx2, s2 = complete.advance(store, eng, ctx.run_id)
    assert ctx2.state == "CLOSED" and eng.capturer.calls
    assert _states(store, ctx.run_id) == ["REQUESTED", "SNAPSHOT_FROZEN", "NEEDS_APPROVAL", "PHASE_A_RUNNING",
                                          "PHASE_B_RUNNING", "CLOSED"]
    kids = complete._children(store, ctx.run_id)                               # its capture and enrichment
    assert {k: v["state"] for k, v in kids.items()} == {"CAPTURE": "CLOSED", "ENRICH": "CLOSED"}
    assert to_continue(store) == []                                            # nothing left for poll


def test_complete_run_in_batch_mode_waits_for_the_batches(store):
    from leadgen.steps import complete
    _threshold(store, 0.1)
    eng, ctx, s = _complete(store, mode="BATCH")
    store.insert("biz_run_approval", [
        {"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT", "approved_by": "boss"},
        {"run_id": ctx.run_id, "approval_type": "COST", "approved_amount_usd": s["estimate_usd"],
         "approved_by": "boss"}])
    assert complete.advance(store, eng, ctx.run_id)[0].state == "AWAITING_BATCHES"
    assert complete.advance(store, eng, ctx.run_id, batches=False)[0].state == "AWAITING_BATCHES"
    assert complete.advance(store, eng, ctx.run_id)[0].state == "CLOSED"


def test_a_complete_request_is_launched_once(store):
    from leadgen.runs import new_requests
    store.insert("biz_run_request", [{"run_type": "COMPLETE", "request_id": "00000000-0000-0000-0000-000000000001",
                                      "country": "AT", "profile": "POOL_SPECIALIST", "search_terms": ["Poolbau"],
                                      "area_ids": ["AT-501"], "llm_mode": "DIRECT", "requested_by": "ops"}])
    req = new_requests(store)
    assert [r["request_id"] for r in req] == ["00000000-0000-0000-0000-000000000001"]
    _complete(store, request_id=req[0]["request_id"])
    assert new_requests(store) == []



def test_a_score_only_request_closes_through_the_states_of_dt_9_2(store):
    import importlib.util
    from leadgen.runs import new_requests
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    store.insert("biz_run_request", [{"run_type": "SCORE_ONLY", "request_id": "00000000-0000-0000-0000-000000000002",
                                      "country": "AT", "profile": "POOL_SPECIALIST", "llm_mode": "AUTO",
                                      "requested_by": "ops"}])
    with cli.runs.launched_from("CLI", force=True):                  # a poll on a laptop: the request is Intelek's
        out = cli._launch(store, new_requests(store)[0])
    states = [r["state"] for r in store.select("pipeline_run", {"run_id": out["run_id"]})]
    assert states == ["REQUESTED", "SNAPSHOT_FROZEN", "RUNNING", "CLOSED"] and new_requests(store) == []
    assert {r["launched_from"] for r in store.select("pipeline_run", {"run_id": out["run_id"]})} == {"INTELEK"}


def test_an_enrich_request_enriches_the_marked_batches_without_the_excluded_leads(store):
    """The client's (16-12-2026): a capture leaves one row per batch in biz_capture_batch with enrich = No; an ENRICH
    request, without a batch, processes every batch marked Yes of its country and profile except the leads Sales Ops
    excluded; each lead keeps its own row in biz_lead_validation, where it is decided."""
    from leadgen.runs import new_requests
    from leadgen.steps.enrich import EnrichRequest, select_leads
    ctx, cap = _capture(store, ITEMS)
    rows = store.select("biz_lead_validation", {"capture_batch_id": ctx.capture_batch_id})
    assert len(rows) == cap["pending_enrichment"] >= 2
    assert {(r["decision"], r["enrich"]) for r in rows} == {("Pending", "No")}
    captured = store.select("capture_batch", {"capture_batch_id": ctx.capture_batch_id})[0]["captured_at"]
    assert {r["captured_at"] for r in rows} == {captured.replace(microsecond=0)}                          # the batch's date
    # what Sales Ops needs to recognise the lead, as lgn_v_lead shows it (the client's, 15-12-2026)
    assert ("Poolbau Huber", "+43662123456", "https://poolbau-huber.at", "Salzburg", "Salzburg(Stadt)") in \
        {(r["name"], r["phone"], r["website"], r["region"], r["subregion"]) for r in rows}
    assert "AT - Salzburg - Salzburg(Stadt)" in {r["country_region_subregion"] for r in rows}
    # estimated cost and time of enriching each one: 0 without a website of its own
    assert {(bool(r["website"]), r["estimated_cost_usd"], r["estimated_seconds"]) for r in rows} == \
        {(True, 0.04, 35), (False, 0.0, 0)}
    [batch] = store.select("biz_capture_batch")
    assert (batch["capture_batch_id"], batch["enrich"], batch["country_region_subregion"]) == \
        (ctx.capture_batch_id, "No", "AT - Salzburg - Salzburg(Stadt)")
    assert (batch["country"], batch["region"], batch["subregion"]) == ("AT", "Salzburg", "Salzburg(Stadt)")
    assert batch["captured_at"] == captured.replace(microsecond=0)
    assert (batch["leads_to_enrich"], batch["estimated_cost_usd"], batch["estimated_seconds"]) == \
        (len(rows), round(sum(r["estimated_cost_usd"] for r in rows), 2), sum(r["estimated_seconds"] for r in rows))
    ectx = RunContext(store, "r", "ENRICH", "AT", "POOL_SPECIALIST", "ops")
    marked_only = EnrichRequest(None, "ops", only_marked=True, country="AT", profile="POOL_SPECIALIST")
    assert select_leads(ectx, ectx.config(), marked_only) == ([], [])             # nothing marked yet
    store.update("biz_capture_batch", batch["row"], {"enrich": "Yes"})            # Intelek edits in place
    store.insert("biz_run_request", [{"run_type": "ENRICH", "request_id": "00000000-0000-0000-0000-000000000003",
                                      "country": "AT", "profile": "POOL_SPECIALIST", "llm_mode": "DIRECT",
                                      "requested_by": "ops"}])
    req = new_requests(store)
    assert len(req) == 1
    assert set(select_leads(ectx, ectx.config(), marked_only)[0]) == {r["business_id"] for r in rows}
    out = rows[1]["business_id"]
    store.update("biz_lead_validation", rows[1]["row"], {"decision": "Rejected", "exclusion_reason": "NOT_VALID"})
    wanted = {r["business_id"] for r in rows} - {out}
    assert set(select_leads(ectx, ectx.config(), marked_only)[0]) == wanted       # the excluded one is not paid for
    store.advance(seconds=1)
    ctx2, _ = _capture(store, ITEMS)                                              # found again in a new batch
    again = {r["business_id"] for r in store.select("biz_lead_validation", {"capture_batch_id": ctx2.capture_batch_id})}
    assert out not in again                                                       # its exclusion stands
    with pytest.raises(ValueError, match="capture batch"):
        run_enrich(store, FakeProvider(), None, EnrichRequest(None, "ops"))         # no batch, not only the marked
    rctx, rs = run_enrich(store, FakeProvider(), crawler(), marked_only)          # the run itself, no batch
    assert (rctx.state, rctx.capture_batch_id) == ("CLOSED", None)
    assert {r["business_id"] for r in store.select("web_validation_out", {"run_id": rctx.run_id})} == wanted
    vals = current_validations(store, "AT", "POOL_SPECIALIST")
    assert {b for b, r in vals.items() if r["enrich"] == "Enriched"} == wanted == \
        {b for b, r in vals.items() if r["enriched_at"]}                          # which leads, and when
    # both batches have nothing left to enrich, the one not marked too: the same leads
    assert {r["enrich"] for r in store.select("biz_capture_batch")} == {"Enriched"}
    assert select_leads(ectx, ectx.config(), marked_only) == ([], [])             # done: nothing marked Yes
    store.advance(seconds=1)
    _capture(store, ITEMS)                                                        # found again, all analysed
    assert (store.select("biz_capture_batch")[-1]["leads_to_enrich"], store.select("biz_capture_batch")[-1]["enrich"]) == \
        (0, "Enriched")
    reopen(store, ctx.capture_batch_id, out, "ops")                               # wanted after all: its batch again
    store.update("biz_capture_batch", batch["row"], {"enrich": "Yes"})
    assert select_leads(ectx, ectx.config(), marked_only) == ([out], sorted(wanted))


def test_a_batch_without_leads_to_enrich_says_so(store):
    """Nothing to enrich (the client's, 16-12-2026): from the capture, or after Enrich if Sales Ops excluded them all."""
    _capture(store, [ITEMS[1]])                                                   # a hotel: the filter takes it out
    assert store.select("biz_capture_batch")[0]["enrich"] == "Nothing to enrich"
    ctx, _ = _capture(store, ITEMS)
    batch = store.select("biz_capture_batch")[1]
    assert batch["enrich"] == "No"
    for r in store.select("biz_lead_validation", {"capture_batch_id": ctx.capture_batch_id}):
        store.update("biz_lead_validation", r["row"], {"decision": "Rejected", "exclusion_reason": "NOT_VALID"})
    store.update("biz_capture_batch", batch["row"], {"enrich": "Yes"})
    ectx, _ = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(None, "ops", only_marked=True, country="AT",
                                                                         profile="POOL_SPECIALIST"))
    assert ectx.state == "CLOSED" and not store.select("web_validation_out")
    assert [r["enrich"] for r in store.select("biz_capture_batch")] == ["Nothing to enrich"] * 2


def test_approving_rejecting_and_reopening_change_the_row_of_the_lead(store):
    """One row per lead (found 16-12-2026): approving, rejecting or reopening changes it, and it stays Enriched."""
    ctx, _ = _capture(store, ITEMS)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    mark = lambda b: (lambda r: (r["decision"], r["enrich"]))(current_validations(store, "AT", "POOL_SPECIALIST")[b])  # noqa: E731
    store.advance(seconds=1)
    ids = to_review(store, ctx.capture_batch_id)
    assert ids and approve_rest(store, ctx.capture_batch_id, "ops") == len(ids)
    assert mark(ids[0]) == ("Approved", "Enriched")
    store.advance(seconds=1)
    reopen(store, ctx.capture_batch_id, ids[0], "ops")
    assert mark(ids[0]) == ("Pending", "Enriched")
    store.advance(seconds=1)
    reject(store, ctx.capture_batch_id, ids[0], "NOT_VALID", "ops")
    assert mark(ids[0]) == ("Rejected", "Enriched")
    reopen(store, ctx.capture_batch_id, ids[0], "boss")
    [row] = store.select("biz_lead_validation", {"business_id": ids[0]})
    assert (row["decision"], row["exclusion_reason"], row["reviewed_by"], row["enrich"]) == ("Pending", None, "boss", "Enriched")
    n = [r["business_id"] for r in store.select("biz_lead_validation")]
    assert len(n) == len(set(n))
    store.tables["biz_lead_validation"].remove(next(r for r in store.tables["biz_lead_validation"]
                                                    if r["business_id"] == ids[0]))
    reject(store, ctx.capture_batch_id, ids[0], "NOT_VALID", "ops")               # a lead without a row gets one
    assert mark(ids[0]) == ("Rejected", "Enriched")


def test_the_engine_marks_auto_excluded_and_it_is_never_exported(store, tmp_path):
    """Excluded in … (the client's, 17-12-2026; by phase, ours, 24-12-2026) only over Pending; a lead approved by mistake
    after it is not exported."""
    from leadgen.steps.common import mark_auto_excluded
    ctx, _ = _capture(store, ITEMS)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    a, b = sorted(current_validations(store, "AT", "POOL_SPECIALIST"))[:2]
    row = lambda x: current_validations(store, "AT", "POOL_SPECIALIST")[x]                           # noqa: E731
    sync = lambda: mark_auto_excluded(store, "AT", "POOL_SPECIALIST")                                # noqa: E731
    assert row(a)["decision"] == row(b)["decision"] == "Pending"
    web = {r["business_id"]: r for r in store.tables["web_validation_out"]}
    was = web[a]["validation"]
    web[a]["validation"] = "NOT_VALID"
    sync()
    assert (row(a)["decision"], row(b)["decision"]) == ("Excluded in enrichment", "Pending")
    assert row(a)["exclusion_reason"] == "Website check: not valid"                                 # why, in words
    assert all(v.get("exclusion_reason") for v in current_validations(store, "AT", "POOL_SPECIALIST").values()
               if v["decision"] in ENGINE_EXCLUDED)
    assert maintenance.record_validated(store, "AT", "POOL_SPECIALIST", "r") == 0                    # not a decision
    assert approve_rest(store, ctx.capture_batch_id, "ops") == 2 and row(a)["decision"] == "Excluded in enrichment"
    web[a]["validation"] = was                                                                       # valid after all
    sync()
    assert row(a)["decision"] == "Pending" and row(a)["exclusion_reason"] is None
    for r in web.values():
        r["validation"] = "NOT_VALID"
    store.update("biz_lead_validation", row(a)["row"], {"decision": "Approved"})
    sync()
    assert row(a)["decision"] == row(b)["decision"] == "Approved"                                    # theirs: not touched
    assert run_export(store, ctx.capture_batch_id, "ops", tmp_path)[1]["exported"] == 0


def test_the_phase_of_an_exclusion_is_the_gate_s(store):
    """Excluded in capture / enrichment / validation by the first gate (ours, 24-12-2026): a customer match by the pass
    that found it; the first gate decides, also when a later one excludes the lead too."""
    from leadgen.steps.common import exclusion_phase, mark_auto_excluded
    assert [exclusion_phase(g, None) for g in ("TITLE_RULE", "CLOSED", "PREVIOUSLY_EXCLUDED", "NOT_VALID",
                                               "SALESFORCE_EXCLUSION")] == ["CAPTURE", "CAPTURE", "VALIDATION", "ENRICH",
                                                                            "VALIDATION"]
    assert [exclusion_phase("CUSTOMER_MATCH", {"match_pass": p}) for p in MATCH_PASSES] == \
        ["CAPTURE", "ENRICH", "VALIDATION", "VALIDATION"]
    ctx, _ = _capture(store, ITEMS)
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    a, b = sorted(current_validations(store, "AT", "POOL_SPECIALIST"))[:2]
    row = lambda x: current_validations(store, "AT", "POOL_SPECIALIST")[x]                           # noqa: E731
    customer = lambda x, p: {"run_id": "t", "business_id": x, "country": "AT", "match_pass": p,     # noqa: E731
                             "origin": "AUTO", "outcome": "CUSTOMER", "signal": "VAT"}
    next(r for r in store.tables["web_validation_out"] if r["business_id"] == a)["validation"] = "NOT_VALID"
    store.insert("customer_match_out", [customer(b, "CAPTURE")])
    mark_auto_excluded(store, "AT", "POOL_SPECIALIST")
    assert (row(a)["decision"], row(b)["decision"]) == ("Excluded in enrichment", "Excluded in capture")
    store.insert("customer_match_out", [customer(a, "REMATCH")])       # the customer match comes before the website
    mark_auto_excluded(store, "AT", "POOL_SPECIALIST")
    assert row(a)["decision"] == "Excluded in validation" and row(a)["exclusion_reason"] == "Already a customer"


def test_a_marked_batch_with_a_lead_left_keeps_its_mark(store):
    from leadgen.steps.enrich import EnrichRequest
    ctx, _ = _capture(store, ITEMS)
    [batch] = store.select("biz_capture_batch")
    store.update("biz_capture_batch", batch["row"], {"enrich": "Yes"})
    req = EnrichRequest(None, "ops", only_marked=True, country="AT", profile="POOL_SPECIALIST", max_leads=1)
    run_enrich(store, FakeProvider(), crawler(), req)
    assert store.select("biz_capture_batch")[0]["enrich"] == "Yes"
    req.max_leads = None
    run_enrich(store, FakeProvider(), crawler(), req)
    assert store.select("biz_capture_batch")[0]["enrich"] == "Enriched"


def test_the_enrich_task_of_intelek_enriches_the_marked_batches_of_each_country(store, monkeypatch):
    """Intelek's task calls leadgen.enrich(): one run of the marked batches (val_enrich = Yes) per country with marks."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    calls = []
    monkeypatch.setattr(cli, "store", lambda: store)
    monkeypatch.setattr(cli, "_credentials", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_start_enrich", lambda st, batch, by, mode, **k: calls.append((batch, k)) or {"state": "CLOSED"})
    assert cli.enrich() == [{"message": "no batch marked Yes"}] and calls == []
    ctx, _ = _capture(store, ITEMS)
    row = store.select("biz_capture_batch", {"capture_batch_id": ctx.capture_batch_id})[0]
    store.update("biz_capture_batch", row["row"], {"enrich": "Yes"})
    assert cli.enrich() == [{"country": "AT", "state": "CLOSED"}]
    assert calls == [(None, {"only_marked": True, "country": "AT", "profile": "POOL_SPECIALIST"})]


def test_the_capture_task_of_intelek_takes_only_country_region_and_subregion(store, monkeypatch):
    """Intelek's task calls leadgen.capture(): the subregion by its name, the rest from the configuration. It stops
    before the enrichment (the client's, 16-12-2026): its leads wait for Sales Ops's mark."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, "store", lambda: store)
    monkeypatch.setattr(cli, "_credentials", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_capturer", lambda cfg: FakeCapturer(ITEMS))
    cfg = RunContext(store, "", "", "AT", "POOL_SPECIALIST", "").config()
    area = next(a for a in cfg.search_areas().values() if a["area_id"] == "AT-501")
    terms = [t["term"] for t in cfg.search_terms() if int(t.get("preselected") or 0) == 1]
    out = cli.capture("AT", area["region_name"], area["area_name"].upper(), by="ops")
    assert out["area_id"] == "AT-501" and out["state"] == "NEEDS_APPROVAL"          # no customer extract
    req = json.loads(store.select("pipeline_run", {"run_id": out["run_id"], "state": "REQUESTED"})[0]["request_json"])
    assert (req["area_ids"], req["terms"], req["subdivide"]) == (["AT-501"], terms, False) and terms
    assert req["max_places_per_search"] == cfg.param("default_max_places_per_search")
    store.insert("biz_run_approval", [{"run_id": out["run_id"], "approval_type": t, "approved_by": "ops",
                                       "approved_amount_usd": 100.0} for t in ("STALE_CUSTOMER_EXTRACT", "COST")])
    assert cli.poll_once(store) == []                                 # poll leaves it: `resume` carries it on
    cli._resume(store, latest(store.select("pipeline_run"), ("run_id",))[(out["run_id"],)])
    run = latest(store.select("pipeline_run"), ("run_id",))
    assert [(r["run_type"], r["state"]) for r in run.values()] == [("CAPTURE", "CLOSED")]   # and no enrichment
    # launched from Intelek, resumed from anywhere: every row of the run, its batch and the batch's row say INTELEK
    assert {r["launched_from"] for r in store.select("pipeline_run", {"run_id": out["run_id"]})} == {"INTELEK"}
    assert [b["launched_from"] for t in ("capture_batch", "biz_capture_batch") for b in store.select(t)] == ["INTELEK"] * 2
    marks = store.select("biz_lead_validation")
    assert marks and {m["enrich"] for m in marks} == {"No"} and not store.select("web_validation_out")
    with pytest.raises(ValueError, match="not an active subregion"):
        cli.capture("AT", "Wien", area["area_name"])                     # not in that region


def test_save_validation_approves_the_pending_leads_of_every_batch(store, monkeypatch):
    """Intelek's Save Validation takes no batch (the client's, 15-12-2026): approve-rest on every capture batch."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, "store", lambda: store)
    monkeypatch.setattr(cli, "_credentials", lambda *a, **k: None)
    seen = []
    monkeypatch.setattr("leadgen.steps.maintenance.approve_rest", lambda st, b, by: seen.append(b) or (2 if b == "cb_1" else 0))
    store.insert("capture_batch", [{"capture_batch_id": b, "run_id": "r", "country": "AT", "profile": "POOL_SPECIALIST",
                                    "source": "SEARCH", "snapshot_id": "s", "requested_by": "x"} for b in ("cb_1", "cb_2")])
    assert cli.save_validation(by="ops") == {"approved": 2, "by_batch": {"cb_1": 2}} and seen == ["cb_1", "cb_2"]
    run = latest(store.select("pipeline_run", {"run_type": "VALIDATION"}), ("run_id",))        # its trace
    assert [(r["state"], r["message"]) for r in run.values()] == [("CLOSED", 'approved 2 leads: {"cb_1": 2}')]
    assert {r["launched_from"] for r in run.values()} == {"INTELEK"}


def test_approve_rest_from_the_command_line_saves_one_batch(store, monkeypatch, capsys):
    """leadgen.py approve-rest --capture-batch (broken until 16-12-2026: it passed the batch as the user)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, "store", lambda: store)
    first, _ = _capture(store, [ITEMS[0]])
    second, _ = _capture(store, [ITEMS[3]])
    for c in (first, second):
        run_enrich(store, FakeProvider(), crawler(), EnrichRequest(c.capture_batch_id, "ops"))
    decided = lambda: {r["capture_batch_id"]: (r["decision"], r["reviewed_by"]) for r in store.select("biz_lead_validation")}  # noqa: E731
    ns = lambda no: argparse.Namespace(command="approve-rest", capture_batch=second.capture_batch_id, by="ops", no=no)  # noqa: E731
    assert cli.cmd(ns(True)) == 0 and {d for d, _ in decided().values()} == {"Pending"}        # only counts
    assert cli.cmd(ns(False)) == 0 and "1 leads approved" in capsys.readouterr().out
    assert decided()[first.capture_batch_id][0] == "Pending" and decided()[second.capture_batch_id] == ("Approved", "ops")
    assert [r["decision"] for r in store.select("lead_validated_out")] == ["Approved"]          # with its date
    assert {r["launched_from"] for r in store.select("pipeline_run", {"run_type": "VALIDATION"})} == {"CLI"}
    assert {r["launched_from"] for r in store.select("pipeline_run", {"run_type": "CAPTURE"})} == {None}  # not an entry point


def test_each_decision_gets_the_date_of_the_save_that_saw_it(store):
    """Intelek edits the decision in place, with no date: Save Validation dates each new or changed one, once."""
    ctx, _ = _capture(store, ITEMS)
    a, b = store.select("biz_lead_validation", {"capture_batch_id": ctx.capture_batch_id})[:2]
    save = lambda: maintenance.record_validated(store, "AT", "POOL_SPECIALIST", "r")                 # noqa: E731
    log = lambda: [(r["decision"], r["validated_at"] is not None) for r in                           # noqa: E731
                   store.select("lead_validated_out", {"business_id": a["business_id"]})]
    assert save() == 0 and log() == []                                            # all Pending
    store.update("biz_lead_validation", a["row"], {"decision": "Rejected", "exclusion_reason": "NOT_VALID"})
    assert save() == 1 and save() == 0
    store.update("biz_lead_validation", b["row"], {"decision": "Approved"})
    assert save() == 1 and log() == [("Rejected", True)]                          # the first keeps its date
    store.update("biz_lead_validation", a["row"], {"decision": "Pending"})        # reopened, then decided again
    assert save() == 0
    store.update("biz_lead_validation", a["row"], {"decision": "Rejected"})
    assert save() == 1 and log() == [("Rejected", True), ("Pending", False), ("Rejected", True)]


def test_cancelling_a_complete_run_cancels_its_steps(store):
    from leadgen.steps import complete
    _threshold(store, 0.1)
    eng, ctx, s = _complete(store, mode="BATCH")
    store.insert("biz_run_approval", [
        {"run_id": ctx.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT", "approved_by": "boss"},
        {"run_id": ctx.run_id, "approval_type": "COST", "approved_amount_usd": s["estimate_usd"],
         "approved_by": "boss"}])
    complete.advance(store, eng, ctx.run_id)
    maintenance.cancel_run(store, ctx.run_id, "boss")
    assert {k: v["state"] for k, v in complete._children(store, ctx.run_id).items()} == {"CAPTURE": "CLOSED",
                                                                                          "ENRICH": "CANCELLED"}


def test_a_final_mark_that_fails_does_not_leave_the_enrichment_collecting(store, monkeypatch):
    """A mutation that times out while marking the leads Enriched ends the run FAILED (not COLLECTING, which blocked
    every later enrichment of the batch); relaunching it reuses the answers already paid."""
    from leadgen.steps import enrich
    ctx, _ = _capture(store, ITEMS[:1])
    prov = FakeProvider()
    ectx, _ = run_enrich(store, prov, crawler(), EnrichRequest(ctx.capture_batch_id, "ops", llm_mode="BATCH"))
    assert ectx.state == "AWAITING_BATCHES"
    mark = enrich._mark_batches
    monkeypatch.setattr(enrich, "_mark_batches", lambda c: (_ for _ in ()).throw(TimeoutError("mutation timed out")))
    with pytest.raises(TimeoutError):                         # the batch is collected by poll: nothing above catches
        resume_enrich(store, prov, crawler(), ectx.run_id)
    last = max((r for r in store.select("pipeline_run") if r["run_type"] == "ENRICH"), key=lambda r: r["inserted_at"])
    assert last["state"] == "FAILED" and "mutation timed out" in last["message"]
    monkeypatch.setattr(enrich, "_mark_batches", mark)
    again = FakeProvider()
    ectx, s = run_enrich(store, again, crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert ectx.state == "CLOSED" and not again.sent and store.select("biz_capture_batch")[0]["enrich"] == "Enriched"


@pytest.mark.parametrize("bad", ["01.11.2026", "2026-13-01", "November"])
def test_an_extract_date_the_capture_cannot_read_is_refused(store, tmp_path, bad):
    f = tmp_path / "c.csv"
    f.write_text("customer_number,customer_name_original,Address,postal_code_normalized,city_normalized,country_code,"
                 "phone_normalized,vat_id_normalized,email_normalized,corporate_email_domain,Latitude,Longitude\n"
                 "C1,Huber,Weg,5020,Salzburg,AT,,,,,,\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        load_customers(store, cfg, f, "AT", "TWP_SHEET_AT", "AT", bad, "test")
    assert not store.select("upload_file")


def test_an_old_extract_date_that_cannot_be_read_counts_from_its_load():
    from datetime import datetime

    from leadgen.state import extract_age_days
    now = datetime(2026, 12, 22, 10)
    ext = {"e": {"country": "AT", "extract_date": "01.11.2026", "loaded_at": datetime(2026, 12, 20, 10)}}
    assert extract_age_days(ext, "AT", now) == 2


def test_a_business_suppressed_by_its_id_is_not_exported(store, tmp_path):
    """The id is text in biz_suppression_request (Intelek's browser rounds numbers above 2^53)."""
    assert ddl.ALL_TABLES["biz_suppression_request"].col("business_id").big_id
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    bid = store.select("biz_lead_validation")[0]["business_id"]
    store.insert("biz_suppression_request", [{"business_id": bid, "reason": "erasure", "requested_by": "intelek"}])
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    assert xs["exported"] == 0


def test_two_pollers_on_one_machine_never_run_together(store, monkeypatch, tmp_path, capsys):
    """Intelek's poll() and the command line's `poll` take the same lock (.poll.lock)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(cli, "store", lambda: store)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "_credentials", lambda *a: None)
    ns = argparse.Namespace(command="poll", loop=False)
    with cli._poll_lock() as mine:
        assert mine
        assert cli.poll() == [{"message": "a poll pass is still running"}]
        assert cli.cmd(ns) == 1 and "still running" in capsys.readouterr().err
    assert cli.cmd(ns) == 0                                   # released: the next pass runs
    # another machine (Intelek's runner) holds the lock in the database
    from leadgen import locks
    other = locks.claim(store, "poll", 3600)
    assert cli.poll() == [{"message": "a poll pass is still running on another machine"}]
    assert cli.cmd(ns) == 0 and "another machine" in capsys.readouterr().err
    locks.release(store, "poll", other)


def test_a_resumed_enrichment_keeps_its_own_model(store, monkeypatch):
    """The model is the one in the run's configuration copy, with which it was estimated and approved: a change in
    the live configuration while it waits for approval does not reach it (cancel and relaunch for that)."""
    import importlib.util

    import leadgen.llm
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    ctx, _ = _capture(store, ITEMS[:1])
    _threshold(store, 0.0001)
    ectx, s = run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    assert ectx.state == "NEEDS_APPROVAL"
    old = ectx.config().param("llm_model")
    from leadgen.seed_loader import load, typed_rows
    load(store, {"biz_cfg_run_parameter": typed_rows("biz_cfg_run_parameter", [
        {"parameter": "llm_model", "value": "another-model", "value_type": "STRING"}])}, "t", "t", "t", overwrite=True)
    store.insert("biz_run_approval", [{"run_id": ectx.run_id, "approval_type": "COST",
                                       "approved_amount_usd": s["estimate_usd"], "approved_by": "boss"}])
    used = []
    monkeypatch.setattr(leadgen.llm, "make_provider", lambda cfg, check=False: used.append(cfg.param("llm_model"))
                        or FakeProvider())
    monkeypatch.setattr(cli, "_crawler", lambda cfg: crawler())
    row = {"run_id": ectx.run_id, "run_type": "ENRICH", "country": "AT", "profile": "POOL_SPECIALIST"}
    cli._resume_enrich(store, row)
    assert used and set(used) == {old} and old != "another-model"


def test_a_lead_in_two_batches_is_paid_for_once(store, two_sites):
    """Two enrichments of different batches at once: the lead both batches found goes to the earlier run only."""
    first, _ = _capture(store, [ITEMS[0]])
    second, _ = _capture(store, TWO)                          # Huber again, and Zwei
    huber = next(v["business_id"] for v in store.select("biz_lead_validation") if v["name"] == "Poolbau Huber")
    a = FakeProvider()
    actx, _ = run_enrich(store, a, crawler(), EnrichRequest(first.capture_batch_id, "ops", llm_mode="BATCH"))
    assert actx.state == "AWAITING_BATCHES"                   # still in progress
    b = FakeProvider()
    run_enrich(store, b, crawler(), EnrichRequest(second.capture_batch_id, "ops"))
    sent_b = {int(r.custom_id.split("_")[0][1:]) for r in b.sent}
    assert huber not in sent_b and sent_b                     # Zwei only


def test_a_salesforce_discard_is_excluded_in_validation_at_once(store, tmp_path):
    """A Pending lead discarded in Salesforce (exported, then reopened in Intelek) says so as soon as the status file
    is applied, and Save Validation does not approve it again."""
    from leadgen.loaders import load_sf_status
    ctx, _ = _capture(store, ITEMS[:1])
    run_enrich(store, FakeProvider(), crawler(), EnrichRequest(ctx.capture_batch_id, "ops"))
    approve_rest(store, ctx.capture_batch_id, "ops")
    _, xs = run_export(store, ctx.capture_batch_id, "ops", tmp_path)
    confirm(store, xs["export_id"], "UPLOADED", "sales.ops")
    v = store.select("biz_lead_validation")[0]
    bid = v["business_id"]
    store.update("biz_lead_validation", v["row"], {"decision": "Pending"})          # reopened in Intelek
    sf = tmp_path / "lgn_sf_status_202612.csv"
    sf.write_text("Lead code,Salesforce ID,Company,Status,Status month,Subregion code,Discard reason\n"
                  f"AT-{bid},00Q1,Huber,Discarded,2026-12,501,Not interested\n", encoding="utf-8")
    cfg = RunContext(store, "t", "LOAD", "AT", "POOL_SPECIALIST", "t").config()
    load_sf_status(store, cfg, sf, "sales.ops")
    apply_sf_status(store, "AT")
    assert store.select("biz_lead_validation")[0]["decision"] == "Excluded in validation"
    assert approve_rest(store, ctx.capture_batch_id, "ops") == 0
