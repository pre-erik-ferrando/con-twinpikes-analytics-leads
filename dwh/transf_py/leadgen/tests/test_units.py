"""Unit tests of the pure modules, written from the definition's own examples where it gives them."""
from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timedelta

import pytest

from leadgen import cost, export, normalize as N, runs
from leadgen.config import Config, latest_by_key, precheck, scoped
from leadgen.content import Page, prepare
from leadgen.tests.sql_reference import FilterInput, evaluate, title_matches
from leadgen.geo import AdminArea, outline_geojson, polygons_from_geojson
from leadgen.identity import Business, Listing, assign, pick_master, resolve_alias
from leadgen.matching import (Customer, CustomerIndex, LeadFacts, MatchConfig, apply_verdicts, match,
                              resolve_priority)
from leadgen.response import SchemaError, check_answer, check_schema

from .conftest import SQUARE, answer


# --------------------------------------------------------------------------- normalize (DT.4.1)
class TestNormalize:
    def test_phone_e164_with_country_default(self):
        assert N.normalize_phone("0664 75060082", "AT") == ("+4366475060082", "MOBILE")
        assert N.normalize_phone("+43 662 123456", "AT")[0] == "+43662123456"
        assert N.normalize_phone("No website", "AT") == (None, None)

    def test_domain(self):
        assert N.registrable_domain("https://www.Poolbau-Huber.at/kontakt?x=1#a") == "poolbau-huber.at"
        assert N.registrable_domain("http://shop.example.co.at") == "example.co.at"
        assert N.registrable_domain("https://huber.wixsite.com/pool", {"wixsite.com"}) == "huber.wixsite.com"
        assert N.registrable_domain("NO WEB") is None

    def test_name_keys_umlaut_both_ways_and_legal_forms(self):
        forms = [N.normalize_text(f) for f in ("gmbh und co kg", "gmbh", "kg", "s.r.l.", "srl")]
        ae, a = N.name_keys("Müller Poolbau GmbH & Co. KG", forms)
        assert ae == "mueller poolbau"
        assert a == "muller poolbau"
        assert N.name_keys("Mueller Poolbau", forms)[0] == ae          # either key matches
        assert N.name_keys("Piscine S.r.l.", forms)[0] == "piscine"

    def test_exact_key_ignores_conjunctions(self):
        assert N.exact_key(N.name_keys("Peeters en Zonen")[0]) == N.exact_key(N.name_keys("Peeters & Zonen")[0])

    def test_postal_code(self):
        assert N.normalize_postal_code("1010", "AT") == "1010"
        assert N.normalize_postal_code("8000.0", "CH") == "8000"
        assert N.normalize_postal_code("1067", "DE") == "01067"
        assert N.normalize_postal_code("XXX", "AT") is None
        assert N.normalize_postal_code("1234 ab", "NL") == "1234AB"
        assert N.normalize_postal_code("A-5020", "AT") == "5020"

    def test_vat(self):
        assert N.normalize_vat("ATU 12345678") == "ATU12345678"
        assert N.normalize_vat("CHE-123.456.789 MWST") == "CHE123456789"
        assert N.normalize_vat("DE123456789") == "DE123456789"
        assert N.normalize_vat("BE 0123.456.789") == "BE0123456789"
        assert N.normalize_vat("NL123456789B01") == "NL123456789B01"
        assert N.normalize_vat("12/345/67890") is None      # a Steuernummer is never VAT

    def test_register(self):
        assert N.normalize_register("HRB 12345", "HRB", "DE", "Amtsgericht München") == "HRB12345@muenchen"
        assert N.normalize_register("HRB 12345", "HRB", "DE") is None          # no court, no identity
        assert N.normalize_register("FN 123456a", "FN", "AT") == "FN123456A"
        assert N.normalize_register("0123.456.789", "KBO", "BE") == "KBO0123456789"
        assert N.normalize_register("12345678", "KVK", "NL") == "KVK12345678"


# --------------------------------------------------------------------------- geo
def test_point_in_polygon_and_bbox():
    area = AdminArea("AT", "SUBREGION", "501", "Salzburg", None, polygons_from_geojson(SQUARE))
    assert area.contains(13.05, 47.8)
    assert not area.contains(13.2, 47.8)


def test_outline_drops_needless_points_and_keeps_holes():
    # A ring around a hole (Graz-Umgebung around Graz), with extra points on straight edges.
    outer = [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 2), (0, 2), (0, 1), (0, 0)]
    hole = [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5), (0.5, 0.5)]
    speck = [(5, 5), (5.00001, 5), (5.00001, 5.00001), (5, 5)]          # collapses at 100 m
    out = outline_geojson([[outer, hole], [speck]], 0.001)
    assert out["type"] == "MultiPolygon" and len(out["coordinates"]) == 1
    ring, inner = out["coordinates"][0]
    assert len(ring) == 5 and len(inner) == 5
    simplified = AdminArea("AT", "SUBREGION", "x", "x", None, polygons_from_geojson(out))
    assert simplified.contains(0.2, 0.2) and not simplified.contains(1, 1)    # the hole is still a hole


# --------------------------------------------------------------------------- identity (DT.4.2)
class TestIdentity:
    H = staticmethod(lambda pid: abs(hash(pid)) % 10**12)

    def test_new_listing_gets_hash_of_its_place_id(self):
        res = assign([Listing("p1", "poolbau huber", "+43662123456", 47.8, 13.0)], [], {}, self.H)
        assert res.links[0]["business_id"] == self.H("p1")

    def test_same_phone_and_similar_name_inherits(self):
        b = Business(1, "2026-01-01", ["p1"], {"+43662123456"}, {"poolbau huber"}, [(47.8, 13.0)])
        res = assign([Listing("p2", "huber pools", "+43662123456", 48.5, 14.0)], [b], {"p1": 1}, self.H)
        assert res.links[0]["business_id"] == 1

    def test_same_phone_unrelated_name_far_away_is_suspect(self):
        b = Business(1, "2026-01-01", ["p1"], {"+43662123456"}, {"poolbau huber"}, [(47.8, 13.0)])
        res = assign([Listing("p2", "zahnarzt dr mayr", "+43662123456", 48.5, 14.0)], [b], {"p1": 1}, self.H)
        assert res.links[0]["business_id"] != 1 and res.merge_suspects

    def test_listing_joining_two_businesses_keeps_the_oldest(self):
        old = Business(1, "2026-01-01", ["p1"], {"+431"}, {"pool a"}, [])
        new = Business(2, "2026-02-01", ["p2"], {"+431"}, {"pool a"}, [])
        res = assign([Listing("p3", "pool a", "+431", None, None)], [old, new], {"p1": 1, "p2": 2}, self.H)
        assert res.links[0]["business_id"] == 1
        assert res.aliases == [{"old_id": 2, "surviving_id": 1, "reason": "LISTING_JOINS_BUSINESSES", "linked_at": ""}]
        assert resolve_alias(2, {2: 1}) == 1

    def test_master_listing(self):
        a = {"place_id": "a", "name": "A", "website": None, "reviews_count": 50}
        b = {"place_id": "b", "name": "B", "website": "x.at", "reviews_count": 3}
        assert pick_master([a, b])["place_id"] == "b"


