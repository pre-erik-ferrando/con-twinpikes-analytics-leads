"""The storage seam. The engine reads and writes through `Store` with LOGICAL column names; the
ClickHouse store translates to physical (style A) names and types. `MemoryStore` implements the same
interface in memory, so the run steps are tested end to end without a database.

Insert-only (DT.1.2), except the tables Intelek edits (biz_cfg_*, the writeback tables): Intelek modifies
their rows in place, so one pk_row is one row, and the engine changes an existing configuration record with
`update` (by pk_row), never with a second row. Inserts are batched, never row by row. `inserted_at` is the
server's (DEFAULT now64(3)); the memory store imitates it.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Iterable, Protocol

from . import ddl, redact
from . import domain as D


class Store(Protocol):
    def insert(self, table: str, rows: list[dict]) -> None: ...
    def update(self, table: str, row: int | list[int], values: dict) -> None: ...
    def update_each(self, table: str, values: dict[int, dict]) -> None: ...
    def select(self, table: str, where: dict | None = None, columns: list[str] | None = None) -> list[dict]: ...
    def hash64(self, values: list[str]) -> dict[str, int]: ...
    def now(self) -> datetime: ...
    def lead_scores(self, country: str, profile: str | None, business_ids: Iterable[int] | None = None) -> dict[int, dict]: ...
    def lead_facts(self, country: str, profile: str | None, business_ids: Iterable[int]) -> dict[int, dict]: ...
    def filter_decisions(self, country: str, profile: str | None, business_ids: Iterable[int] | None = None,
                         any_profile: bool = False) -> dict[tuple[int, str | None], dict]: ...
    def missing_views(self, names: Iterable[str]) -> list[str]: ...
    def read_view(self, name: str, where: dict | None = None) -> list[dict]: ...


# The dbt views the engine reads (built with `python leadgen.py dbt`): every rule that SQL can decide is
# computed there once (filter, score, exclusions, Salesforce statuses), and the engine reads the result.
VIEW_LAYER = {"lgn_f_rule_evaluation": "biz", "lgn_f2_score": "biz", "lgn_f2_score_component": "biz",
              "lgn_f_score": "biz", "lgn_d_enrichment": "crp", "lgn_f_exclusion": "biz", "lgn_d_sf_status": "crp", "lgn_d_sf_status_row": "crp"}
ENGINE_VIEWS = tuple(VIEW_LAYER)
FILTER_COLUMNS = ("business_id", "profile", "decision", "stage", "rule", "trigger_value", "is_closed_temporarily")


def _prepare(table: ddl.Table, rows: Iterable[dict]) -> list[dict]:
    """Validates closed domains and column names, and resolves defaults the way the server would:
    a column with a DEFAULT that no row gives (inserted_at, loaded_at…) is left out of the insert; a
    NULL in a non-Nullable column with a literal DEFAULT becomes that default (a NULL would be rejected)."""
    rows = redact.values(list(rows))
    ddl.validate_domains({table.name: rows})
    for r in rows:
        unknown = set(r) - set(table.names)
        if unknown:
            raise KeyError(f"{table.name}: unknown columns {sorted(unknown)}")
    cols = [c for c in table.columns
            if not (c.default is not None and all(r.get(c.name) is None for r in rows))]
    out = []
    for r in rows:
        row = {}
        for c in cols:
            v = r.get(c.name)
            if v is None and c.default is not None and not c.type.startswith("Nullable"):
                v = _default_value(c.default)
            if v is None and "Nullable(" not in c.type:     # ClickHouse rejects it: fail here, in tests too
                raise ValueError(f"{table.name}.{c.name} ({c.type}) is not Nullable: NULL given")
            row[c.name] = v
        out.append(row)
    return out


def _number_rows(table: ddl.Table, rows: list[dict], last: int) -> list[dict]:
    """pk_row, the primary key of the tables Intelek edits: every new row is a new record, max + 1, as Intelek
    does. One pk_row is one row: a change to a record is an `update` of its row."""
    if "row" not in table.names:
        return rows
    out = []
    for r in rows:
        if r.get("row") is not None:
            raise ValueError(f"{table.name}: pk_row {r['row']} given on insert; change a record with update()")
        last += 1
        out.append({**r, "row": last})
    return out


def _update_values(table: ddl.Table, row: int, values: dict) -> dict:
    """The columns an update may change: not pk_row (the sorting key), not when it was written."""
    if "row" not in table.names:
        raise ValueError(f"{table.name} has no pk_row: it is insert-only")
    bad = set(values) & {"row", table.stamp} or set(values) - set(table.names)
    if bad:
        raise KeyError(f"{table.name}: cannot update {sorted(bad)}")
    ddl.validate_domains({table.name: [values]})
    return redact.values([values])[0]


def _to_physical(table: ddl.Table, name: str, value):
    """A language column is stored as the language's name (German), the engine works with its code (de); a
    big id as text, the engine works with the number."""
    c = table.col(name)
    if c.language:
        return D.language_name(value)
    if c.big_id:
        return None if value is None else str(int(value))
    return value


def _utc(value):
    """The client reads a UTC server's dates without a zone, and writes one without a zone as the machine's local
    time: on Madrid time it was stored an hour or two earlier."""
    return value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value


def _local(value: datetime) -> datetime:
    """A date on the users' clock (ddl.LOCAL_TZ); one without a zone is the server's, UTC."""
    from zoneinfo import ZoneInfo

    return _utc(value).astimezone(ZoneInfo(ddl.LOCAL_TZ))


def _from_physical(table: ddl.Table, name: str, value):
    c = table.col(name)
    if c.language:
        return D.language_code(value)
    if c.big_id:
        return int(value) if value not in (None, "") else None
    return value


def _stringify(v):
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)


def _default_value(sql_default: str):
    """The Python value of a DDL DEFAULT literal (what the server would store)."""
    if sql_default == "[]":
        return []
    if sql_default.startswith("'") and sql_default.endswith("'"):
        return sql_default[1:-1]
    return int(sql_default) if sql_default.isdigit() else None


class MemoryStore:
    """In-memory Store for tests: the time a row is written (Table.stamp) increases by 1 ms per insert call."""

    def __init__(self, start: datetime | None = None):
        self.tables: dict[str, list[dict]] = {}
        self._clock = start or datetime(2026, 10, 1, tzinfo=timezone.utc)
        self._tick = itertools.count(1)

    def _stamp(self) -> datetime:
        return self._clock + timedelta(milliseconds=next(self._tick))

    def now(self) -> datetime:
        """Later than every row inserted so far, as the server clock would be."""
        return self._stamp()

    def advance(self, **kw) -> None:
        self._clock += timedelta(**kw)

    def insert(self, table: str, rows: list[dict]) -> None:
        if not rows:
            return
        t = ddl.ALL_TABLES[table]
        have = sorted(self.tables.get(table, []), key=lambda r: r.get(t.stamp) or 0)
        last = max((r.get("row") or 0 for r in have), default=0)
        prepared = _prepare(t, _number_rows(t, rows, last))
        stamp = self._stamp()
        for r in prepared:
            if t.stamp and r.get(t.stamp) is None:
                r[t.stamp] = stamp
            for c in t.columns:          # what the server's DEFAULT gives to a column left out
                if r.get(c.name) is None and c.default is not None and c.name not in (t.stamp, "loaded_at"):
                    r[c.name] = _default_value(c.default)
            if t.db == ddl.DB["landing"]:
                r = {k: (v if k == "loaded_at" else _stringify(v)) for k, v in r.items()}
                r["loaded_at"] = r.get("loaded_at") or stamp
            self.tables.setdefault(table, []).append(r)

    def update(self, table: str, row: int | list[int], values: dict) -> None:
        """Changes the row with this pk_row (or these) in place, as Intelek does (inserted_at stays)."""
        values = _update_values(ddl.ALL_TABLES[table], row, values)
        wanted = set(row) if isinstance(row, (list, tuple, set)) else {row}
        hits = [r for r in self.tables.get(table, []) if r.get("row") in wanted]
        if not hits:
            raise KeyError(f"{table}: no row with pk_row {row}")
        for r in hits:
            r.update(values)

    def update_each(self, table: str, values: dict[int, dict]) -> None:
        """`update` with different values per row: {pk_row: {column: value}}."""
        for row, v in values.items():
            self.update(table, row, v)

    def select(self, table: str, where: dict | None = None, columns: list[str] | None = None) -> list[dict]:
        rows = self.tables.get(table, [])
        if where:
            def ok(r):
                for k, v in where.items():
                    if isinstance(v, (list, tuple, set)):
                        if r.get(k) not in v:
                            return False
                    elif r.get(k) != v:
                        return False
                return True
            rows = [r for r in rows if ok(r)]
        rows = [dict(r) for r in rows]
        if columns:
            rows = [{c: r.get(c) for c in columns} for r in rows]
        return rows

    def hash64(self, values: list[str]) -> dict[str, int]:
        """A deterministic stand-in for ClickHouse's cityHash64, for tests only."""
        return {v: int.from_bytes(hashlib.blake2b(v.encode(), digest_size=8).digest(), "big") for v in values}

    def lead_scores(self, country, profile, business_ids=None) -> dict[int, dict]:
        """No SQL engine here, so no score: it is computed by the dbt view lgn_f2_score and tested on
        ClickHouse (tests_db). The in-memory flow runs without scores."""
        return {}

    def lead_facts(self, country, profile, business_ids) -> dict[int, dict]:
        """Without scores here (lead_scores); enriched_at from the latest analysis, as lgn_d_enrichment."""
        out = {}
        for r in self.select("web_validation_out", {"country": country, "profile": profile,
                                                    "business_id": list(business_ids)}):
            at = _local(r["enriched_at"]).strftime("%Y-%m-%d %H:%M:%S")
            old = out.get(r["business_id"], {}).get("enriched_at") or ""
            out[r["business_id"]] = {"enriched_at": max(at, old), "score": None}
        return out

    def filter_decisions(self, country, profile, business_ids=None, any_profile=False):
        """No SQL engine here: the filter is the dbt view lgn_f_rule_evaluation. The tests use a store
        with the Python reference of the filter (tests/sql_reference.py), which tests_db checks
        against the view."""
        raise NotImplementedError("the relevance filter is computed in SQL (lgn_f_rule_evaluation)")

    def read_view(self, name, where=None) -> list[dict]:
        """No SQL engine here: the tests' ReferenceStore computes these views in Python."""
        raise NotImplementedError(f"{name} is a dbt view, computed in SQL")

    def missing_views(self, names) -> list[str]:
        return []


