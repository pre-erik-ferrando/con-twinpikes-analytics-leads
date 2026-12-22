"""ClickHouseStore against a fake client: physical names, defaults left to the server, parameters."""
from __future__ import annotations

import pytest

from leadgen.store import ClickHouseStore, MemoryStore


class FakeClient:
    def __init__(self):
        self.inserts, self.queries = [], []

    def insert(self, table, data, column_names):
        self.inserts.append((table, data, column_names))

    def query(self, sql, parameters=None):
        self.queries.append((sql, parameters))

        class R:
            result_rows = [[7]] if "max(pk_row)" in sql else []     # the table's last row number
        return R()


@pytest.fixture(autouse=True)
def no_db_lock(monkeypatch, request):
    """The fake client cannot play the lock across processes (tested below on MemoryStore)."""
    import contextlib

    from leadgen import locks
    if "lock_across" in request.node.name:
        return
    monkeypatch.setattr(locks, "waited", lambda *a, **k: contextlib.nullcontext())


def test_insert_uses_physical_names_and_leaves_server_defaults_out():
    c = FakeClient()
    ClickHouseStore(c).insert("biz_cfg_rating_band", [{"country": None, "rating": "HOT", "min_score": 30,
                                                       "updated_by": "seed"}])
    table, data, cols = c.inserts[0]
    assert table == "fld_bizlgn.biz_cfg_rating_band"
    assert cols == ["pk_row", "des_country", "pk_rating", "val_min_score", "updated_by"]   # active, inserted_at: server
    assert data == [[8, None, "HOT", 30, "seed"]]                                    # pk_row: max + 1


def test_every_inserted_row_gets_its_own_pk_row_and_a_given_one_is_refused():
    c = FakeClient()
    ClickHouseStore(c).insert("biz_cfg_rating_band", [
        {"country": None, "rating": "WARM", "min_score": 20, "updated_by": "x"},
        {"country": None, "rating": "WARM", "min_score": 21, "updated_by": "x"}])
    _, data, cols = c.inserts[0]
    assert [r[cols.index("pk_row")] for r in data] == [8, 9]          # same natural key: still two rows
    with pytest.raises(ValueError, match="update"):
        ClickHouseStore(c).insert("biz_cfg_rating_band", [
            {"row": 3, "country": None, "rating": "HOT", "min_score": 30, "updated_by": "x"}])


def test_update_changes_the_row_in_place_by_pk_row():
    s = MemoryStore()
    s.insert("biz_cfg_rating_band", [{"country": None, "rating": "HOT", "min_score": 30, "updated_by": "x"},
                                     {"country": "AT", "rating": "HOT", "min_score": 31, "updated_by": "x"}])
    stamp = s.tables["biz_cfg_rating_band"][0]["inserted_at"]
    s.update("biz_cfg_rating_band", 1, {"min_score": 35, "updated_by": "y"})
    assert [(r["row"], r["country"], r["min_score"], r["updated_by"]) for r in s.tables["biz_cfg_rating_band"]] == [
        (1, None, 35, "y"), (2, "AT", 31, "x")]
    assert s.tables["biz_cfg_rating_band"][0]["inserted_at"] == stamp      # as Intelek's edits: creation time stays
    for bad in ({"row": 5}, {"inserted_at": stamp}, {"nope": 1}):
        with pytest.raises(KeyError):
            s.update("biz_cfg_rating_band", 1, bad)
    with pytest.raises(KeyError, match="no row"):
        s.update("biz_cfg_rating_band", 9, {"min_score": 1})
    with pytest.raises(ValueError, match="insert-only"):
        s.update("pipeline_run", 1, {"state": "CLOSED"})


def test_clickhouse_update_is_a_waited_mutation_on_physical_names():
    sent = []

    class Client(FakeClient):
        def command(self, sql, parameters=None, settings=None):
            sent.append((sql, parameters, settings))

    ClickHouseStore(Client()).update("biz_cfg_run_parameter", 4, {"value": "12", "updated_by": "y"})
    sql, params, settings = sent[0]
    assert sql == ("ALTER TABLE fld_bizlgn.biz_cfg_run_parameter UPDATE des_value = %(v0)s, updated_by = %(v1)s "
                   "WHERE pk_row IN %(rows)s")
    assert params == {"v0": "12", "v1": "y", "rows": [4]} and settings == {"mutations_sync": 2}


def test_null_in_a_defaulted_column_becomes_the_default():
    c = FakeClient()
    ClickHouseStore(c).insert("biz_cfg_search_term", [
        {"country": None, "language": "de", "profile": None, "term": "a", "preselected": 1, "updated_by": "x"},
        {"country": None, "language": "de", "profile": None, "term": "b", "preselected": None, "updated_by": "x"}])
    _, data, cols = c.inserts[0]
    assert [row[cols.index("val_preselected")] for row in data] == [1, 0]


def test_landing_values_are_text():
    c = FakeClient()
    ClickHouseStore(c).insert("llm_request", [{"custom_id": "b1_v3", "business_id": 1, "n_input_tokens_est": 900}])
    _, data, cols = c.inserts[0]
    assert "loaded_at" not in cols and data[0][cols.index("business_id")] == "1"


def test_select_translates_names_and_binds_parameters():
    c = FakeClient()
    ClickHouseStore(c).select("biz_lead_validation", {"business_id": [1, 2], "country": "AT", "comment": None},
                              columns=["business_id", "decision"])
    sql, params = c.queries[0]
    assert sql.startswith("SELECT pk_business_id AS business_id, des_decision AS decision FROM fld_bizlgn.")
    assert "pk_business_id IN %(p0)s" in sql and "des_country = %(p1)s" in sql and "des_comment IS NULL" in sql
    assert params == {"p0": ["1", "2"], "p1": "AT"}      # ids as text: Intelek's browser rounds big numbers


def test_enriched_at_text_is_on_the_local_clock():
    """biz_lead_validation.enriched_at is text: written on the users' clock (Europe/Berlin), one hour ahead of UTC in
    winter and two in summer."""
    from datetime import datetime, timezone

    from leadgen.store import _local

    assert _local(datetime(2026, 12, 22, 8, 49, 36)).strftime("%Y-%m-%d %H:%M:%S") == "2026-12-22 09:49:36"
    assert _local(datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc)).strftime("%H:%M") == "10:00"


def test_a_lock_across_processes_has_one_holder_and_frees_itself():
    """locks.py on ops.engine_lock: the earliest live claim wins; a release or a dead claim (older than its time to
    live) frees the lock; waited() retries and gives up."""
    from leadgen import locks
    s = MemoryStore()
    first = locks.claim(s, "poll", 60)
    assert first and locks.claim(s, "poll", 60) is None              # held: the second gets nothing
    assert locks.claim(s, "other", 60)                                 # locks are by name
    locks.release(s, "poll", first)
    second = locks.claim(s, "poll", 60)
    assert second                                                      # released: the next one wins
    s.advance(seconds=61)                                              # its process died holding it
    assert locks.claim(s, "poll", 60)
    with locks.held(s, "x", 60) as mine:
        assert mine
        with locks.held(s, "x", 60) as again:
            assert not again
    with pytest.raises(TimeoutError):
        with locks.held(s, "y", 60):
            with locks.waited(s, "y", 60, wait_s=0.05, step_s=0.01):
                pass