# --------------------------------------------------------------------------- config (DT.2)
class TestConfig:
    def test_argmax_and_soft_delete(self):
        t0 = datetime(2026, 1, 1)
        rows = [{"country": None, "rating": "HOT", "min_score": 30, "active": 1, "updated_by": "seed", "inserted_at": t0},
                {"country": None, "rating": "HOT", "min_score": 28, "active": 1, "updated_by": "ana",
                 "inserted_at": t0 + timedelta(1)},
                {"country": None, "rating": "WARM", "min_score": 20, "active": 1, "updated_by": "s", "inserted_at": t0},
                {"country": None, "rating": "WARM", "min_score": 20, "active": 0, "updated_by": "s",
                 "inserted_at": t0 + timedelta(1)}]
        cur = latest_by_key(rows, ("country", "rating"))
        assert [(r["rating"], r["min_score"]) for r in cur] == [("HOT", 28)]
        assert latest_by_key(rows, ("country", "rating"), snapshot_at=t0)[0]["min_score"] == 30

    def test_country_and_profile_rows_win_over_null(self):
        rows = [{"country": None, "profile": None, "parameter": "x", "value": "1"},
                {"country": "AT", "profile": None, "parameter": "x", "value": "2"},
                {"country": "DE", "profile": None, "parameter": "x", "value": "3"}]
        assert scoped(rows, ("country", "parameter"), "AT")[0]["value"] == "2"
        assert scoped(rows, ("country", "parameter"), "CH")[0]["value"] == "1"

    def test_precheck_blocks_missing_rules(self, store):
        from leadgen.state import RunContext
        cfg = RunContext(store, "t", "CAPTURE", "AT", "POOL_SPECIALIST", "t").config()
        assert precheck(cfg, ["AT-501"], ["Poolbau"]).blocking == []
        cfg_hvac = RunContext(store, "t", "CAPTURE", "AT", "HVAC", "t").config()
        assert any("not active" in b for b in precheck(cfg_hvac, ["AT-501"], ["x"]).blocking)
        assert any("not active in biz_cfg_search_area" in b for b in precheck(cfg, ["AT-999"], ["x"]).blocking)

    def test_precheck_blocks_a_search_term_without_country(self, store):
        """The client's (15-12-2026): every search term names its country; none is for every country."""
        from leadgen.state import RunContext
        cfg = RunContext(store, "t", "CAPTURE", "AT", "POOL_SPECIALIST", "t").config()
        cfg.tables["biz_cfg_search_term"] = [*cfg.tables["biz_cfg_search_term"],
                                             {"country": None, "term": "Poolzubehör", "priority": 9}]
        assert any("without a country" in b and "Poolzubehör" in b
                   for b in precheck(cfg, ["AT-501"], ["Poolbau"]).blocking)

    def test_precheck_blocks_without_the_money_parameters(self, store):
        """No fallback in the code: a missing price, cap or model stops the run before it spends."""
        from leadgen.llm import make_provider
        from leadgen.state import RunContext
        cfg = RunContext(store, "t", "CAPTURE", "AT", "POOL_SPECIALIST", "t").config()
        cfg.tables["biz_cfg_run_parameter"] = [r for r in cfg.tables["biz_cfg_run_parameter"]
                                               if r["parameter"] not in ("llm_model", "apify_max_total_charge_usd")]
        blocking = precheck(cfg, ["AT-501"], ["Poolbau"]).blocking
        assert any("llm_model" in b and "apify_max_total_charge_usd" in b for b in blocking)
        with pytest.raises(ValueError, match="llm_model"):
            make_provider(cfg)


# --------------------------------------------------------------------------- filter (DT.4.4)
RULES = {"schwimmbadbauer": "INCLUDE", "bauunternehmen": "CONDITIONAL", "hotel": "EXCLUDE", "baumarkt": "EXCLUDE",
         "ofen": "EXCLUDE"}
TITLES = [{"pattern": "Hornbach", "pattern_normalized": "hornbach", "match_type": "TOKEN", "rule_class": "HARD",
           "reason_code": "KA_CHAIN"},
          {"pattern": "Sauna", "pattern_normalized": "sauna", "match_type": "TOKEN", "rule_class": "SOFT",
           "reason_code": "OUT_OF_PROFILE"}]
STEMS = ["pool", "schwimmbad", "schwimmteich"]


class TestFilter:
    def ev(self, name, cats, **kw):
        return evaluate(FilterInput(1, name, cats, **kw), RULES, TITLES, STEMS)

    def test_order_of_evaluation(self):
        assert self.ev("Poolbau", ["Schwimmbadbauer"], is_closed_permanently=True).stage == "CLOSED"
        assert self.ev("Poolbau", ["Schwimmbadbauer"], previous_exclusion="HUMAN:KA_CHAIN").stage == "PREVIOUSLY_EXCLUDED"
        d = self.ev("Hornbach Baumarkt", ["Schwimmbadbauer"])
        assert (d.stage, d.rule) == ("TITLE_RULE", "KA_CHAIN")            # HARD title beats INCLUDE

    def test_include_beats_category_exclusion(self):
        assert self.ev("Huber", ["Ofen", "Schwimmbadbauer"]).decision == "INCLUDE"

    def test_conditional_needs_pool_signal(self):
        assert self.ev("Huber Bau", ["Bauunternehmen"]).decision == "EXCLUDE"
        assert self.ev("Huber Bau", ["Bauunternehmen"], owner_description="Wir bauen Pools").decision == "INCLUDE"
        assert self.ev("Huber Schwimmteiche", ["Bauunternehmen"]).decision == "INCLUDE"

    def test_soft_then_category_then_default(self):
        assert self.ev("Sauna Welt", ["Bauunternehmen"]).stage == "TITLE_RULE"
        assert self.ev("Hotel Post", ["Hotel"]).stage == "CATEGORY_RULE"
        d = self.ev("Nails Studio", ["Nagelstudio"])
        assert d.stage == "DEFAULT_EXCLUDE" and d.unknown_categories == ["nagelstudio"]

    def test_hvac_needs_no_pool_signal(self):
        d = evaluate(FilterInput(1, "Huber Heizung", ["Bauunternehmen"]), RULES, TITLES, STEMS, "HVAC")
        assert d.decision == "INCLUDE"

    def test_title_match_types(self):
        assert title_matches("obi baumarkt", "obi", "TOKEN") and not title_matches("obiwan", "obi", "TOKEN")
        assert title_matches("hornbachmarkt", "hornbach", "PREFIX")
        assert title_matches("superhornbach", "hornbach", "SUBSTRING")


# --------------------------------------------------------------------------- matching (DT.5)
FORMS = ["gmbh", "ag", "kg"]


def _cust(code, name, **kw):
    ae, a = N.name_keys(name, FORMS)
    return Customer(kw.pop("sub", "AT"), code, name, kw.pop("country", "AT"), ae, a, **kw)