class ClickHouseStore:
    """Store on ClickHouse through clickhouse-connect. Credentials from the DBT_CH_* variables (.env)."""

    def __init__(self, client=None):
        if client is None:
            import clickhouse_connect

            client = clickhouse_connect.get_client(
                host=os.environ["DBT_CH_HOST"], port=int(os.environ.get("DBT_CH_PORT", "8123")),
                username=os.environ.get("DBT_CH_USER", "default"), password=os.environ.get("DBT_CH_PASSWORD", ""),
                connect_timeout=int(os.environ.get("DBT_CH_CONNECT_TIMEOUT", "30")),
                settings={"join_use_nulls": 1})
        self.client = client

    def now(self) -> datetime:
        return self.client.query("SELECT now64(3)").result_rows[0][0]

    def command(self, sql: str):
        return self.client.command(sql)

    def init(self) -> list[str]:
        done = []
        for stmt in ddl.all_ddl():
            self.client.command(stmt)
            done.append(stmt.split("(")[0].split(" AS")[0].strip())
        return done

    def insert(self, table: str, rows: list[dict]) -> None:
        if not rows:
            return
        t = ddl.ALL_TABLES[table]
        if "row" in t.names:
            # max + 1 and the insert under one lock across processes (locks.py): two engine runs that finish together
            # never number two rows alike (Intelek numbers its own rows outside it)
            from . import locks
            with locks.waited(self, f"pk_row:{table}", ttl_s=60, wait_s=30):
                last = int(self.client.query(f"SELECT max(pk_row) FROM {t.fqn}").result_rows[0][0])
                self._insert(t, _number_rows(t, rows, last))
            return
        self._insert(t, rows)

    def _insert(self, t: ddl.Table, rows: list[dict]) -> None:
        prepared = _prepare(t, rows)
        names = list(prepared[0])
        landing = t.db == ddl.DB["landing"]
        coded = {n for n in names if t.col(n).language or t.col(n).big_id}
        data = [[(_stringify(r[n]) if landing and n != "loaded_at"
                  else _to_physical(t, n, r[n]) if n in coded else _utc(r[n])) for n in names] for r in prepared]
        self.client.insert(t.fqn, data, column_names=[t.physical(n) for n in names])

    def update(self, table: str, row: int | list[int], values: dict) -> None:
        """Changes the row with this pk_row (or these, in one mutation) in place, waited for, as Intelek does."""
        t = ddl.ALL_TABLES[table]
        values = _update_values(t, row, values)
        rows = [int(r) for r in row] if isinstance(row, (list, tuple, set)) else [int(row)]
        if not values or not rows:
            return
        params = {f"v{i}": _to_physical(t, c, v) for i, (c, v) in enumerate(values.items())}
        sets = ", ".join(f"{t.physical(c)} = %(v{i})s" for i, c in enumerate(values))
        self.client.command(f"ALTER TABLE {t.fqn} UPDATE {sets} WHERE pk_row IN %(rows)s",
                            parameters={**params, "rows": rows}, settings={"mutations_sync": 2})

    def update_each(self, table: str, values: dict[int, dict]) -> None:
        """`update` with different values per row, {pk_row: {column: value}}, in one mutation per 1,000 rows. Every
        row gives the same columns, all Nullable."""
        t = ddl.ALL_TABLES[table]
        items = sorted(values.items())
        for i in range(0, len(items), 1000):
            part = items[i:i + 1000]
            cols = list(part[0][1])
            part = [(row, _update_values(t, row, v)) for row, v in part]
            if any("Nullable(" not in t.col(c).type for c in cols) or any(list(v) != cols for _, v in part):
                raise ValueError(f"{table}: update_each takes the same Nullable columns for every row")
            params = {"rows": [int(row) for row, _ in part]}
            sets = []
            for n, c in enumerate(cols):
                params[f"v{n}"] = ["" if v[c] is None else str(_to_physical(t, c, v[c])) for _, v in part]
                sets.append(f"{t.physical(c)} = CAST(nullIf(transform(pk_row, %(rows)s, %(v{n})s, ''), '') "
                            f"AS {t.col(c).type})")
            self.client.command(f"ALTER TABLE {t.fqn} UPDATE {', '.join(sets)} WHERE pk_row IN %(rows)s",
                                parameters=params, settings={"mutations_sync": 2})

    def select(self, table: str, where: dict | None = None, columns: list[str] | None = None) -> list[dict]:
        t = ddl.ALL_TABLES[table]
        cols = columns or t.names
        sql = "SELECT " + ", ".join(f"{t.physical(c)} AS {c}" for c in cols) + f" FROM {t.fqn}"
        params, conds = {}, []
        for i, (k, v) in enumerate((where or {}).items()):
            phys = t.physical(k)
            if v is None:
                conds.append(f"{phys} IS NULL")
            elif isinstance(v, (list, tuple, set)):
                params[f"p{i}"] = [_to_physical(t, k, x) for x in v]
                conds.append(f"{phys} IN %(p{i})s")
            else:
                params[f"p{i}"] = _to_physical(t, k, v)
                conds.append(f"{phys} = %(p{i})s")
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        res = self.client.query(sql, parameters=params)
        coded = {c for c in cols if t.col(c).language or t.col(c).big_id}   # few tables have one: the rest as read
        if not coded:
            return [dict(zip(cols, row)) for row in res.result_rows]
        return [{c: (_from_physical(t, c, v) if c in coded else v) for c, v in zip(cols, row)}
                for row in res.result_rows]

    def lead_scores(self, country, profile, business_ids=None) -> dict[int, dict]:
        """business_id -> the live score (lgn_f2_score: total, rating, breakdown) and the bucket of each
        factor (lgn_f2_score_component), computed in SQL with the current configuration."""
        biz = ddl.DB["biz"]
        cond, params = "country = %(c)s AND profile = %(p)s", {"c": country, "p": profile}
        if business_ids is not None:
            ids = [int(b) for b in business_ids]
            if not ids:
                return {}
            cond += " AND business_id IN %(ids)s"
            params["ids"] = ids
        out = {}
        for b, t, r, bd in self.client.query(f"SELECT business_id, total, rating, breakdown FROM {biz}.lgn_f2_score "
                                             f"WHERE {cond}", parameters=params).result_rows:
            out[int(b)] = {"total": float(t), "rating": r, "breakdown": [float(x) for x in bd], "buckets": {}}
        for b, f, bk in self.client.query(f"SELECT business_id, factor, bucket_code FROM {biz}.lgn_f2_score_component "
                                          f"WHERE {cond}", parameters=params).result_rows:
            if int(b) in out:
                out[int(b)]["buckets"][f] = bk
        return out

    def lead_facts(self, country, profile, business_ids) -> dict[int, dict]:
        """business_id -> enriched_at (text, to the second, on the users' clock, ddl.LOCAL_TZ) and score, as lgn_v_lead
        shows them, for the leads with a website analysis."""
        ids = [int(b) for b in business_ids]
        if not ids:
            return {}
        rows = self.client.query(
            f"SELECT e.business_id, toString(toDateTime(e.enriched_at, '{ddl.LOCAL_TZ}')), s.total "
            f"FROM {ddl.DB['crp']}.lgn_d_enrichment AS e LEFT JOIN {ddl.DB['biz']}.lgn_f_score AS s "
            "ON s.business_id = e.business_id AND s.profile = e.profile "
            "WHERE e.country = %(c)s AND e.profile = %(p)s AND e.business_id IN %(ids)s",
            parameters={"c": country, "p": profile, "ids": ids}, settings={"join_use_nulls": 1}).result_rows
        return {int(b): {"enriched_at": at, "score": None if t is None else float(t)} for b, at, t in rows}

    def filter_decisions(self, country, profile, business_ids=None, any_profile=False):
        """(business_id, profile) -> the current decision of the relevance filter (lgn_f_rule_evaluation:
        decision, stage, rule, trigger_value, is_closed_temporarily), computed in SQL with the current
        configuration for the businesses of the capture batches of that profile (any_profile: of every
        profile)."""
        cond, params = "country = %(c)s", {"c": country}
        if not any_profile:
            cond += " AND profile IS NULL" if profile is None else " AND profile = %(p)s"
            params["p"] = profile
        if business_ids is not None:
            ids = [int(b) for b in business_ids]
            if not ids:
                return {}
            cond += " AND business_id IN %(ids)s"
            params["ids"] = ids
        rows = self.client.query(f"SELECT {', '.join(FILTER_COLUMNS)} FROM {ddl.DB['biz']}.lgn_f_rule_evaluation "
                                 f"WHERE {cond}", parameters=params).result_rows
        return {(int(r[0]), r[1]): dict(zip(FILTER_COLUMNS, r), business_id=int(r[0])) for r in rows}

    def read_view(self, name, where=None) -> list[dict]:
        """The rows of one of the engine's dbt views (VIEW_LAYER), with equality filters."""
        conds, params = [], {}
        for i, (k, v) in enumerate((where or {}).items()):
            if v is None:
                conds.append(f"{k} IS NULL")
            elif isinstance(v, (list, tuple, set)):
                params[f"p{i}"] = list(v)
                conds.append(f"{k} IN %(p{i})s")
            else:
                params[f"p{i}"] = v
                conds.append(f"{k} = %(p{i})s")
        sql = f"SELECT * FROM {ddl.DB[VIEW_LAYER[name]]}.{name}" + (" WHERE " + " AND ".join(conds) if conds else "")
        res = self.client.query(sql, parameters=params)
        return [dict(zip(res.column_names, row)) for row in res.result_rows]

    def missing_views(self, names) -> list[str]:
        """Which of these dbt views do not exist: `python leadgen.py dbt` builds them."""
        names = list(names)
        dbs = sorted({ddl.DB[VIEW_LAYER.get(n, "biz")] for n in names})
        rows = self.client.query("SELECT name FROM system.tables WHERE database IN %(d)s AND name IN %(n)s",
                                 parameters={"d": dbs, "n": names}).result_rows
        return sorted(set(names) - {r[0] for r in rows})

    def hash64(self, values: list[str]) -> dict[str, int]:
        if not values:
            return {}
        res = self.client.query("SELECT v, cityHash64(v) FROM (SELECT arrayJoin(%(v)s) AS v)",
                                parameters={"v": list(values)})
        return {v: int(h) for v, h in res.result_rows}
