"""Table contracts: every table the engine or Intelek writes, in one place.

- Configuration tables biz_cfg_* (Annex A of the definition + the review's changes).
- Tables Intelek writes: biz_lead_validation, biz_capture_batch, biz_run_approval, biz_suppression_request, biz_run_request.
- landing (raw, as received), ops (run control) and the engine's outputs (<step>_out, in biz).

dbt never creates these: a model would drop+create them and lose what was written. `leadgen.py init`
runs `all_ddl()` (CREATE ... IF NOT EXISTS, idempotent) before every run; dbt declares them as sources.

Column names: the code uses LOGICAL names everywhere. Tables Intelek reads or writes (style_a=True)
have PHYSICAL names in "style A" (DT.1.1.3): natural key -> pk_, text -> des_, money -> imp_, the rest
-> val_; inserted_at and updated_by unchanged.
The time a row was written is `inserted_at`, except where it is one of a lead's dates (Table.stamp): captured_at in
capture_batch, capture_batch_lead and biz_capture_batch, enriched_at in web_validation_out; requested_at in
biz_run_request and biz_suppression_request; and row_created_at in biz_lead_validation,
where it is none of them (Intelek edits the row later) but orders the decisions. `physical()` derives them; store.py translates.
Every table Intelek edits starts with `row` (pk_row), its primary key: one number per row, max + 1 when the
row is created (by Intelek, or by store.insert). Intelek modifies and deletes these rows in place, so a
configuration record is one row: the engine changes it with store.update, never with a second row. The
natural key (`key`) names what a record is about. biz_lead_validation has one row per lead, changed
in place by Intelek and by the engine; the other writeback tables keep one row per approval or request. The current one
is the latest per natural key.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import domain as D

PREFIX = os.environ.get("LEADGEN_DB_PREFIX", "fld")
DB = {layer: f"{PREFIX}_{layer}lgn" for layer in ("landing", "src", "stg", "crp", "biz", "ops")}

NS = "Nullable(String)"
LC = "LowCardinality(String)"
# Annex A writes Nullable(LowCardinality(String)); ClickHouse only accepts the nesting the other way round.
NLC = "LowCardinality(Nullable(String))"
TS = "DateTime64(3)"
# Dates are stored as instants; the tables Intelek reads (style A) show them on this clock, the users' (DACH, and
# Madrid: the same rules). Engine tables stay on the server's (UTC). A column's time zone changes only how it is
# read and written as text, so it applies to the rows already stored.
LOCAL_TZ = "Europe/Berlin"


STAMPS = {"capture_batch": "captured_at", "capture_batch_lead": "captured_at", "web_validation_out": "enriched_at",
          "biz_lead_validation": "row_created_at", "biz_capture_batch": "captured_at", "biz_run_request": "requested_at",
          "biz_suppression_request": "requested_at"}


@dataclass(frozen=True)
class Col:
    name: str
    type: str
    domain: tuple | None = None       # closed domain, validated on insert and by the precheck
    money: bool = False               # style A: imp_
    default: str | None = None
    language: bool = False            # stored as the language's name (domain.LANGUAGE_NAMES), read as its code
    big_id: bool = False              # a UInt64 id stored as text: Intelek's browser rounds numbers above 2^53
    physical_name: str | None = None  # a name kept when the type changed (Intelek's column keeps its name)


@dataclass
class Table:
    db: str
    name: str
    columns: list[Col]
    key: tuple[str, ...] = ()         # natural key (argMax resolution for config, pk_ in style A)
    order_by: tuple[str, ...] = ()
    partition_by: str | None = None
    style_a: bool = False
    scoped: bool = False              # config resolved per country/profile (config.scoped)
    comment: str = ""

    @property
    def fqn(self) -> str:
        return f"{self.db}.{self.name}"

    @property
    def stamp(self) -> str | None:
        """The column with the time the row was written, set by the server: what "latest row" goes by."""
        return STAMPS.get(self.name, "inserted_at" if "inserted_at" in self.names else None)

    def col(self, name: str) -> Col:
        return next(c for c in self.columns if c.name == name)

    def physical(self, name: str) -> str:
        if not self.style_a or name in ("inserted_at", "updated_by"):
            return name
        c = self.col(name)
        if c.physical_name:
            return c.physical_name
        if name == "country":                    # des_country in every table, key or not (unified 15-12-2026)
            return "des_country"
        if name in self.key or name == "row":
            return f"pk_{name}"
        if c.money:
            return f"imp_{name}"
        if "Date" in c.type:
            return f"dt_{name}"
        if ("String" in c.type or "Enum" in c.type) and "Array" not in c.type or c.type.startswith("Array(String"):
            return f"des_{name}"
        return f"val_{name}"

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.columns]


def _cfg(name: str, cols: list[Col], key: tuple[str, ...], comment: str, country_key: bool = True) -> Table:
    """A configuration table of Annex A. Its key is the annex's: with country first unless the annex leaves
    it out (country_key=False), then country is an ordinary column (nullable, null = every country)."""
    common = [ROW, Col("country", NLC, D.COUNTRIES), *cols,
              Col("active", "UInt8", default="1"), Col("updated_by", "String"),
              Col("inserted_at", TS, default="now64(3)")]
    # the annex puts country first, elsewhere in the key ("country" given in `key`), or leaves it out
    full_key = tuple(key) if "country" in key or not country_key else ("country", *key)
    return Table(DB["biz"], name, common, key=full_key, order_by=("row",), style_a=True, scoped=True,
                 comment=comment)


def C(name, type_=NS, domain=None, money=False, default=None, language=False, big_id=False):
    return Col(name, type_, domain, money, default, language, big_id)


# The primary key of the tables Intelek edits (pk_row): one number per row, max + 1 when it is created.
ROW = Col("row", "UInt32")


def E(name, domain: tuple, null: bool = False, default=None, physical_name=None):
    """A closed-domain column typed Enum, as Annex A writes it (Enum8 with the domain's values, in order)."""
    enum = "Enum8(" + ", ".join(f"'{v}' = {i}" for i, v in enumerate(domain, 1)) + ")"
    return Col(name, f"Nullable({enum})" if null else enum, domain, False, default, physical_name=physical_name)


PROFILE = C("profile", NLC, D.PROFILES)

# --------------------------------------------------------------------------- configuration (Annex A)
CONFIG_TABLES: dict[str, Table] = {t.name: t for t in [
    _cfg("biz_cfg_profile", [C("profile_code", LC, D.PROFILES), C("label", "String"), C("notes")],
         ("profile_code",), "Lead profiles; only active ones can be launched"),
    _cfg("biz_cfg_search_term", [C("language", LC, D.LANGUAGES, language=True), PROFILE, C("term", "String"),
                                 C("preselected", "UInt8", default="0"), C("priority", "UInt16", default="100"),
                                 C("notes")],
         ("language", "profile", "term"), "Search terms per country, language and profile (tab Profiles & keywords)"),
    _cfg("biz_cfg_search_area", [C("area_id", "String"), C("parent_area_id"), E("level", D.AREA_LEVELS),
                                 C("admin_code", "String"), C("area_name", "String"), C("region_name"),
                                 C("default_language", language=True), C("actor_fields", "String"),
                                 C("priority", "UInt16", default="100")],
         ("area_id",), "Search areas: hierarchy, actor fields and official code (tab Admin divisions)"),
    _cfg("biz_cfg_category_rule", [C("language", NLC, D.LANGUAGES, language=True), PROFILE, C("category", "String"),
                                   C("category_normalized", "String"),
                                   E("classification", D.CATEGORY_CLASSES), C("notes")],
         ("language", "profile", "category_normalized"), "Google categories: INCLUDE, EXCLUDE, CONDITIONAL"),
    _cfg("biz_cfg_title_rule", [PROFILE, C("pattern", "String"), C("pattern_normalized", "String"),
                                E("match_type", D.TITLE_MATCH_TYPES), E("rule_class", D.TITLE_RULE_CLASSES),
                                E("reason_code", D.TITLE_REASONS), C("notes")],
         ("profile", "pattern_normalized"), "Exclusions by name (tab Name exclusions)"),
    _cfg("biz_cfg_pool_signal", [C("language", LC, D.LANGUAGES, language=True), PROFILE, C("stem", "String")],
         ("language", "profile", "stem"), "Stems that signal a pool business (tab Pool words)"),
    _cfg("biz_cfg_brand", [C("brand", "String"), E("owner", D.BRAND_OWNERS), C("brand_group", "Nullable(UInt8)"),
                           C("aliases", "Array(String)", default="[]"), C("disambiguation_note"), C("notes")],
         ("brand",), "Competitor brands (groups 1-3) and Fluidra brands (tab Brands)"),
    _cfg("biz_cfg_shared_domain", [C("domain", "String"), E("kind", D.SHARED_DOMAIN_KINDS)],
         ("domain",), "Social networks, site builders, directories, marketplaces, email providers",
         country_key=False),
    _cfg("biz_cfg_name_stopword", [C("language", NLC, D.LANGUAGES, language=True), C("word", "String")],
         ("language", "word"), "Generic sector words that do not make a name distinctive"),
    _cfg("biz_cfg_page_priority", [C("pattern", "String"), C("priority", "UInt16", default="100")],
         ("pattern",), "URL path fragments crawled first", country_key=False),
    _cfg("biz_cfg_matching_rule", [E("signal", D.MATCH_SIGNALS), E("strength", D.SIGNAL_STRENGTHS),
                                   C("threshold", "Nullable(Float32)"), C("notes")],
         ("signal",), "Customer matching signals and thresholds"),
    _cfg("biz_cfg_source_column", [C("source_system", LC), E("entity", D.SOURCE_ENTITIES),
                                   C("subsidiary_code"), C("source_column", "String"), C("target_column", "String"),
                                   E("transform", D.SOURCE_TRANSFORMS), C("value_map"),
                                   C("coordinate_precision", NLC, D.COORDINATE_PRECISIONS)],
         ("source_system", "source_column"), "Column mapping of every input file format", country_key=False),
    _cfg("biz_cfg_strategic_zone", [E("admin_level", D.AREA_LEVELS), C("admin_code", "String"),
                                    C("admin_name", "String"), E("quadrant", D.QUADRANTS),
                                    C("market_eur", "Nullable(Float64)", money=True),
                                    C("fluidra_share", "Nullable(Float32)"), C("model_version", "String")],
         ("admin_level", "admin_code"), "TWP's quadrant of every subregion (tab Admin divisions, column Zone)"),
    _cfg("biz_cfg_scoring_rule", [PROFILE, E("factor", D.SCORING_FACTORS), C("bucket_code", LC),
                                  C("bucket_description", "String"), C("points", "Decimal(5, 2)"),
                                  C("sort_order", "UInt8", default="0")],
         ("profile", "factor", "bucket_code"), "Points per factor and bucket (tab Scoring)"),
    _cfg("biz_cfg_rating_band", [E("rating", D.RATINGS), C("min_score", "Decimal(5, 2)")],
         ("rating",), "Rating thresholds (>=), increasing from COLD to HOT"),
    _cfg("biz_cfg_validation_reason", [C("reason_code", LC, D.VALIDATION_REASONS), C("label", "String"),
                                       C("requires_customer_code", "UInt8", default="0"),
                                       C("requires_duplicate_of", "UInt8", default="0")],
         ("reason_code",), "Rejection reasons of the human validation (tab Rejection reasons)", country_key=False),
    _cfg("biz_cfg_category_of_interest", [C("rule_order", "UInt16"), E("offering", D.OFFERINGS, null=True),
                                          E("company_type", D.COMPANY_TYPES, null=True),
                                          E("pool_focus", D.POOL_FOCUSES, null=True), C("category_of_interest", "String")],
         ("rule_order",), "Business type -> Salesforce Category of Interest; first matching row wins"),
    _cfg("biz_cfg_sales_owner", [C("subregion_code"), C("owner_first_name", "String"),
                                 C("owner_last_name", "String")],
         ("subregion_code",), "Salesforce owner per subregion; subregion_code NULL = country default"),
    _cfg("biz_cfg_export_column", [E("target", D.EXPORT_TARGETS), C("column_order", "UInt16"),
                                   C("column_name", "String"), E("source_kind", D.EXPORT_SOURCE_KINDS),
                                   C("source_value", "String"), C("source_field"), C("default_value"),
                                   E("format", D.EXPORT_FORMATS)],
         ("target", "country", "column_order"), "Columns of the output files (tab Salesforce and MC export)"),
    _cfg("biz_cfg_value_map", [C("map_name", LC), C("source_value", "String"), C("target_value", "String")],
         ("map_name", "country", "source_value"), "Value translations when reading files and exporting"),
    _cfg("biz_cfg_legal_form", [C("form_normalized", "String")],
         ("form_normalized",), "Legal forms removed from names, longest first"),
    _cfg("biz_cfg_control_set", [C("source", LC), C("name", "String"), C("domain"), C("phone"),
                                 E("expected", ("MUST_INCLUDE", "MUST_EXCLUDE")), C("expected_reason")],
         ("source", "name"), "Acceptance control set (DF.12)"),
    _cfg("biz_cfg_run_parameter", [C("parameter", LC), C("value", "String", default="''"), E("value_type", D.VALUE_TYPES),
                                   C("unit"), C("notes")],
         ("parameter",), "Spending caps, crawl limits, model and other technical parameters (Annex B.22)"),
]}

# --------------------------------------------------------------------------- written by Intelek
WRITEBACK_TABLES: dict[str, Table] = {t.name: t for t in [
    Table(DB["biz"], "biz_lead_validation", [
        ROW, C("business_id", "String", big_id=True),
        # what Sales Ops needs to recognise the lead, copied by the engine when it writes the row (read-only)
        C("name"), C("phone"), C("website"), C("region"), C("subregion"),
        C("country_region_subregion"),            # "AT - Salzburg - Hallein", one column to filter by; empty without a subregion
        C("profile", LC, D.PROFILES), C("country", LC, D.COUNTRIES), C("run_id", "String"),
        C("capture_batch_id"), C("captured_at", "DateTime", default="now()"),  # when the batch was captured; to the second: Intelek drops ms
        # copied by the engine too (read-only). enriched_at is text: empty until the analysis, and Intelek could not
        # save edits with a Nullable date in this table. The score is the one of that moment; lgn_v_lead has the live one
        C("enriched_at"), C("score", "Nullable(Float64)"),
        # what enriching the lead costs and takes, for Sales Ops to add up before launching (common.enrich_estimates)
        C("estimated_cost_usd", "Nullable(Float64)", money=True), C("estimated_seconds", "Nullable(UInt32)"),
        E("decision", D.VALIDATION_DECISIONS),
        # Sales Ops' reason (D.VALIDATION_REASONS), or the engine's in a few words on an Excluded in … lead (the client's,
        # 18-12-2026; common.mark_auto_excluded): no closed domain until the options are decided
        C("exclusion_reason", NS), C("subsidiary_code"), C("customer_code"),
        Col("duplicate_of", NS, big_id=True, physical_name="val_duplicate_of"), C("comment"), C("approval_scope", NLC, D.APPROVAL_SCOPES),
        C("active_filter"), E("enrich", D.ENRICH_MARKS, default="'No'", physical_name="val_enrich"), C("reviewed_by", "String"),
        C("row_created_at", TS, default="now64(3)")],  # not the validation date: lgn_f_validation.validated_at
        key=("business_id", "profile"), order_by=("row",), style_a=True,
        comment="Sales Ops decision per lead; current = argMax by (row_created_at, reviewed_by)"),
    Table(DB["biz"], "biz_capture_batch", [
        ROW, C("capture_batch_id", "String"), C("country_region_subregion"),      # several areas: joined by "; "
        C("country", LC, D.COUNTRIES), C("region"), C("subregion"),     # subregion empty: the whole region was searched
        C("profile", LC, D.PROFILES), C("captured_at", "DateTime", default="now()"),
        # what was left to enrich when the batch was captured, and its estimated cost and time (the sum of its leads'):
        # the most it can be, because the leads Sales Ops excludes afterwards are not enriched
        C("leads_to_enrich", "UInt32", default="0"), C("estimated_cost_usd", "Nullable(Float64)", money=True),
        C("estimated_seconds", "Nullable(UInt32)"),
        E("enrich", D.BATCH_ENRICH_MARKS, default="'No'", physical_name="val_enrich"), C("requested_by", "String"),
        C("launched_from", NLC, D.LAUNCH_SOURCES)],            # INTELEK or CLI: its capture run's (read-only)
        key=("capture_batch_id",), order_by=("row",), style_a=True,
        comment="One row per capture batch: Sales Ops marks val_enrich = Yes and Enrich analyses its leads not excluded"),
    Table(DB["biz"], "biz_run_approval", [
        ROW, C("run_id", "String"), E("approval_type", D.APPROVAL_TYPES),
        C("approved_amount_usd", "Nullable(Decimal(10, 2))", money=True), C("comment"), C("approved_by", "String"),
        C("inserted_at", TS, default="now64(3)")],
        key=("run_id", "approval_type"), order_by=("row",), style_a=True,
        comment="Cost approval or stale customer extract approval"),
    Table(DB["biz"], "biz_suppression_request", [
        ROW, Col("business_id", NS, big_id=True, physical_name="val_business_id"), C("place_id"), C("phone"), C("domain"), C("reason", "String"),
        C("requested_by", "String"), C("requested_at", TS, default="now64(3)")],
        key=(), order_by=("row",), style_a=True, comment="Businesses that must not be shown again"),
    Table(DB["biz"], "biz_run_request", [
        ROW, C("request_id", "UUID", default="generateUUIDv4()"), E("run_type", D.REQUEST_RUN_TYPES),
        C("country", LC, D.COUNTRIES), PROFILE, C("search_terms", "Array(String)", default="[]"),
        C("area_ids", "Array(String)", default="[]"), C("max_places_per_search", "UInt16", default="0"),
        C("subdivide", "UInt8", default="0"), E("llm_mode", D.LLM_MODES), C("requested_by", "String"),
        C("requested_at", TS, default="now64(3)")],
        key=("request_id",), order_by=("row",), style_a=True,
        comment="Run requests from Intelek (DT.9.1, Annex A; + pk_row, + profile of DT.9.1): poll launches each once"),
]}

# --------------------------------------------------------------------------- landing (as received)
def _landing(name, cols, order_by, comment):
    return Table(DB["landing"], name, [*[C(c) for c in cols], C("loaded_at", TS, default="now64(3)")],
                 order_by=order_by, comment=comment)


LANDING_TABLES: dict[str, Table] = {t.name: t for t in [
    _landing("gmaps_place", ["run_id", "apify_run_id", "query_id", "place_id", "item_json"], ("place_id", "loaded_at"),
             "One actor item, complete JSON"),
    # every uploaded file (customer extract, Salesforce status file, own list) and its rows as received;
    # the columns a kind does not use stay NULL
    Table(DB["landing"], "upload_file", [C("file_id", "String"), C("kind", LC, D.UPLOAD_KINDS), C("country", NLC),
                                         PROFILE, C("subsidiary_code"), C("source_system"), C("extract_date"),
                                         C("status_month"), C("file_name"), C("loaded_by"),
                                         C("loaded_at", TS, default="now64(3)")],
          order_by=("kind", "loaded_at"), comment="One uploaded file: customer extract, Salesforce status file "
                                                  "(DT.8.4) or own list (Import list); loaded_at is the import date"),
    _landing("upload_row", ["file_id", "source_row_id", "row_json"], ("file_id",),
             "One row of an uploaded file as received, columns as a JSON map of text"),
    _landing("web_crawl", ["crawl_id", "run_id", "domain", "start_url", "final_url", "final_domain", "crawl_status",
                           "render_method", "n_pages", "n_bytes", "limits_json", "started_at", "finished_at"],
             ("domain", "loaded_at"), "One crawl of a domain"),
    Table(DB["landing"], "web_page", [C("crawl_id"), C("url"), C("depth"), C("status_code"), C("content_type"),
                                      Col("html", "Nullable(String) CODEC(ZSTD(3))"), C("text_chars"),
                                      C("content_hash"), C("fetched_at"), C("loaded_at", TS, default="now64(3)")],
          order_by=("crawl_id",), comment="One downloaded page, compressed HTML"),
    _landing("llm_request", ["batch_id", "custom_id", "run_id", "business_id", "profile", "prompt_version",
                             "brand_list_hash", "candidates_hash", "domain", "content_hash", "request_json",
                             "n_input_tokens_est"], ("custom_id",), "The exact request sent to the model"),
    _landing("llm_response", ["batch_id", "custom_id", "attempt", "status", "stop_reason", "response_json",
                              "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
                              "error"], ("custom_id",),
             "The complete model response"),
    _landing("reference_geo", ["source", "country", "version", "admin_level", "admin_code", "admin_name",
                               "parent_code", "geometry_json"], ("admin_code",), "Official boundaries (GeoJSON)"),
]}

# --------------------------------------------------------------------------- ops (run control)
OPS_TABLES: dict[str, Table] = {t.name: t for t in [
    Table(DB["ops"], "engine_lock", [C("lock_name", "String"), C("holder", "String"), E("action", D.LOCK_ACTIONS),
                                     C("inserted_at", TS, default="now64(3)")],
          order_by=("lock_name", "inserted_at"),
          comment="Claims and releases of the engine's locks across machines (locks.py): the poll pass, pk_row numbering"),
    Table(DB["ops"], "pipeline_run", [C("run_id", "String"), C("run_type", LC, D.RUN_TYPES),
                                      C("state", LC, D.RUN_STATES), C("country", LC), PROFILE, C("capture_batch_id"),
                                      C("snapshot_id"), C("request_json", "String", default="''"), C("message"),
                                      C("requested_by", "String"), C("launched_from", NLC, D.LAUNCH_SOURCES),
                                      C("inserted_at", TS, default="now64(3)")],
          order_by=("run_id", "inserted_at"), comment="One row per state change of every run"),
    Table(DB["ops"], "config_snapshot", [C("snapshot_id", "String"), C("run_id", "String"), C("snapshot_at", TS),
                                         C("table_name", "String"), C("max_inserted_at", f"Nullable({TS})"),
                                         C("inserted_at", TS, default="now64(3)")],
          order_by=("snapshot_id",), comment="Per run and config table, max(inserted_at) at start"),
    Table(DB["ops"], "config_snapshot_row", [C("snapshot_id", "String"), C("table_name", "String"),
                                             C("rows_json", "String"), C("inserted_at", TS, default="now64(3)")],
          order_by=("snapshot_id", "table_name"),
          comment="Per run and config table, a copy of its rows at start (DT.2.6): Intelek edits them in place"),
    Table(DB["ops"], "search_query_log", [C("run_id", "String"), C("query_id", "String"), C("capture_batch_id", "String"),
                                          C("country", LC), PROFILE, C("term", "String"), C("area_id", "String"),
                                          C("language", LC), C("max_places", "UInt16"), C("pass_no", "UInt8"),
                                          C("n_results", "UInt32"), C("n_new", "UInt32"),
                                          C("is_saturated", "UInt8"), C("is_saturated_at_leaf", "UInt8"),
                                          C("apify_run_id"), C("actor_build"), C("input_json"), C("status"),
                                          C("cost_usd", "Nullable(Float64)"), C("started_at"), C("finished_at"),
                                          C("inserted_at", TS, default="now64(3)")],
          order_by=("run_id", "query_id"),
          comment="Every actor call: the query, the complete input sent, its cost and what came back"),
    Table(DB["ops"], "llm_batch", [C("batch_id", "String"), C("run_id", "String"), C("provider", LC), C("model", "String"),
                                   C("mode", LC, D.LLM_MODES), C("status", LC), C("external_id"),
                                   C("custom_ids", "Array(String)", default="[]"), C("n_requests", "UInt32"),
                                   C("cost_usd", "Nullable(Float64)"), C("inserted_at", TS, default="now64(3)")],
          order_by=("run_id", "batch_id"), comment="Each submission to the model; PREPARING written before the call"),
    Table(DB["ops"], "cost_ledger", [C("run_id", "String"), C("provider", LC), C("kind", LC, ("ESTIMATED", "ACTUAL")),
                                     C("amount_usd", "Float64"), C("detail"), C("inserted_at", TS, default="now64(3)")],
          order_by=("run_id",), comment="Estimated and actual cost per run and provider"),
    Table(DB["ops"], "seed_load", [C("seed_version", "String"), C("table_name", "String"), C("n_rows", "UInt32"),
                                   C("file_name"), C("overwrite", "UInt8", default="0"), C("loaded_by", "String"),
                                   C("inserted_at", TS, default="now64(3)")],
          order_by=("seed_version", "table_name"), comment="Each seed load"),
    Table(DB["ops"], "export_log", [C("export_id", "String"), C("run_id", "String"), C("country", LC),
                                    C("target", LC, D.EXPORT_TARGETS), C("file_name"), C("n_leads", "UInt32"),
                                    C("status", LC, D.EXPORT_STATUSES), C("generated_by", "String"),
                                    C("inserted_at", TS, default="now64(3)")],
          order_by=("export_id", "inserted_at"), comment="Each generated file and its upload confirmation"),
    Table(DB["ops"], "capture_batch", [C("capture_batch_id", "String"), C("run_id", "String"), C("country", LC),
                                       PROFILE, C("source", LC, D.CAPTURE_SOURCES),
                                       C("area_ids", "Array(String)", default="[]"),
                                       C("terms", "Array(String)", default="[]"), C("import_file_id"),
                                       C("snapshot_id", "String"), C("requested_by", "String"),
                                       C("launched_from", NLC, D.LAUNCH_SOURCES),
                                       C("captured_at", TS, default="now64(3)")],
          order_by=("capture_batch_id",), comment="One capture batch (review: 'lote de captación')"),
    Table(DB["ops"], "capture_batch_lead", [C("capture_batch_id", "String"), C("business_id", "UInt64"),
                                            C("country", LC), C("profile", LC, D.PROFILES), C("run_id", "String"),
                                            C("captured_at", TS, default="now64(3)")],
          order_by=("capture_batch_id", "business_id"), comment="A business belongs to one or more batches"),
]}

# --------------------------------------------------------------------------- engine outputs (biz)
def _out(name, cols, order_by, comment):
    stamp = STAMPS.get(name, "inserted_at")
    cols = [*cols, C(stamp, TS, default="now64(3)")]
    has_country = any(c.name == "country" for c in cols)
    return Table(DB["biz"], name, cols, order_by=order_by, comment=comment,
                 partition_by=f"(ifNull(country, ''), toYYYYMM({stamp}))" if has_country else None)


OUT_TABLES: dict[str, Table] = {t.name: t for t in [
    _out("place_norm_out", [C("run_id", "String"), C("place_id", "String"), C("country", LC), C("name"),
                            C("name_key_ae", "String"), C("name_key_a", "String"), C("address"), C("street"),
                            C("city"), C("postal_code_raw"), C("postal_code"), C("phone_raw"), C("phone_e164"),
                            C("phone_type"), C("website"), C("domain"), C("latitude", "Nullable(Float64)"),
                            C("longitude", "Nullable(Float64)"), C("subregion_code"), C("municipality_code"),
                            C("main_category"), C("categories", "Array(String)", default="[]"),
                            C("owner_description"), C("reviews_count", "Nullable(UInt32)"),
                            C("rating", "Nullable(Float32)"), C("is_closed_permanently", "UInt8"),
                            C("is_closed_temporarily", "UInt8"), C("scraped_at"),
                            # the texts the filter reads, normalized here (normalize_text, normalize_category):
                            # the filter itself is SQL (lgn_f_rule_evaluation)
                            C("name_norm", "String", default="''"), C("owner_description_norm", "String", default="''"),
                            C("categories_norm", "Array(String)", default="[]")],
         ("country", "place_id"), "One normalized Google listing per capture"),
    _out("business_link_out", [C("place_id", "String"), C("business_id", "UInt64"), C("country", LC),
                               C("link_reason", LC), C("run_id", "String")],
         ("business_id", "place_id"), "Listing -> business (DT.4.2); never relinked"),
    _out("business_identity_out", [C("kind", LC, D.IDENTITY_KINDS), C("business_id", "UInt64"),
                                   C("other_business_id", "Nullable(UInt64)"), C("place_id"), C("reason", LC),
                                   C("run_id", "String")],
         ("kind", "business_id"),
         "Identity events (DT.4.2): ALIAS, business_id absorbed by other_business_id (the surviving one); "
         "MERGE_SUSPECT, business_id to be checked by a person, with the other business or the listing"),
    _out("customer_norm_out", [C("extract_id", "String"), C("source_row_id", "String"), C("country", LC),
                               C("subsidiary_code"), C("customer_code", "String"), C("customer_name"),
                               C("name_key_ae", "String"), C("name_key_a", "String"), C("street"), C("postal_code"),
                               C("city"), C("phone_e164"), C("vat_id"), C("register_id"), C("email"),
                               C("corporate_email_domain"), C("customer_class"), C("sales_rep_name"),
                               C("latitude", "Nullable(Float64)"), C("longitude", "Nullable(Float64)"),
                               C("coordinate_precision", NLC), C("is_test_record", "UInt8")],
         ("country", "customer_code"), "Customer extract rows mapped and normalized (same functions as leads)"),
    _out("customer_match_out", [C("run_id", "String"), C("business_id", "UInt64"), C("country", LC), PROFILE,
                                C("match_pass", LC, D.MATCH_PASSES), C("origin", LC, D.MATCH_ORIGINS),
                                C("outcome", LC, ("CUSTOMER", "CANDIDATES", "NO_MATCH", "NO_EXTRACT", "RETRACTED")),
                                C("signal", NLC), C("subsidiary_code"), C("customer_code"), C("customer_name"),
                                C("similarity", "Nullable(Float32)"), C("verdict", NLC),
                                C("candidates_json", "String", default="'[]'"),
                                C("n_candidates_dropped", "UInt16", default="0"), C("reason_text"),
                                C("extract_id")],
         ("country", "business_id"), "Customer matching result per pass (DT.5)"),
    _out("web_validation_out", [C("run_id", "String"), C("business_id", "UInt64"), C("country", LC), PROFILE,
                                C("domain"), C("custom_id"), C("prompt_version"), C("crawl_status", NLC),
                                C("validation", LC, D.VALIDATIONS), C("review_reason", NLC, D.REVIEW_REASONS),
                                C("validation_reason_text"), C("offering", NLC, D.OFFERINGS),
                                C("pool_focus", NLC, D.POOL_FOCUSES), C("company_type", NLC, D.COMPANY_TYPES),
                                C("legal_name"), C("legal_address"), C("vat_id"),
                                C("vat_check_status", LC, D.VAT_CHECK_STATUSES), C("register_id"),
                                C("register_type"), C("register_court"), C("contact_name"), C("contact_role"),
                                C("email"), C("phone_e164"), C("phone_type"), C("phone_source", NLC),
                                C("has_ecommerce", "Nullable(UInt8)"),
                                C("detected_brands", "Array(String)", default="[]"),
                                C("fluidra_brands", "Array(String)", default="[]"),
                                C("sources_json", "String", default="'{}'"),
                                C("n_unsupported_claims", "UInt16", default="0"),
                                C("is_indirect_customer", "UInt8", default="0"), C("final_domain")],
         ("country", "business_id"), "Checked model answer per business, run and profile (DT.6.5)"),
    _out("export_lead_out", [C("export_id", "String"), C("business_id", "UInt64"), C("country", LC), PROFILE,
                             C("capture_batch_id"), C("lead_code", "String"), C("status", LC, D.EXPORT_STATUSES),
                             C("generated_by", "String"),
                             C("total", "Nullable(Float64)"), C("rating", NLC, D.RATINGS),
                             C("breakdown", "Array(Float64)", default="[]"), C("buckets_json", "String", default="'{}'")],
         ("country", "business_id"),
         "A lead in an export; Published from the export on, unless the export is FAILED. With its score frozen at the export (the "
         "live score, lgn_f2_score, follows the current configuration): total, Rating, breakdown in the "
         "cockpit's order and the bucket of each factor"),
    Table(DB["biz"], "lead_validated_out", [C("save_no", "UInt32"), C("validation_row", "UInt32"), C("business_id", "UInt64"), C("country", LC),
                                C("profile", LC, D.PROFILES), C("decision", LC, D.VALIDATION_DECISIONS),
                                C("validated_at", f"Nullable({TS})"), C("run_id", "String")],
          order_by=("country", "business_id"), comment=
         "When save_validation saw each Sales Ops decision (Intelek edits biz_lead_validation in place, with no "
         "date); one row per change of decision, the latest by save_no (one number per save). validated_at NULL: decided before 2026-12-16, date unknown"),
]}

ALL_TABLES: dict[str, Table] = {**CONFIG_TABLES, **WRITEBACK_TABLES, **LANDING_TABLES, **OPS_TABLES, **OUT_TABLES}


# --------------------------------------------------------------------------- DDL
def sql_type(t: Table, c: Col) -> str:
    """The column's ClickHouse type: in the tables Intelek reads, a date carries LOCAL_TZ."""
    if t.style_a and c.type in ("DateTime", TS):
        return f"DateTime('{LOCAL_TZ}')" if c.type == "DateTime" else f"DateTime64(3, '{LOCAL_TZ}')"
    return c.type


def create_table_sql(t: Table) -> str:
    cols = []
    for c in t.columns:
        line = f"    {t.physical(c.name)} {sql_type(t, c)}"
        if c.default is not None:
            line += f" DEFAULT {c.default}"
        cols.append(line)
    order = ", ".join(t.physical(c) for c in t.order_by) if t.order_by else "tuple()"
    nullable_key = any("Nullable" in t.col(c).type for c in t.order_by)
    sql = (f"CREATE TABLE IF NOT EXISTS {t.fqn} (\n" + ",\n".join(cols) + "\n)\nENGINE = MergeTree\n")
    if t.partition_by:
        sql += f"PARTITION BY {t.partition_by}\n"
    sql += f"ORDER BY ({order})\n"
    if nullable_key:
        sql += "SETTINGS allow_nullable_key = 1\n"
    if t.comment:
        sql += "COMMENT '" + t.comment.replace("'", "''") + "'"
    return sql


def current_view_sql(t: Table) -> str:
    """biz_<name>_current: one row per pk_row (DT.1, DT.2.1), what Intelek reads; rows that share one (written
    before 10-12-2026) resolve to the latest, ties broken by its author column (updated_by, reviewed_by…);
    for biz_cfg_*, only if active = 1."""
    # Columns qualified with `src.`: an alias equal to a column name inside an aggregate
    # (argMax(x, …) AS x) is a cyclic alias for ClickHouse.
    by = "updated_by" if "updated_by" in t.names else next(c for c in t.names if c.endswith("_by"))
    stamp = t.physical(t.stamp)
    order = f"(src.{stamp}, src.{t.physical(by)})"
    others = [f"    argMax(src.{t.physical(c)}, {order}) AS {t.physical(c)}" for c in t.names
              if c not in ("row", t.stamp)]
    return (f"CREATE OR REPLACE VIEW {t.db}.{t.name}_current AS\nSELECT\n    src.pk_row AS pk_row,\n"
            + ",\n".join(others)
            + f",\n    max(src.{stamp}) AS {stamp}\n"
            f"FROM {t.fqn} AS src\nGROUP BY src.pk_row"
            + (f"\nHAVING {t.physical('active')} = 1" if "active" in t.names else ""))


def all_ddl() -> list[str]:
    stmts = [f"CREATE DATABASE IF NOT EXISTS {db}" for db in DB.values()]
    stmts += [create_table_sql(t) for t in ALL_TABLES.values()]
    stmts += [current_view_sql(t) for t in {**CONFIG_TABLES, **WRITEBACK_TABLES}.values()]
    return stmts


SOURCE_GROUPS = (("landing", LANDING_TABLES), ("ops", OPS_TABLES), ("engine", OUT_TABLES),
                 ("writeback", {**CONFIG_TABLES, **WRITEBACK_TABLES}))


def sources_yml() -> str:
    """dwh/transf_dbt/models/leads/_sources.yml, generated (tests/test_contracts.py keeps it in sync):
    every table dbt reads and never manages, with its PHYSICAL column names."""
    lines = ["# GENERATED from dwh/transf_py/leadgen/ddl.py by `python -m leadgen.ddl > …/_sources.yml`.",
             "# Do not edit by hand: change ddl.py and regenerate.", "version: 2", "", "sources:"]
    for name, tables in SOURCE_GROUPS:
        db = next(iter(tables.values())).db
        lines += [f"  - name: {name}", f"    schema: {db}", "    tables:"]
        for t in tables.values():
            lines += [f"      - name: {t.name}", f"        description: \"{t.comment}\"", "        columns:"]
            lines += [f"          - name: {t.physical(c)}" for c in t.names]
    return "\n".join(lines) + "\n"


def validate_domains(tables: dict[str, list[dict]]) -> None:
    """Raises ValueError on the first closed-domain value out of its domain. A row with active = 0 is
    switched off and may carry a value since taken out of the domain."""
    for name, rows in tables.items():
        t = ALL_TABLES.get(name)
        if t is None:
            continue
        for c in t.columns:
            if c.domain is None:
                continue
            for r in rows:
                if r.get("active", 1) in (0, False):
                    continue
                v = r.get(c.name)
                if v is not None and v not in c.domain:
                    raise ValueError(f"{name}.{c.name}={v!r} is out of its domain ({', '.join(c.domain)})")


if __name__ == "__main__":
    import sys

    sys.stdout.write(sources_yml())