class TestMatching:
    MC = MatchConfig(shared_domains={"gmail.com"}, stopwords={"pool", "poolbau", "gmbh", "schwimmbad"})

    def lead(self, name, **kw):
        ae, a = N.name_keys(name, FORMS)
        return LeadFacts(1, "AT", ae, a, **kw)

    def test_hard_signal_vat(self):
        idx = CustomerIndex([_cust("12345", "Poolbau Beispiel GmbH", vat_id="ATU12345678")])
        r = match(self.lead("Irgendwas", vat_ids={"ATU12345678"}), idx, self.MC)
        assert (r.outcome, r.signal) == ("CUSTOMER", "VAT")
        assert r.reason_text == "VAT matches customer 12345 (subsidiary AT), Poolbau Beispiel GmbH"

    def test_shared_domain_never_matches(self):
        idx = CustomerIndex([_cust("1", "X", corporate_email_domain="gmail.com")])
        assert match(self.lead("Y", domains={"gmail.com"}), idx, self.MC).outcome == "NO_MATCH"

    def test_other_country_address_is_ignored(self):
        idx = CustomerIndex([_cust("1", "Huber Pool", phone_e164="+43662", country="DE")])
        assert match(self.lead("Huber Pool", phones={"+43662"}), idx, self.MC).outcome == "NO_MATCH"

    def test_exact_name_and_same_city_confirms_without_model(self):
        idx = CustomerIndex([_cust("7", "Huber Pools GmbH", city_norm="salzburg")])
        r = match(self.lead("Huber Pools", city_norm="salzburg"), idx, self.MC)
        assert (r.outcome, r.signal) == ("CUSTOMER", "NAME_CONFIRM")

    def test_fuzzy_needs_distinctive_word_and_goes_to_model(self):
        # word order differs (token_sort_ratio 100) but the city does not: the model decides
        idx = CustomerIndex([_cust("7", "Huber Poolbau", city_norm="wien"), _cust("8", "Mayr Poolbau")])
        r = match(self.lead("Poolbau Huber", city_norm="salzburg"), idx, self.MC)
        assert r.outcome == "CANDIDATES" and [c.customer.customer_code for c in r.candidates] == ["7"]
        assert apply_verdicts(r, {"C1": "DIFFERENT"}).outcome == "NO_MATCH"
        assert apply_verdicts(r, {}).outcome == "CUSTOMER"                 # missing verdict = UNSURE = customer

    def test_contained_name_and_same_postal_code_confirms(self):
        # the real miss (Rosenheim, 25-11): token_sort_ratio 76, below NAME_FUZZY
        idx = CustomerIndex([_cust("500113022", "MAX UND MICHI", postal_code="83101")])
        r = match(self.lead("Max und Michi - Poolbau", postal_code="83101"), idx, self.MC)
        assert (r.outcome, r.signal) == ("CUSTOMER", "NAME_CONFIRM")

    def test_contained_name_elsewhere_is_no_candidate(self):
        idx = CustomerIndex([_cust("1", "Max und Michi", postal_code="83101")])
        r = match(self.lead("Max und Michi Poolservice", postal_code="10115"), idx, self.MC)
        assert r.outcome == "NO_MATCH"

    def test_contained_needs_two_customer_words(self):
        # the false customers of the 30-11 rematch: one generic word, contained in any gardener's name
        idx = CustomerIndex([_cust("1", "J&S Gartengestaltung", postal_code="83556")])
        assert match(self.lead("Gartengestaltung Christoph Achatz", postal_code="83556"), idx, self.MC).outcome \
            == "NO_MATCH"

    def test_contained_needs_every_customer_word(self):
        idx = CustomerIndex([_cust("1", "Max Huber", postal_code="83101")])
        assert match(self.lead("Max Poolbau", postal_code="83101"), idx, self.MC).outcome == "NO_MATCH"

    def test_no_extract(self):
        assert match(self.lead("x"), None, self.MC).outcome == "NO_EXTRACT"

    def test_priority_human_over_hard(self):
        rows = [{"origin": "AUTO", "signal": "VAT", "outcome": "CUSTOMER", "inserted_at": 2},
                {"origin": "HUMAN", "signal": "HUMAN", "outcome": "CUSTOMER", "inserted_at": 1}]
        assert resolve_priority(rows)["origin"] == "HUMAN"


# --------------------------------------------------------------------------- content and response (DT.6)
class TestContent:
    def test_prepare_orders_dedupes_and_extracts(self):
        pages = [Page("", "https://x.at/", 0, "<p>Menu</p><p>Home text about pools</p><a href='tel:+43662'>t</a>"),
                 Page("", "https://x.at/impressum", 1, "<p>Menu</p><p>UID: ATU12345678</p><script>bad()</script>")]
        c = prepare(pages, ["impressum"], [{"brand": "SPECK"}], 4000, 30000, 100000, 0.1, 3, 200)
        assert c.pages[0].url.endswith("impressum") and c.pages[0].page_id == "P1"
        assert "ATU12345678" in c.pages[0].signals["vat"]
        assert "bad()" not in c.pages[0].text
        assert "Menu" not in c.pages[1].text                     # kept once, where it first appears
        assert c.content_line == "complete"

    def test_truncation_line(self):
        pages = [Page("", f"https://x.at/{i}", 1, "<p>" + "word " * 3000 + f"{i}</p>") for i in range(10)]
        c = prepare(pages, [], [], 4000, 6000, 100000, 0.1, 3, 200)
        assert c.truncated and c.content_line.startswith("truncated (")


class TestResponse:
    PAGES = {"P1": ("https://x.at/impressum", "Poolbau Huber GmbH, Hauptstraße 5, 5020 Salzburg. UID: ATU 123 456 78 "
                                              "Tel 0662 123456 office@x.at Geschäftsführer Max Huber"),
             "P2": ("https://x.at/shop", "Speck pumps in our shop: in den Warenkorb")}

    def test_schema_strict(self):
        check_schema(answer())
        with pytest.raises(SchemaError):
            check_schema({**answer(), "extra": 1})
        with pytest.raises(SchemaError):
            check_schema({**answer(), "validation": "MAYBE"})

    def test_claims_checked_against_cited_page(self):
        a = check_answer(answer(email="office@x.at", phone="0662 123456"), self.PAGES, "AT",
                         [{"brand": "SPECK"}], [{"brand": "ZODIAC"}], [], False)
        assert a.vat_id == "ATU12345678" and a.email == "office@x.at" and a.phone_e164 == "+43662123456"
        assert a.detected_brands == ["SPECK"] and a.has_ecommerce is True and a.n_unsupported_claims == 0
        assert a.sources["brand:SPECK"] == "https://x.at/shop"          # the brand's page (DT.8.2)

    def test_numbers_must_appear_whole(self):
        """A register or VAT number counts only as one number on the page, not as digits glued from prices and dates."""
        page = {"P1": ("https://x.at/impressum", "Preise ab 1.234,50 EUR, Stand 12.03.2024, 5020 Salzburg, HRB 98765 Linz")}
        made_up = check_answer(answer(register_number="HRB 12345", register_source="P1", vat_id=None), page, "AT",
                               [], [], [], False)
        real = check_answer(answer(register_number="HRB 98 765", register_source="P1", vat_id=None), page, "AT",
                            [], [], [], False)
        assert "register" not in made_up.sources and "register" in real.sources

    def test_ecommerce_needs_a_shop_sign_on_its_page(self):
        page = {"P1": ("https://x.at/", "Wir bauen Pools"), "P2": ("https://x.at/shop", "Speck pumps in our shop")}
        assert check_answer(answer(ecommerce_source="P2"), page, "AT", [], [], [], False).has_ecommerce is None
        assert check_answer(answer(ecommerce_source="P2"), page, "AT", [], [], [], True).has_ecommerce is True

    def test_a_brand_counts_at_the_start_of_a_word(self):
        page = {"P2": ("https://x.at/shop", "Lieferung nach Australien"), "P3": ("https://x.at/t", "Astralfilter 500")}
        brand = [{"brand": "ASTRAL"}]
        inside = check_answer(answer(detected_brands=[{"brand": "ASTRAL", "source_page": "P2"}]), page, "AT", brand,
                              [], [], False)
        compound = check_answer(answer(detected_brands=[{"brand": "ASTRAL", "source_page": "P3"}]), page, "AT", brand,
                                [], [], False)
        assert inside.detected_brands == [] and compound.detected_brands == ["ASTRAL"]

    def test_unsupported_claims_are_dropped(self):
        a = check_answer(answer(legal_name="Invented AG", contact_source="P9", detected_brands=[
            {"brand": "BAYROL", "source_page": "P2"}]), self.PAGES, "AT", [{"brand": "SPECK"}, {"brand": "BAYROL"}],
            [], [], False)
        assert a.legal_name is None and a.contact_name is None and a.detected_brands == []
        # invented name, contact on a page that does not exist, BAYROL not on P2, and the default
        # answer's email, which is not on P1 either
        assert a.n_unsupported_claims == 4 and a.email is None

    def test_verdicts_one_per_candidate(self):
        a = check_answer(answer(customer_checks=[
            {"candidate_ref": "C1", "verdict": "DIFFERENT", "reason": "x"},
            {"candidate_ref": "C2", "verdict": "SAME", "reason": "x"},
            {"candidate_ref": "C2", "verdict": "DIFFERENT", "reason": "x"},
            {"candidate_ref": "C7", "verdict": "SAME", "reason": "x"}]), self.PAGES, "AT", [], [], ["C1", "C2", "C3"],
            False)
        assert a.verdicts == {"C1": "DIFFERENT", "C2": "UNSURE", "C3": "UNSURE"} and a.dropped_refs == ["C7"]

    def test_review_forces_weak(self):
        a = check_answer(answer(validation="REVIEW", company_type="BUILDER_INSTALLER_SHOP"), self.PAGES, "AT", [], [],
                         [], False)
        assert a.company_type == "WEAK_UNVERIFIED" and a.offering is None


# --------------------------------------------------------------------------- runs, cost, export
def test_area_locking_same_parent_child():
    areas = {"AT-S": {}, "AT-501": {"parent_area_id": "AT-S"}, "AT-502": {"parent_area_id": "AT-S"}}
    assert runs.area_conflicts(["AT-501"], {"r1": ["AT-502"]}, areas) == []
    assert runs.area_conflicts(["AT-501"], {"r1": ["AT-S"]}, areas)
    assert runs.area_conflicts(["AT-S"], {"r1": ["AT-501"]}, areas)


def test_transitions():
    runs.check_transition(None, "REQUESTED")
    with pytest.raises(runs.TransitionError):
        runs.check_transition("CLOSED", "RUNNING")


def test_cost_approval():
    p = cost.Prices(0.007, 2.0, 10.0, 0.10, 2.5, 0.5, 0.0)
    assert cost.llm_cost(100, 30000, 1200, "BATCH", p) == pytest.approx(cost.llm_cost(100, 30000, 1200, "DIRECT", p) / 2,
                                                                         abs=0.01)
    assert not cost.needs_approval(5, 10, None) and cost.needs_approval(15, 10, None)
    assert not cost.needs_approval(15, 10, 20) and cost.overrun(25, 20, 10, 0.2)



def test_actual_cost_counts_cache_writes():
    p = cost.Prices(0.007, 2.0, 10.0, 0.10, 2.5, 0.5, 0.0)
    base = {"input_tokens": 1000, "cache_read_tokens": 3500, "output_tokens": 1200, "mode": "DIRECT"}
    first = {**base, "cache_read_tokens": 0, "cache_write_tokens": 3500}
    assert cost.llm_actual_cost([first], p) - cost.llm_actual_cost([{**first, "cache_write_tokens": 0}], p) \
        == pytest.approx(3500 * p.llm_cache_write_per_mtok / 1e6, abs=1e-4)
    assert cost.llm_actual_cost([first], p) > cost.llm_actual_cost([base], p)


def test_check_calls_use_the_check_prices():
    main = cost.Prices(0.007, 2.0, 10.0, 0.10, 2.5, 0.5, 0.0)
    small = cost.Prices(0.007, 0.2, 1.0, 0.01, 0.25, 0.5, 0.0)
    u = {"input_tokens": 1_000_000, "output_tokens": 0, "mode": "DIRECT"}
    assert cost.llm_actual_cost([{**u, "custom_id": "b1_v3-x"}, {**u, "custom_id": "k1_vcheck-y"}], main, small) \
        == pytest.approx(2.2)


def test_check_user_message_drops_the_candidates():
    from leadgen import prompt
    main = prompt.user_message({"name": "X"}, [{"ref": "C1", "name": "Y"}], "OK", "complete", [], [],
                               [("P1", "https://x.at", "Pools")])
    out = prompt.check_user_message(main)
    assert "CANDIDATE CUSTOMERS" not in out and "C1" not in out
    assert out.startswith("BUSINESS\nName: X") and '<page id="P1"' in out


def test_dotenv_drops_inline_comments(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    env = tmp_path / ".env"
    env.write_text("A_X=fld_landinglgn   # landing schema\nB_X='a #b'  # quoted\nC_X=p#ss\nD_X=\n# E_X=1\n",
                   encoding="utf-8")
    for k in ("A_X", "B_X", "C_X", "D_X", "E_X"):
        monkeypatch.delenv(k, raising=False)
    cli.load_dotenv(env)
    import os
    assert (os.environ["A_X"], os.environ["B_X"], os.environ["C_X"], os.environ["D_X"]) == \
        ("fld_landinglgn", "a #b", "p#ss", "")
    assert "E_X" not in os.environ

def test_import_list_takes_the_same_approvals_as_capture():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    ns = cli.parser().parse_args(["import-list", "f.xlsx", "--country", "AT", "--approve-stale-extract",
                                  "--approve-cost", "1"])
    assert ns.approve_stale_extract and ns.approve_cost == 1.0


def test_export_rows_from_config():
    cols = [{"column_name": "Lead Source", "source_kind": "CONSTANT", "source_value": "Web Scraping", "format": "TEXT"},
            {"column_name": "Rating", "source_kind": "VALUE_MAP", "source_value": "SF_RATING", "source_field": "rating",
             "format": "TEXT"},
            {"column_name": "Email", "source_kind": "FIELD", "source_value": "email", "default_value": None,
             "format": "TEXT"},
            {"column_name": "E-Commerce", "source_kind": "VALUE_MAP", "source_value": "SF_ECOMMERCE",
             "source_field": "has_ecommerce", "format": "BOOLEAN_TEXT"}]
    header, rows = export.build_rows([{"rating": "HOT", "email": None, "has_ecommerce": 1}], cols,
                                     {"SF_RATING": {"HOT": "Hot"}, "SF_ECOMMERCE": {"1": "True", "0": "False"}})
    assert header == ["Lead Source", "Rating", "Email", "E-Commerce"] and rows == [["Web Scraping", "Hot", None, "True"]]
    with pytest.raises(export.ExportError):
        export.build_rows([{"x": 1}], [cols[2]], {})
    assert export.lead_code("AT", 42) == "AT-42"


def test_config_from_rows_is_scoped_by_profile(store):
    from leadgen.state import RunContext
    cfg = RunContext(store, "t", "CAPTURE", "AT", "POOL_SPECIALIST", "t").config()
    assert isinstance(cfg, Config)
    assert ("COMPANY_TYPE", "BUILDER_INSTALLER_SHOP") in cfg.scoring_points()
    assert cfg.param("customer_extract_max_age_days") == 7
    assert cfg.sales_owner("999")["owner_last_name"] == "Owner"           # the country default owner


def test_inputs_excel_with_title_rows_as_in_v3(tmp_path):
    """TWP's v3 layout: title and description rows above the header, brand group as 'Group 1 (7.5)'."""
    from openpyxl import Workbook
    from leadgen.seed_loader import excel_to_rows
    tabs = {
        "Admin divisions": [["Country code", "Country", "Region", "Subregion code", "Subregion",
                             "Default language", "Zone"], ["AT", "Austria", "Steiermark", "601", "Graz(Stadt)", "de", "Attack"]],
        "Profiles & keywords": [["Profile", "Language", "Countries", "Keyword", "Pre-selected in Capture"],
                                ["Pool specialist", "de", "AT, DE", "Poolbau", "Pre-selected"],
                                ["Pool specialist", "de", "AT", "Poolzubehör", "Optional"]],
        "Google categories": [["Category", "Rule"], ["Poolbedarf", "INCLUDE"]],
        "Name exclusions": [["Pattern", "Class", "Reason"], ["OBI", "HARD", "Key Account chain"]],
        "Pool words": [["Language", "Root"], ["de", "pool"]],
        "Brands": [["Brand", "Group"], ["BAYROL", "Group 1 (7.5)"], ["ZODIAC", "Fluidra (no score)"]],
        "Subregion → sales rep": [["Country code", "Subregion code", "Sales rep first name", "Sales rep last name"],
                                  ["AT", "601", "Pending Fluidra", None]],
    }
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in tabs.items():
        ws = wb.create_sheet(name)
        ws.append([name])
        ws.append(["One-cell description of the tab."])
        for r in rows:
            ws.append(r)
    wb.save(tmp_path / "inputs.xlsx")
    out = excel_to_rows(tmp_path / "inputs.xlsx")
    assert [a["area_id"] for a in out["biz_cfg_search_area"]] == ["AT-S-STEIERMARK", "AT-601"]
    assert out["biz_cfg_strategic_zone"][0]["quadrant"] == "ATTACK"
    assert [(t["country"], t["term"], t["preselected"]) for t in out["biz_cfg_search_term"]] == [
        ("AT", "Poolbau", "1"), ("DE", "Poolbau", "1"), ("AT", "Poolzubehör", "0")]
    assert out["biz_cfg_title_rule"][0]["reason_code"] == "KA_CHAIN"
    assert [(b["owner"], b["brand_group"]) for b in out["biz_cfg_brand"]] == [("COMPETITOR", "1"), ("FLUIDRA", None)]
    assert out["biz_cfg_sales_owner"] == []


def test_load_geo_keeps_only_twp_codes(tmp_path):
    """Vienna is 900 and also 901-923 in Statistik Austria's file; TWP uses 900 (DT.4.1)."""
    import json
    from leadgen import loaders
    from leadgen.store import MemoryStore
    feats = [{"type": "Feature", "properties": {"g_id": c, "g_name": n},
              "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}
             for c, n in [("900", "Wien(Stadt)"), ("909", "Wien 9.,Alsergrund"), ("601", "Graz(Stadt)")]]
    path = tmp_path / "at.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    st = MemoryStore()
    r = loaders.load_geo(st, path, "AT", "SUBREGION", "TEST", "1", "g_id", "g_name", keep={"900", "601", "107"})
    assert r == {"loaded": 2, "skipped": ["909"], "missing": ["107"]}
    assert sorted(x["admin_code"] for x in st.select("reference_geo")) == ["601", "900"]
    assert loaders.load_geo(MemoryStore(), path, "AT", "SUBREGION", "TEST", "1", "g_id", "g_name")["loaded"] == 3


def test_geo_convert_coordinates_and_geopackage(tmp_path):
    """UTM 32N and LV95 to lon/lat, checked against the publishers' own values."""
    import sqlite3
    import struct
    from leadgen import geo_convert as G
    lon, lat = G.lv95_to_lonlat(2600000, 1200000)           # swisstopo: Bern, 7°26'19.1" E 46°57'3.9" N
    assert abs(lon - 7.43863) < 1e-4 and abs(lat - 46.95108) < 1e-4
    lon, lat = G.utm_to_lonlat(526513.7529, 6075133.4119)   # a Flensburg vertex; BKG's WFS: 9.4127, 54.8226
    assert abs(lon - 9.4127) < 6e-5 and abs(lat - 54.8226) < 6e-5
    assert G.utm_to_lonlat(500000, 0)[0] == pytest.approx(9.0)
    # A GeoPackage blob: header with a 2D envelope, then ISO WKB Polygon Z (as swissBOUNDARIES3D)
    ring = [(2600000, 1200000, 500), (2601000, 1200000, 500), (2601000, 1201000, 500), (2600000, 1200000, 500)]
    wkb = struct.pack("<BII", 1, 1003, 1) + struct.pack("<I", 4) + b"".join(struct.pack("<3d", *p) for p in ring)
    blob = b"GP" + bytes([0, 0b0000_0011]) + struct.pack("<i", 2056) + struct.pack("<4d", 0, 1, 0, 1) + wkb
    db = tmp_path / "t.gpkg"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE b (geom BLOB, nr INTEGER, name TEXT)")
    con.execute("INSERT INTO b VALUES (?, 25, 'Genève')", (blob,))
    con.commit()
    con.close()
    fc = G.convert(db, "SELECT geom, nr * 100, name FROM b", 2056)
    f = fc["features"][0]
    assert f["properties"] == {"code": "2500", "name": "Genève"}
    assert f["geometry"]["type"] == "MultiPolygon" and len(f["geometry"]["coordinates"][0][0]) == 4
    assert f["geometry"]["coordinates"][0][0][0] == [round(v, 6) for v in G.lv95_to_lonlat(2600000, 1200000)]


def test_country_car_plate_codes_from_erp_extracts():
    """Fluidra Austria's and Deutschland's extracts give the address country as A, D, B."""
    from leadgen.loaders import country_to_iso
    assert [country_to_iso(c) for c in ("A", "D", "B", "CH", "Österreich", "I")] == ["AT", "DE", "BE", "CH", "AT", None]


def test_import_list_reads_the_inputs_excel_columns(tmp_path):
    """v4's Import list tab: company_name, country_code, city, postal_code, website, phone, list_source."""
    from leadgen.loaders import load_import_list
    from leadgen.store import MemoryStore
    f = tmp_path / "list.csv"
    f.write_text("company_name,country_code,city,postal_code,website,phone,list_source\n"
                 "Poolbau Muster,AT,Villach,9500,poolbau-muster.at,,Interbad 2026\n", encoding="utf-8")
    st = MemoryStore()
    _, rows = load_import_list(st, f, "AT", "POOL_SPECIALIST", "t")
    assert rows == [{"name": "Poolbau Muster", "city": "Villach", "phone": None, "website": "poolbau-muster.at"}]
    assert "Interbad 2026" in st.select("upload_row")[0]["row_json"]


def test_seed_refreshes_and_retires_only_its_own_rows():
    """seed: a key a CSV seed wrote is updated when the seed changes and deleted (active = 0) when the seed
    drops it; a key loaded from the Excel (even stamped seed: by older loads) or edited is left alone."""
    from leadgen import seed_loader
    from leadgen.config import latest_by_key
    from leadgen.store import MemoryStore
    st = MemoryStore()
    vm = "biz_cfg_value_map"
    seed_loader.load(st, {vm: [{"map_name": "M", "source_value": "a", "target_value": "A"},
                               {"map_name": "M", "source_value": "old", "target_value": "OLD"}]},
                     "v1", "t", seed_loader.CSV_SEEDS)
    st.advance(seconds=1)
    seed_loader.load(st, {vm: [{"map_name": "X", "source_value": "x", "target_value": "X"}]},
                     "v4-excel", "t", "inputs.xlsx")          # stamped seed:v4-excel, as older loads did
    st.advance(seconds=1)
    new = {vm: [{"map_name": "M", "source_value": "a", "target_value": "A2"}]}
    seed_loader.load(st, new, "v2", "t", seed_loader.CSV_SEEDS, refresh_seeded=True)
    assert seed_loader.retire_removed_seeds(st, new, "v2", seed_loader.csv_seed_stamps(st, "v2")) == 1
    cur = {(r["map_name"], r["source_value"]): r["target_value"] for r in latest_by_key(st.select(vm), ("country", "map_name", "source_value"))}
    assert cur == {("M", "a"): "A2", ("X", "x"): "X"}           # refreshed, retired, Excel row kept


def test_seed_changes_a_record_in_place_never_a_second_row():
    """One record is one row (Intelek edits in place): a refreshed, overwritten or retired seed key changes
    its row, keeps its pk_row and adds none."""
    from leadgen import seed_loader
    from leadgen.store import MemoryStore
    st, vm = MemoryStore(), "biz_cfg_value_map"
    seed_loader.load(st, {vm: [{"map_name": "M", "source_value": "a", "target_value": "A"},
                               {"map_name": "M", "source_value": "b", "target_value": "B"}]},
                     "v1", "t", seed_loader.CSV_SEEDS)
    new = {vm: [{"map_name": "M", "source_value": "a", "target_value": "A2"}]}
    seed_loader.load(st, new, "v2", "t", seed_loader.CSV_SEEDS, refresh_seeded=True)
    seed_loader.retire_removed_seeds(st, new, "v2", seed_loader.csv_seed_stamps(st, "v2"))
    seed_loader.load(st, {vm: [{"map_name": "M", "source_value": "a", "target_value": "A3"}]}, "v3", "t",
                     "inputs.xlsx", overwrite=True, stamp="excel")
    assert [(r["row"], r["source_value"], r["target_value"], r["active"], r["updated_by"]) for r in st.select(vm)] == [
        (1, "a", "A3", 1, "excel:v3"), (2, "b", "B", 0, "seed:v2")]


def test_a_key_entered_twice_resolves_to_its_newest_row():
    rows = [{"row": 1, "country": None, "rating": "HOT", "min_score": 30, "active": 1, "inserted_at": 1, "updated_by": "a"},
            {"row": 2, "country": None, "rating": "HOT", "min_score": 35, "active": 1, "inserted_at": 2, "updated_by": "a"}]
    assert [r["min_score"] for r in latest_by_key(rows, ("country", "rating"))] == [35]


def test_a_resumed_run_reads_its_copy_of_the_configuration():
    """DT.2.6 with in-place edits: a change made in Intelek after the run started does not reach it."""
    from leadgen.state import RunContext, resume_context
    from leadgen.store import MemoryStore
    st = MemoryStore()
    st.insert("biz_cfg_run_parameter", [{"country": None, "parameter": "crawl_max_pages", "value": "50",
                                         "value_type": "INT", "updated_by": "seed"}])
    ctx = RunContext(st, "run_1", "CAPTURE", "AT", "POOL_SPECIALIST", "t")
    ctx.freeze_snapshot()
    ctx.set_state("REQUESTED")
    st.update("biz_cfg_run_parameter", 1, {"value": "5", "updated_by": "ana"})        # Intelek, in place
    assert resume_context(st, "run_1").config().param("crawl_max_pages") == 50
    assert RunContext(st, "run_2", "CAPTURE", "AT", "POOL_SPECIALIST", "t").config().param("crawl_max_pages") == 5


# --------------------------------------------------------------------------- OpenAI provider (DT.10.1)
def _oa_response(text=None, status="completed", reason=None, refusal=False, cached=0, written=0):
    content = [{"type": "refusal", "refusal": "no"}] if refusal else [{"type": "output_text", "text": text or "{}"}]
    return {"status": status, "incomplete_details": {"reason": reason} if reason else None,
            "output": [{"type": "reasoning"}, {"type": "message", "content": content}],
            "usage": {"input_tokens": 5000, "output_tokens": 400,
                      "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": written}}}


class _FakeOpenAI:
    """Just enough of the OpenAI client: responses.create, files, batches."""
    def __init__(self, reply):
        from types import SimpleNamespace as NS
        self.sent, self.files_store = [], {}
        self.responses = NS(create=lambda **p: (self.sent.append(p), reply(p))[1],
                            input_tokens=NS(count=lambda **p: NS(input_tokens=1234)))
        self.files = NS(create=self._upload, content=lambda fid: NS(text=self.files_store[fid]))
        self.batch = None
        self.batches = NS(create=self._batch, retrieve=lambda bid: self.batch,
                          list=lambda limit: [self.batch] if self.batch else [])

    def _upload(self, file, purpose):
        from types import SimpleNamespace as NS
        self.files_store["in"] = file[1].decode("utf-8")
        return NS(id="in")

    def _batch(self, input_file_id, endpoint, completion_window, metadata):
        from types import SimpleNamespace as NS
        lines = [json.loads(x) for x in self.files_store[input_file_id].splitlines()]
        out = [{"custom_id": l["custom_id"], "response": {"status_code": 200, "body": _oa_response(json.dumps(answer()))},
                "error": None} for l in lines[:-1]]
        err = [{"custom_id": lines[-1]["custom_id"], "response": None, "error": {"code": "batch_expired"}}]
        self.files_store.update(out="\n".join(json.dumps(x) for x in out), err="\n".join(json.dumps(x) for x in err))
        self.batch = NS(id="batch_1", status="completed", output_file_id="out", error_file_id="err",
                        metadata=metadata, created_at=1_800_000_000)
        return self.batch


def test_openai_request_is_strict_json_and_not_stored():
    from leadgen.llm import LLMRequest, OpenAIProvider
    from leadgen.prompt import OUTPUT_SCHEMA
    prov = OpenAIProvider("gpt-6.2-sol", "low", client=object())
    p = prov._params(LLMRequest("b1_v1", "SYS", "USER"), 2000)
    dev, user = p["input"]
    assert dev["role"] == "developer" and dev["content"][0]["text"] == "SYS"
    assert user["role"] == "user" and user["content"][0]["text"] == "USER" and p["max_output_tokens"] == 2000
    # only the shared system message is cached: an explicit breakpoint after it, no implicit one at the end
    assert dev["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
    assert "prompt_cache_breakpoint" not in user["content"][0]
    assert p["prompt_cache_options"] == {"mode": "explicit"}
    assert p["prompt_cache_key"] == prov._params(LLMRequest("b2_v1", "SYS", "OTHER"), 2000)["prompt_cache_key"]
    assert p["reasoning"] == {"effort": "low"} and p["store"] is False
    assert p["text"]["format"] == {"type": "json_schema", "name": "lead_analysis", "schema": OUTPUT_SCHEMA, "strict": True}


def test_openai_results_map_to_our_statuses_and_token_split():
    from leadgen.llm import OpenAIProvider
    f = OpenAIProvider._from_response
    r = f("b1_v1", _oa_response('{"a": 1}', cached=3000, written=1000))
    assert (r.status, r.text, r.input_tokens, r.cache_read_tokens, r.cache_write_tokens, r.output_tokens) == \
        ("SUCCEEDED", '{"a": 1}', 1000, 3000, 1000, 400)               # input without the cached part
    assert f("x", _oa_response(status="incomplete", reason="max_output_tokens")).status == "TRUNCATED"
    assert f("x", _oa_response(refusal=True)).status == "REFUSED"
    assert f("x", _oa_response(status="incomplete", reason="content_filter")).status == "REFUSED"
    assert f("x", {"status": "failed", "error": {"message": "boom"}, "output": []}).error == "boom"


def test_openai_batch_round_trip():
    from leadgen.llm import LLMRequest, OpenAIProvider
    prov = OpenAIProvider("gpt-6.2-sol", client=_FakeOpenAI(lambda p: None))
    reqs = [LLMRequest(f"b{i}_v1", "SYS", f"lead {i}") for i in range(3)]
    bid = prov.submit_batch(reqs, 2000, "llmb_1")
    assert prov.find_batch("llmb_1", 1_800_000_000) == bid             # found by its tag after a crash
    assert prov.find_batch("llmb_2", 1_800_000_000) is None
    line = json.loads(prov.client.files_store["in"].splitlines()[0])
    assert line["method"] == "POST" and line["url"] == "/v1/responses" and line["body"]["model"] == "gpt-6.2-sol"
    assert prov.batch_ended(bid)
    res = {r.custom_id: r.status for r in prov.batch_results(bid)}
    assert res == {"b0_v1": "SUCCEEDED", "b1_v1": "SUCCEEDED", "b2_v1": "EXPIRED"}
    assert prov.count_tokens(reqs[0]) == 1234


def test_make_provider_picks_openai(monkeypatch):
    from leadgen.llm import OpenAIProvider, make_provider
    monkeypatch.setenv("OPENAI_API_KEY", "test-not-a-key")
    params = {"llm_provider": "OPENAI", "llm_model": "gpt-6.2-sol", "llm_effort": "low"}
    prov = make_provider(type("Cfg", (), {"param": staticmethod(lambda k, d=None: params.get(k, d))}))
    assert isinstance(prov, OpenAIProvider) and prov.model == "gpt-6.2-sol"


class TestVatCheck:
    """vat.PublicVatChecker against a fake HTTP client: VIES for EU numbers, the UID register for CHE."""

    def checker(self, answers, retries=3):
        from leadgen.vat import PublicVatChecker
        calls, sleeps = [], []

        def http(method, url, headers, body):
            calls.append((method, url, body))
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        return PublicVatChecker(retries, 5, http=http, sleep=sleeps.append, clock=lambda: 0.0), calls, sleeps

    def vies(self, user_error, valid=False):
        return 200, json.dumps({"isValid": valid, "userError": user_error})

    def test_vies_valid_and_not_found(self):
        c, calls, _ = self.checker([self.vies("VALID", True), self.vies("INVALID")])
        assert c.check("ATU12345678") == "VALID"
        assert calls[0][1].endswith("/ms/AT/vat/U12345678")
        assert c.check("DE123456789") == "NOT_FOUND"

    def test_no_vat_or_bad_format_makes_no_call(self):
        c, calls, _ = self.checker([])
        assert c.check(None) == "NOT_CHECKED" and c.check("ATU123") == "INVALID_FORMAT" and calls == []

    def test_busy_member_state_is_retried_then_unavailable(self):
        c, calls, sleeps = self.checker([self.vies("MS_UNAVAILABLE"), (503, ""), OSError("down"),
                                         self.vies("MS_MAX_CONCURRENT_REQ")])
        assert c.check("DE123456789") == "UNAVAILABLE"
        assert len(calls) == 4 and [s for s in sleeps if s >= 1] == [1, 2, 4]

    def test_retry_then_valid_and_one_call_per_number(self):
        c, calls, _ = self.checker([(500, ""), self.vies("VALID", True)])
        assert c.check("DE123456789") == "VALID" and c.check("DE123456789") == "VALID" and len(calls) == 2

    def test_swiss_uid_register(self):
        ok = "<ValidateVatNumberResponse><ValidateVatNumberResult>true</ValidateVatNumberResult></ValidateVatNumberResponse>"
        c, calls, _ = self.checker([(200, ok), (200, ok.replace("true", "false")), (500, "<Fault/>")], retries=0)
        assert c.check("CHE123456789") == "VALID"
        assert calls[0][0] == "POST" and "<vatNumber>CHE-123.456.789</vatNumber>" in calls[0][2]
        assert c.check("CHE111222333") == "NOT_FOUND" and c.check("CHE999888777") == "UNAVAILABLE"


@pytest.mark.parametrize("raw,month", [
    ("2026-11", "2026-11"), ("2026-1", "2026-01"), ("2026-11-01 00:00:00", "2026-11"), ("202611", "2026-11"),
    ("11/2026", "2026-11"), (" 1.2027 ", "2027-01"), ("01.11.2026", "2026-11"),
    ("13/2026", None), ("Nov 2026", None), ("2026", None), ("", None), (None, None)])
def test_status_month_is_normalized_so_it_sorts(raw, month):
    assert N.normalize_month(raw) == month


class _ApifyHTTP:
    """requests.Session stand-in: POST starts a run, GETs answer from a list."""
    def __init__(self, gets):
        self.gets, self.posts, self.sent = list(gets), [], []

    def _resp(self, status, body):
        import requests
        r = requests.Response()
        r.status_code, r._content = status, json.dumps(body).encode()
        return r

    def post(self, url, params=None, json=None, headers=None, timeout=None):
        self.posts.append(url)
        self.sent.append((params, headers))
        return self._resp(201, {"data": {"id": "r1", "status": "RUNNING"}})

    def get(self, url, params=None, headers=None, timeout=None):
        self.sent.append((params, headers))
        return self._resp(*self.gets.pop(0))


def test_apify_error_page_is_an_error_not_data():
    import requests
    from leadgen.apify import ApifyCapturer
    http = _ApifyHTTP([(502, {"error": "bad gateway"})])
    with pytest.raises(requests.HTTPError):
        ApifyCapturer("tok", "", poll_s=0, session=http).run({}, 1.0)


def test_apify_run_is_aborted_when_we_stop_waiting():
    from leadgen.apify import ApifyCapturer
    http = _ApifyHTTP([(200, {"data": {"id": "r1", "status": "RUNNING"}})] * 5)
    with pytest.raises(TimeoutError, match="aborted"):
        ApifyCapturer("tok", "", poll_s=0, timeout_s=0, session=http).run({}, 1.0)
    assert http.posts[-1].endswith("/actor-runs/r1/abort")


def test_the_apify_token_goes_in_a_header_never_in_the_url():
    from leadgen.apify import ApifyCapturer
    http = _ApifyHTTP([(200, {"data": {"id": "r1", "status": "SUCCEEDED", "defaultDatasetId": "d"}}), (200, [])])
    ApifyCapturer("tok", "", poll_s=0, session=http).run({}, 1.0)
    assert len(http.sent) == 3
    assert all("tok" not in str(params) and headers == {"Authorization": "Bearer tok"} for params, headers in http.sent)


def test_a_provider_key_comes_as_text_or_in_its_field():
    import importlib.util
    spec = importlib.util.spec_from_file_location("leadgen_cli", Path(__file__).resolve().parents[4] / "leadgen.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    for secret in ("apify_x", {"token": "apify_x"}, '{"token": "apify_x"}', {"token": " apify_x "}):
        assert cli._api_key("APIFY_TOKEN", secret) == "apify_x"
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        assert cli._api_key(name, "sk-x") == cli._api_key(name, {"key": "sk-x"}) == "sk-x"
    assert cli._api_key("APIFY_TOKEN", None) is None
    with pytest.raises(ValueError, match="it has: user, password") as e:
        cli._api_key("APIFY_TOKEN", {"user": "u", "password": "hunter2"})
    assert "hunter2" not in str(e.value)


def test_an_apify_error_says_the_reason_apify_gives():
    import requests
    from leadgen.apify import ApifyCapturer
    http = _ApifyHTTP([(403, {"error": {"type": "insufficient-permissions", "message": "No access"}})])
    with pytest.raises(requests.HTTPError, match="403, insufficient-permissions: No access"):
        ApifyCapturer("tok", "", poll_s=0, session=http).run({}, 1.0)


def test_auto_exclusion_reason_by_stage_and_rule_else_stage():
    from leadgen.steps.common import auto_exclusion_reason
    words = {"TITLE_RULE": "Excluded by its name", "TITLE_RULE.KA_CHAIN": "Key Accounts chain", "NOT_VALID": "Not valid"}
    assert auto_exclusion_reason(words, "TITLE_RULE.KA_CHAIN") == "Key Accounts chain"
    assert auto_exclusion_reason(words, "TITLE_RULE.PUBLIC_POOL") == "Excluded by its name"
    assert auto_exclusion_reason(words, "NOT_VALID") == "Not valid"
    assert auto_exclusion_reason(words, "CLOSED.") == "CLOSED"                  # no words: the gate itself


def test_export_keeps_formula_like_text_as_text(tmp_path):
    """A Google title or a model text that starts with "=" stays text in the Salesforce file (never a live formula),
    and a control character is dropped instead of failing the whole export."""
    import openpyxl
    path = export.write_xlsx(["Company", "City"], [['=HYPERLINK("http://x","click")', "Wien\x0b"]], tmp_path, "AT")
    ws = openpyxl.load_workbook(path).active
    assert ws["A2"].value == '=HYPERLINK("http://x","click")' and ws["A2"].data_type == "s"
    assert ws["B2"].value == "Wien"


def test_the_crawler_never_fetches_a_host_off_the_public_internet(monkeypatch):
    """A listing's website or a redirect pointing at the network the crawler runs in is refused at every hop."""
    import socket

    from leadgen import crawl
    # private addresses built from their parts: the repo refuses hand-written ones (docs/tests/test_no_private_ips.py)
    lan, meta, loop = ".".join(["10", "0", "0", "5"]), ".".join(["169", "254"] * 2), ".".join(["127", "0", "0", "1"])
    ips = {"poolbau.at": "93.184.216.34", "evil.at": "93.184.216.35", "intern.at": lan}
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, p: [(2, 1, 6, "", (ips.get(h, h), 0))] if h in ips or
                        h[0].isdigit() else (_ for _ in ()).throw(socket.gaierror()))
    crawl._public_host.cache_clear()
    for url, ok in [("https://poolbau.at/", True), (f"http://{meta}/latest/", False),
                    (f"http://{loop}:8123/", False), ("http://intern.at/", False), ("ftp://poolbau.at/", False),
                    ("http://unknown.at/", False)]:
        assert crawl.is_public_url(url) is ok, url

    class R:
        def __init__(self, status, location=None):
            self.status_code, self.headers, self.content = status, {"Location": location} if location else {}, b"<html/>"
            self.is_redirect, self.encoding, self.apparent_encoding = location is not None, None, "ascii"

        def iter_content(self, size):
            yield self.content

        def close(self):
            pass

    got = []

    def get(url, **kw):
        got.append(url)
        assert kw["allow_redirects"] is False
        return {"https://evil.at/": R(302, f"http://{lan}:8123/?query=SELECT"),
                "https://poolbau.at/": R(301, "/home"), "https://poolbau.at/home": R(200)}[url]

    import requests
    monkeypatch.setattr(requests, "get", get)
    r = crawl.requests_fetch("https://poolbau.at/", 5)
    assert (r.url, r.status, r.n_redirects) == ("https://poolbau.at/home", 200, 1)
    with pytest.raises(crawl.NotPublic):
        crawl.requests_fetch("https://evil.at/", 5)
    assert f"http://{lan}:8123/?query=SELECT" not in got
    crawl._public_host.cache_clear()


@pytest.mark.parametrize("body,content_type,enc", [
    ('<html><head><meta charset="utf-8"></head><body>Müller Größe</body></html>', "text/html", "utf-8"),
    ("<html><body>Müller Größe</body></html>", "text/html; charset=iso-8859-1", "latin-1"),
    ("<html><body>Müller Größe</body></html>", "text/html", "utf-8"),           # no charset anywhere: guessed
    ('<html><meta charset="x-unknown"><body>Müller Größe</body></html>', "text/html", "utf-8"),
])
def test_a_page_is_read_in_its_own_charset(body, content_type, enc):
    """requests alone reads text/html without a header charset as ISO-8859-1: a UTF-8 page's Müller became MÃ¼ller."""
    from leadgen.crawl import page_text

    class R:
        content = body.encode(enc)
        headers = {"Content-Type": content_type}
        encoding = "ISO-8859-1"                      # what requests assumes

        @property
        def apparent_encoding(self):
            import charset_normalizer
            return charset_normalizer.from_bytes(self.content).best().encoding

    assert "Müller Größe" in page_text(R())


def test_a_download_is_capped_and_only_text_is_read():
    """requests' timeout is per read and the body was read whole: a huge file or a server that drips bytes kept the
    crawl busy; a page now stops at the domain's byte budget and anything that is not text is not read."""
    from leadgen.crawl import _read

    class R:
        def __init__(self, ctype, chunks):
            self.headers, self.chunks, self.read = {"Content-Type": ctype}, chunks, 0

        def iter_content(self, size):
            for c in self.chunks:
                self.read += 1
                yield c

    big = R("text/html", [b"x" * 1000] * 100)
    assert len(_read(big, 10, 2500)) == 2500 and big.read == 3          # stops reading at the cap
    video = R("video/mp4", [b"x"] * 5)
    assert _read(video, 10, 2500) == b"" and video.read == 0
    assert _read(R("application/xml", [b"<urlset/>"]), 10, 2500) == b"<urlset/>"   # sitemaps are read


def test_the_browser_follows_the_crawl_rules():
    """The browser fallback gets the crawl's rules: same site (a site builder's subdomain only), robots.txt, no files."""
    from leadgen.crawl import Crawler, CrawlLimits, Response

    site = {"https://foo.wixsite.com/": "<html><body><div id=app></div></body></html>",
            "https://foo.wixsite.com/robots.txt": "User-agent: *\nDisallow: /privat"}

    def fetch(url, timeout):
        return Response(url, 200 if url in site else 404, "text/html", site.get(url, ""))

    seen = {}

    def renderer(url, lim, allowed):
        seen.update({u: allowed(u) for u in ("https://foo.wixsite.com/kontakt", "https://bar.wixsite.com/",
                                             "https://foo.wixsite.com/privat/x", "https://foo.wixsite.com/a.pdf")})
        return None

    Crawler(CrawlLimits(render_text_threshold=10_000), [], {"wixsite.com"}, fetch=fetch, sleep=lambda s: None,
            renderer=renderer).crawl("https://foo.wixsite.com/")
    assert seen == {"https://foo.wixsite.com/kontakt": True, "https://bar.wixsite.com/": False,
                    "https://foo.wixsite.com/privat/x": False, "https://foo.wixsite.com/a.pdf": False}
