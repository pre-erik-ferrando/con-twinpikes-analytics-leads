"""Lead Generator DACH: the orchestrator's command line (review DT.9: until Intelek can launch runs and
upload files, everything is launched from here and the results are read in the lgn_v_* views).

    python leadgen.py init                       # databases, tables and *_current views (idempotent)
    python leadgen.py seed                       # seeds/*.csv into biz_cfg_* (only keys not yet there)
    python leadgen.py load-config FILE.xlsx --version v4-261020
    python leadgen.py load-geo FILE.geojson --country AT --level SUBREGION --source STATISTIK_AUSTRIA \
        --version 2026 --code-prop g_id --name-prop g_name   # capture sends each area as this outline
    python leadgen.py geo-convert DE_VG250.gpkg de_kreise.geojson --crs 25832 \
        --sql "SELECT geom, AGS, GEN FROM vg250_krs WHERE GF = 4"   # DE/CH packages -> load-geo input
    python leadgen.py load-customers FILE --country AT --source-system TWP_SHEET_AT --extract-date 2026-11-01
    python leadgen.py precheck --country AT --profile POOL_SPECIALIST --areas AT-501 --terms Poolbau
    python leadgen.py capture-areas --country AT --profile POOL_SPECIALIST --areas AT-501,AT-502 --terms Poolbau,Poolshop
    python leadgen.py capture-areas --retry RUN_ID                    # a FAILED capture again, paying only what failed
    python leadgen.py import-list FILE.csv --country AT         # an own list of businesses [PROPUESTA]
    python leadgen.py enrich --capture-batch cb_… [--mode AUTO|BATCH|DIRECT] [--max-leads N] [--reread]
    python leadgen.py enrich --only-marked --country AT          # every batch marked enrich = Yes (Intelek's ENRICH)
    python leadgen.py approve-cost RUN_ID --amount 25          # then: python leadgen.py resume RUN_ID
    python leadgen.py approve-extract RUN_ID                    # a capture without a customer extract
    python leadgen.py resume RUN_ID                             # approvals given, or batches finished
    python leadgen.py complete --country AT --areas AT-501 --terms Poolbau   # COMPLETE run (DT.9.4), as Intelek requests it
    python leadgen.py poll [--loop]   # biz_run_request rows, COMPLETE runs' 2nd phase, batches
    python leadgen.py cancel RUN_ID                             # a run left unfinished: frees its areas / batch
    python leadgen.py review --capture-batch cb_…               # leads To review
    python leadgen.py reject --capture-batch cb_… --business-id N --reason KA_CHAIN
    python leadgen.py reopen --capture-batch cb_… --business-id N    # back to Pending
    python leadgen.py approve-rest --capture-batch cb_… [--no]   # the save of DT.8.1; --no only counts
    python leadgen.py export --capture-batch cb_… --out exports/
    python leadgen.py confirm-export exp_… --status FAILED     # the upload failed: export again
    python leadgen.py load-sf-status lgn_sf_status_YYYYMM.csv  # Salesforce's monthly status file (DT.8.4)
    python leadgen.py apply-sf-status --country AT              # its "already customer" rows as match corrections
    python leadgen.py rematch --country AT                      # after a new customer extract
    python leadgen.py reprocess --country AT --profile POOL_SPECIALIST [--capture-batch cb_…]
    python leadgen.py renormalize --country AT                  # the filter's texts again, after a change in normalize.py
    python leadgen.py status [RUN_ID]
    python leadgen.py dbt [-- <dbt args>]                       # dbt build of the views (src/stg/crp/biz)

Credentials from the environment or `.env` next to this file (an exported variable wins):
DBT_CH_HOST, DBT_CH_PORT, DBT_CH_USER, DBT_CH_PASSWORD, DBT_CH_SCHEMA (= fld_landinglgn), APIFY_TOKEN,
OPENAI_API_KEY or ANTHROPIC_API_KEY (per llm_provider). The user running it: LEADGEN_USER (default: the OS user).
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "dwh" / "transf_py"))
# Intelek loads this file as a module named "leadgen", which hides the engine package of the same name:
# drop it from sys.modules so the imports below find the package (Intelek keeps its own reference to this one).
if getattr(sys.modules.get("leadgen"), "__file__", None) == __file__:
    del sys.modules["leadgen"]


def _ensure_dependencies() -> None:
    """Intelek runs this file without installing requirements.txt: a missing library is installed here, once,
    with pip into a folder kept across runs (LEADGEN_DEPS_DIR, else ~/.cache/leadgen-deps/<requirements hash>)."""
    import hashlib
    import importlib
    import importlib.util
    import os
    import subprocess
    modules = ("clickhouse_connect", "pandas", "openpyxl", "requests", "bs4", "phonenumbers", "rapidfuzz",
               "anthropic", "openai")
    if all(importlib.util.find_spec(m) for m in modules):
        return
    req = ROOT / "requirements.txt"
    digest = hashlib.sha256(req.read_bytes()).hexdigest()[:12]
    target = Path(os.environ.get("LEADGEN_DEPS_DIR") or Path.home() / ".cache" / "leadgen-deps" / digest)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        target = ROOT / ".deps"
    sys.path.insert(0, str(target))
    importlib.invalidate_caches()
    if all(importlib.util.find_spec(m) for m in modules):
        return
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                           "--target", str(target), "-r", str(req)])
    importlib.invalidate_caches()


_ensure_dependencies()

from leadgen import ddl, redact, runs, seed_loader  # noqa: E402
from leadgen import loaders  # noqa: E402
from leadgen.config import precheck  # noqa: E402
from leadgen.state import RunContext  # noqa: E402

DBT_DIR = ROOT / "dwh" / "transf_dbt"


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if value and value[0] in "\"'" and value.find(value[0], 1) > 0:
            value = value[1:value.find(value[0], 1)]       # quoted: up to the closing quote
        else:
            # unquoted: drop an inline comment, also when the value is empty ("KEY=   # comment")
            value = "" if value.startswith("#") else value.split(" #", 1)[0].split("\t#", 1)[0].strip()
        if key and not os.environ.get(key):
            os.environ[key] = value


def store():
    from leadgen.store import ClickHouseStore
    return ClickHouseStore()


def user(ns) -> str:
    return ns.by or os.environ.get("LEADGEN_USER") or getpass.getuser()


def show(obj) -> None:
    print(redact.mask(json.dumps(obj, indent=2, ensure_ascii=False, default=str)))


def _cfg(st, country, profile="POOL_SPECIALIST"):
    return RunContext(st, "cli", "CLI", country, profile, "cli").config()


def _run_cfg(st, run_id: str):
    """A run's own configuration, the copy taken when it started (DT.2.6): a resumed run keeps the model, prices and
    limits it was estimated and approved with, even if the configuration changed meanwhile (then cancel and relaunch)."""
    from leadgen.state import resume_context
    return resume_context(st, run_id).config()


def _crawler(cfg):
    from leadgen.crawl import Crawler, CrawlLimits, playwright_renderer
    pats = [r["pattern"] for r in sorted(cfg.rows("biz_cfg_page_priority"), key=lambda r: r.get("priority") or 0)]
    return Crawler(CrawlLimits.from_config(cfg), pats, cfg.shared_domains("SITE_BUILDER"), renderer=playwright_renderer)


def _capturer(cfg):
    from leadgen.apify import ApifyCapturer
    return ApifyCapturer(os.environ["APIFY_TOKEN"], cfg.param("apify_actor_build") or "")


def _start_enrich(st, capture_batch_id, by, mode="AUTO", max_leads=None, reread=False, request_id=None,
                  only_marked=False, country=None, profile=None):
    """An enrichment of one capture batch or, without one (only_marked), of every batch marked enrich = Yes in
    country and profile."""
    from leadgen.llm import make_provider
    from leadgen.steps.enrich import EnrichRequest, run_enrich
    from leadgen.vat import PublicVatChecker
    if capture_batch_id:
        b = st.select("capture_batch", {"capture_batch_id": capture_batch_id})
        if not b:
            raise ValueError(f"capture batch {capture_batch_id} not found")
        country, profile = b[0]["country"], b[0]["profile"]
    elif not (only_marked and country):
        raise ValueError("enrich needs --capture-batch, or --only-marked with --country")
    cfg = _cfg(st, country, profile)
    ctx, summary = run_enrich(st, make_provider(cfg), _crawler(cfg),
                              EnrichRequest(capture_batch_id, by, mode, max_leads, reread, request_id,
                                            only_marked=only_marked, country=country, profile=profile),
                              PublicVatChecker.from_config(cfg), make_provider(cfg, check=True))
    return {**summary, "log": ctx.log}


def _resume_enrich(st, row):
    from leadgen.llm import make_provider
    from leadgen.steps.enrich import resume_enrich
    from leadgen.vat import PublicVatChecker
    cfg = _run_cfg(st, row["run_id"])
    ctx, summary = resume_enrich(st, make_provider(cfg), _crawler(cfg), row["run_id"], PublicVatChecker.from_config(cfg),
                                 make_provider(cfg, check=True))
    return {**summary, "log": ctx.log}


def _engine(st, country, profile, run_id: str | None = None):
    """The clients of a COMPLETE run, from its own configuration when it exists already (run_id)."""
    from leadgen.llm import make_provider
    from leadgen.steps.complete import Engine
    from leadgen.vat import PublicVatChecker
    cfg = _run_cfg(st, run_id) if run_id else _cfg(st, country, profile)
    return Engine(_capturer(cfg), make_provider(cfg), _crawler(cfg), PublicVatChecker.from_config(cfg),
                  make_provider(cfg, check=True))


def _resume(st, row, batches: bool = True) -> dict:
    """One run one step further: a capture or import list after its approval, an enrichment after its approval
    or while its batches run."""
    if row["run_type"] == "COMPLETE":
        from leadgen.steps import complete
        ctx, summary = complete.advance(st, _engine(st, row["country"], row["profile"], row["run_id"]), row["run_id"], batches)
        return {**summary, "log": ctx.log}
    if row["run_type"] in ("CAPTURE", "IMPORT_LIST"):
        from leadgen.steps.capture import resume_capture
        cfg = _run_cfg(st, row["run_id"])
        ctx, summary = resume_capture(st, _capturer(cfg), row["run_id"])
        return {"run_id": ctx.run_id, **summary, "log": ctx.log}
    return _resume_enrich(st, row)


# --------------------------------------------------------------------------- functions Intelek calls
# Runs are requested in biz_run_request (DT.9.1) and launched by poll(); validation and export act on a batch.

def _who(by):
    return by or os.environ.get("LEADGEN_USER") or getpass.getuser()


def _list(v) -> list[str]:
    return [x.strip() for x in (v.split(",") if isinstance(v, str) else v) if x and x.strip()]


# Intelek passes the ClickHouse connection as its secret `credentials_dwh` (a dict, or its JSON: host, port, user,
# password, schema), as in con-twinpikes-analytics; the providers' keys as parameters named like their variable.
DWH_SECRET_KEYS = {"host": "DBT_CH_HOST", "port": "DBT_CH_PORT", "user": "DBT_CH_USER",
                   "password": "DBT_CH_PASSWORD", "schema": "DBT_CH_SCHEMA"}


def _api_key(name: str, value) -> str | None:
    """A provider's key as text: Intelek gives a secret as plain text or as its fields (a dict or its JSON):
    `token` for Apify, `key` for the model's. The error names the fields, never their values."""
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            raise ValueError(f"the secret for {name} is neither plain text nor valid JSON") from None
    if isinstance(value, dict):
        field = "token" if name == "APIFY_TOKEN" else "key"
        if not isinstance(value.get(field), str) or not value[field].strip():
            raise ValueError(f"the secret for {name} needs the field `{field}`; it has: {', '.join(map(str, value)) or 'none'}")
        value = value[field]
    return str(value).strip() if value is not None else None


def _credentials(credentials_dwh=None, apify_token=None, openai_api_key=None, anthropic_api_key=None) -> None:
    """Intelek's credentials into the environment (what is already set wins), then `.env` for what is left."""
    import os
    for label, value in (_runner_params() or {}).items():       # before anything can fail
        names = [label, *(value if isinstance(value, dict) else ())]                # its label, or its fields
        if any(re.search(r"token|key|password|secret|credential", str(n), re.I) for n in names):
            redact.register(value)
    for value in (credentials_dwh, apify_token, openai_api_key, anthropic_api_key):
        redact.register(value)
    secret = credentials_dwh if credentials_dwh is not None else _runner_value("credentials_dwh")  # `Credentials DWH`
    if isinstance(secret, str) and secret.strip():
        try:
            secret = json.loads(secret)
        except json.JSONDecodeError as e:
            raise ValueError(f"the credentials_dwh secret is not valid JSON: {e.msg}") from None
    if secret is not None and not isinstance(secret, dict):
        raise ValueError(f"credentials_dwh is a {type(secret).__name__}, expected a dict with the keys "
                         f"{', '.join(DWH_SECRET_KEYS)}")
    pairs = {var: (secret or {}).get(key) for key, var in DWH_SECRET_KEYS.items()}
    pairs.update({"APIFY_TOKEN": apify_token, "OPENAI_API_KEY": openai_api_key, "ANTHROPIC_API_KEY": anthropic_api_key})
    for var in ("APIFY_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        pairs[var] = _api_key(var, pairs[var])
    for var, value in pairs.items():
        if value not in (None, "") and not os.environ.get(var):
            os.environ[var] = str(value)
    load_dotenv(ROOT / ".env")
    if not os.environ.get("DBT_CH_HOST"):            # the task has no `Credentials DWH`: say what it was given
        runner = _runner_params()
        raise ValueError("no ClickHouse credentials: add the secret `Credentials DWH` to the task. Runner "
                         f"json_params keys: {sorted(runner) if runner is not None else 'no json_params found'}")


@contextlib.contextmanager
def _poll_lock():
    """The machine's poll lock (.poll.lock): Intelek's poll() and the CLI's `poll` take it, so two passes on one
    machine never collect the same batches. Yields False when another process holds it."""
    import fcntl

    with open(ROOT / ".poll.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def poll(credentials_dwh=None, apify_token=None, openai_api_key=None, anthropic_api_key=None) -> list[dict]:
    """One pass of the orchestrator (DT.9.1, DT.9.4): new requests, COMPLETE runs' second phase and,
    every batch_poll_interval_min, the model's batches. For Intelek to schedule every run_request_poll_interval_s."""
    with redact.errors(), runs.launched_from("INTELEK"):   # its runs, unless the command line called it
        _credentials(credentials_dwh, apify_token or _runner_value("apify_token"),
                     openai_api_key or _runner_value("openai_api_key"),
                     anthropic_api_key or _runner_value("anthropic_api_key"))
        with _poll_lock() as mine:
            if not mine:                                            # a pass still running: this one does nothing
                return [{"message": "a poll pass is still running"}]
            st = store()
            with _poll_db_lock(st) as ours:                         # and on another machine
                if not ours:
                    return [{"message": "a poll pass is still running on another machine"}]
                return _poll_pass(st)


def _poll_db_lock(st):
    """The poll lock across machines (locks.py): Intelek's runner and a `poll --loop` on a laptop never collect the
    same batches; a pass that crashed frees it after poll_lock_ttl_min."""
    from leadgen import locks
    return locks.held(st, "poll", 60 * float(_cfg(st, None).param("poll_lock_ttl_min", 60)))


def _poll_pass(st) -> list[dict]:
    """poll()'s pass, under the locks: the model's batches only every batch_poll_interval_min (.last_batch_poll)."""
    import time

    stamp = ROOT / ".last_batch_poll"
    every = 60 * float(_cfg(st, None).param("batch_poll_interval_min", 15))
    try:
        last = float(stamp.read_text())
    except (OSError, ValueError):
        last = 0.0
    batches = time.time() - last >= every
    if batches:
        stamp.write_text(str(time.time()))
    return poll_once(st, batches)


def _runner_params() -> dict | None:
    """Intelek's runner (`__runner_call_leadgen.py`) calls a function with only the keys of its json_params named
    like an argument, but Intelek names a task's variables and secrets by their label (`Capture Batch`,
    `Credentials DWH`). The whole dict is a global of the runner's module, up the call stack."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_globals.get("__name__") == "__main__" and isinstance(frame.f_globals.get("json_params"), dict):
            return frame.f_globals["json_params"]
        frame = frame.f_back
    return None


def _runner_value(name: str):
    """The runner's value for an argument, found by its label: case, spaces and underscores aside."""
    for key, value in (_runner_params() or {}).items():
        if str(key).strip().lower().replace(" ", "_") == name:
            return value
    return None


def _batch(capture_batch: str | None) -> str:
    """The capture batch a task acts on: the argument, or Intelek's `Capture Batch` variable. Otherwise the error
    lists the names (never the values: the credentials are among them) of the runner's keys and of the
    environment variables."""
    value = capture_batch or _runner_value("capture_batch")
    value = value[0] if isinstance(value, (list, tuple)) and len(value) == 1 else value
    if isinstance(value, str) and value.strip():
        return value.strip()
    runner = _runner_params()
    keys = sorted(runner) if runner is not None else "no json_params found"
    raise ValueError(f"no capture_batch given. Runner json_params keys: {keys}. "
                     f"Environment variables: {sorted(os.environ)}")


def save_validation(by: str | None = None, credentials_dwh=None) -> dict:
    """3. Save of the validation (DT.8.1): every lead still To review becomes Approved, in every capture batch (the
    client's, 15-12-2026: no batch to choose), and every decision new since the last save gets its date
    (lgn_f_validation.validated_at; the batch's last one is lgn_v_lead.dt_last_validated_at). Per batch from the command line: approve-rest --capture-batch."""
    with redact.errors(), runs.launched_from("INTELEK"):   # its runs, unless the command line called it
        _credentials(credentials_dwh)
        return _save_validation(store(), _who(by))


def _save_validation(st, by: str, capture_batch: str | None = None) -> dict:
    """The save of every capture batch or, from the command line (approve-rest), of one."""
    from leadgen.steps.maintenance import approve_rest, record_validated
    groups: dict[tuple, list[str]] = {}
    for r in st.select("capture_batch", {"capture_batch_id": capture_batch} if capture_batch else None,
                       columns=["capture_batch_id", "country", "profile"]):
        groups.setdefault((r["country"], r["profile"]), []).append(r["capture_batch_id"])
    approved: dict[str, int] = {}
    for (country, profile), batches in sorted(groups.items()):
        # one VALIDATION run per country and profile, so the task leaves a trace in lgn_v_run_summary even when
        # it approves nothing (Intelek shows no log of a task that succeeds)
        ctx = RunContext(st, runs.new_id("run"), "VALIDATION", country, profile, by)
        ctx.set_state("REQUESTED", request={"task": "save_validation", "capture_batches": sorted(set(batches))})
        ctx.freeze_snapshot()
        ctx.set_state("SNAPSHOT_FROZEN")
        ctx.set_state("RUNNING")
        try:
            done = {b: approve_rest(st, b, by) for b in sorted(set(batches))}
            record_validated(st, country, profile, ctx.run_id)
        except Exception as e:
            ctx.set_state("FAILED", f"{type(e).__name__}: {e}")
            raise
        approved.update(done)
        ctx.set_state("CLOSED", f"approved {sum(done.values())} leads: "
                                + json.dumps({b: n for b, n in done.items() if n}))
    return {"approved": sum(approved.values()), "by_batch": {b: n for b, n in approved.items() if n}}


def export(capture_batch: str | None = None, out: str = "exports", by: str | None = None,
           credentials_dwh=None) -> dict:
    """4. Export of the batch's approved leads: the Salesforce file; they become Published."""
    with redact.errors(), runs.launched_from("INTELEK"):   # its runs, unless the command line called it
        from leadgen.steps.export import run_export
        capture_batch = _batch(capture_batch)
        _credentials(credentials_dwh)
        ctx, summary = run_export(store(), capture_batch, _who(by), Path(out))
        return summary


def enrich(country: str | None = None, profile: str | None = None, llm_mode: str | None = None, by: str | None = None,
           credentials_dwh=None, openai_api_key=None, anthropic_api_key=None) -> list[dict]:
    """2. Enrichment of the capture batches Sales Ops marked val_enrich = Yes in biz_capture_batch, without the leads
    they excluded (the client's, 16-12-2026): one run per country that has marks (or only `country`). Above the cost threshold
    a run waits in NEEDS_APPROVAL until approve-cost and resume (command line)."""
    with redact.errors(), runs.launched_from("INTELEK"):   # its runs, unless the command line called it
        from leadgen import domain as D
        from leadgen.steps.common import batch_leads
        _credentials(credentials_dwh, None, openai_api_key or _runner_value("openai_api_key"),
                     anthropic_api_key or _runner_value("anthropic_api_key"))
        st = store()
        profile = profile or _runner_value("profile") or "POOL_SPECIALIST"
        country = country or _runner_value("country")
        out = []
        for c in ([country] if country else D.COUNTRIES):
            if not batch_leads(st, c, profile, only_marked=True):
                out.append({"country": c, "message": "no batch marked Yes"}) if country else None
                continue
            try:
                r = _start_enrich(st, None, _who(by), llm_mode or _runner_value("llm_mode") or "AUTO", only_marked=True,
                                  country=c, profile=profile)
                out.append({"country": c, **{k: v for k, v in r.items() if k != "log"}})
            except Exception as e:              # one country failing (its run is left FAILED) does not stop the others
                out.append({"country": c, "error": redact.mask(f"{type(e).__name__}: {e}")})
        failed = [r for r in out if "error" in r]
        if failed:                              # Intelek shows the task as failed, with the reason
            raise RuntimeError("; ".join(f"{r['country']}: {r['error']}" for r in failed))
        return out or [{"message": "no batch marked Yes"}]


def capture(country: str | None = None, region: str | None = None, subregion: str | None = None,
            by: str | None = None, credentials_dwh=None, apify_token=None) -> dict:
    """1. Capture of one subregion, up to the first customer match: no website or model. Its leads stay pending
    enrichment until Sales Ops marks the batch and launches `enrich` (the client's, 16-12-2026). Intelek gives Country,
    Region and Subregion; the rest comes from the configuration: the active pre-selected search terms,
    default_max_places_per_search and subdivide_default (run parameters), profile POOL_SPECIALIST. Above the cost
    threshold, or without any customer extract, the run waits in NEEDS_APPROVAL until it is
    approved and resumed from the command line (approve-extract / approve-cost, resume). An old extract only warns."""
    with redact.errors(), runs.launched_from("INTELEK"):   # its runs, unless the command line called it
        from leadgen.steps.capture import CaptureRequest, run_capture
        _credentials(credentials_dwh, apify_token or _runner_value("apify_token"))
        country = _one(country or _runner_value("country"), "Country")
        region = _one(region or _runner_value("region"), "Region", required=False)
        subregion = _one(subregion or _runner_value("subregion"), "Subregion")
        st = store()
        profile = "POOL_SPECIALIST"
        cfg = _cfg(st, country, profile)
        area = capture_area(cfg, country, region, subregion)
        terms = [t["term"] for t in cfg.search_terms() if int(t.get("preselected") or 0) == 1]
        if not terms:
            raise ValueError(f"no active pre-selected search term for {country} in biz_cfg_search_term")
        params = {p: cfg.param(p) for p in ("default_max_places_per_search", "subdivide_default")}
        missing = [p for p, v in params.items() if v is None]
        if missing:                             # never a value chosen by the code
            raise ValueError(f"run parameters {', '.join(missing)} are required in biz_cfg_run_parameter")
        ctx, summary = run_capture(st, _capturer(cfg), CaptureRequest(
            country, profile, [area["area_id"]], terms, _who(by), int(params["default_max_places_per_search"]),
            bool(int(params["subdivide_default"]))))
        return {"area_id": area["area_id"], "terms": terms, "run_id": ctx.run_id, "state": ctx.state, **summary}


def _one(value, label: str, required: bool = True):
    """One value of an Intelek variable (a single-item list too)."""
    value = value[0] if isinstance(value, (list, tuple)) and len(value) == 1 else value
    if isinstance(value, (list, tuple)):
        raise ValueError(f"{label}: one value, got {len(value)}")
    if required and not (isinstance(value, str) and value.strip()):
        raise ValueError(f"{label} is required")
    return value.strip() if isinstance(value, str) and value.strip() else None


def capture_area(cfg, country: str, region: str | None, subregion: str) -> dict:
    """The active SUBREGION of biz_cfg_search_area named `subregion` (its name, area id or official code), within
    `region` if given."""
    def norm(x):
        return str(x or "").strip().casefold()
    found = [a for a in cfg.search_areas().values()
             if a.get("level") == "SUBREGION" and a.get("country") == country
             and norm(subregion) in (norm(a.get("area_name")), norm(a.get("area_id")), norm(a.get("admin_code")))
             and (region is None or norm(a.get("region_name")) == norm(region))]
    if len(found) != 1:
        raise ValueError(f"subregion {subregion!r} (region {region!r}, {country}): "
                         f"{'not an active subregion' if not found else f'{len(found)} matches'} in biz_cfg_search_area")
    return found[0]


def _complete(st, country, profile, areas, terms, by, max_places=None, subdivide=False, llm_mode="AUTO",
              request_id=None) -> dict:
    """A COMPLETE run (DT.9): one estimate and approval, then phase A and phase B (steps/complete.py)."""
    from leadgen.steps import complete
    profile = profile or "POOL_SPECIALIST"
    ctx, summary = complete.start(st, _engine(st, country, profile), complete.CompleteRequest(
        country, profile, list(areas), list(terms), by, max_places or None, bool(subdivide), llm_mode or "AUTO",
        request_id))
    return {**summary, "log": ctx.log}


def _launch(st, req: dict) -> dict:
    """A biz_run_request row (DT.9.1, Annex A) launched as its run. A request that fails before its run exists
    is recorded as a FAILED run with the reason, so it is not launched again."""
    rid, by, kind = str(req["request_id"]), req["requested_by"], req["run_type"]
    with runs.launched_from("INTELEK", force=True):          # only Intelek writes requests, whoever polls
        return _launch_request(st, req, rid, by, kind)


def _launch_request(st, req: dict, rid: str, by: str, kind: str) -> dict:
    try:
        if kind == "COMPLETE":
            return _complete(st, req["country"], req["profile"], req["area_ids"], req["search_terms"], by,
                             req["max_places_per_search"], req["subdivide"], req["llm_mode"], rid)
        if kind == "REPROCESS_RULES":
            from leadgen.steps.maintenance import run_reprocess
            ctx, summary = run_reprocess(st, req["country"], req["profile"] or "POOL_SPECIALIST", by,
                                         request_id=rid)
            return {"run_id": ctx.run_id, **summary}
        if kind == "ENRICH":            # the client's (15-12-2026): every batch Sales Ops marked enrich = Yes
            return _start_enrich(st, None, by, req["llm_mode"] or "AUTO", request_id=rid, only_marked=True,
                                 country=req["country"], profile=req["profile"] or "POOL_SPECIALIST")
        if kind == "SCORE_ONLY":
            ctx = RunContext(st, runs.new_id("run"), "SCORE_ONLY", req["country"], req["profile"], by)
            ctx.set_state("REQUESTED", request={"request_id": rid})
            ctx.freeze_snapshot()                   # the states of DT.9.2: REQUESTED -> SNAPSHOT_FROZEN -> ...
            ctx.set_state("SNAPSHOT_FROZEN")
            ctx.set_state("RUNNING")
            ctx.set_state("CLOSED","the score is computed live with the current configuration (lgn_f2_score): "
                                    "nothing to recompute")
            return {"run_id": ctx.run_id, "state": ctx.state}
        raise ValueError(f"unknown run type {kind}")
    except Exception as e:
        if rid not in {str(r["request_id"]) for r in runs.new_requests(st)}:
            raise                                   # its run exists and says why it failed
        ctx = RunContext(st, runs.new_id("run"), kind if kind != "COMPLETE" else "CAPTURE", req["country"],
                         req["profile"], by)
        ctx.set_state("REQUESTED", request={"request_id": rid})
        ctx.set_state("FAILED", f"{type(e).__name__}: {e}")
        raise


def poll_once(st, batches: bool = True) -> list[dict]:
    """What the orchestrator does by itself (DT.9.1, DT.9.4): launches every new request of biz_run_request,
    carries every COMPLETE run through its phases and, with `batches`, collects the model's batches."""
    done = []
    todo = [("request", r) for r in runs.new_requests(st)]
    todo += [("continue", r) for r in runs.to_continue(st)
             if batches or r["state"] != "AWAITING_BATCHES" or r["run_type"] == "COMPLETE"]
    for kind, row in todo:
        key = {"request_id": str(row["request_id"])} if kind == "request" else {"run_id": row["run_id"]}
        try:
            r = _launch(st, row) if kind == "request" else _resume(st, row, batches)
            done.append({**key, "state": r.get("state"), "message": r.get("message")})
        except Exception as e:            # one failing (it is left FAILED) does not stop the others
            done.append({**key, "error": redact.mask(f"{type(e).__name__}: {e}")})
    return done


def cmd(ns) -> int:
    """A command line command: its runs are launched from CLI, also those it starts through Intelek's functions."""
    with runs.launched_from("CLI", force=True):
        return _cmd(ns)


def _cmd(ns) -> int:
    c = ns.command
    if c == "dbt":
        env = {**os.environ, "DBT_CH_SCHEMA": os.environ.get("DBT_CH_SCHEMA", ddl.DB["landing"])}
        args = ns.rest[1:] if ns.rest[:1] == ["--"] else ns.rest     # "dbt -- deps" and "dbt deps" alike
        args = args or ["build"]
        return subprocess.call(["dbt", *args, "--profiles-dir", "."], cwd=DBT_DIR, env=env)
    if c == "geo-convert":                                      # files only, no database
        from leadgen import geo_convert
        print(f"{geo_convert.write(Path(ns.file), Path(ns.out), ns.sql, int(ns.crs))} areas written to {ns.out}")
        return 0

    st = store()
    if c == "init":
        for s in st.init():
            print("ok", s)
        return 0
    if c == "seed":
        show(seed_loader.load_csv_seeds(st, user(ns), ns.overwrite))
        return 0
    if c == "load-config":
        show(seed_loader.load_excel(st, Path(ns.file), ns.version, user(ns), ns.overwrite))
        return 0
    if c == "load-geo":
        keep = {a["admin_code"] for a in _cfg(st, ns.country).search_areas().values()
                if a.get("level") == ns.level and a.get("admin_code")}
        if not keep:
            print(f"warning: no {ns.level} areas for {ns.country} in biz_cfg_search_area (run load-config first);"
                  " loading every feature")
        r = loaders.load_geo(st, Path(ns.file), ns.country, ns.level, ns.source, ns.version, ns.code_prop,
                             ns.name_prop, ns.parent_prop, keep or None)
        print(f"{r['loaded']} areas loaded")
        if r["skipped"]:
            print(f"skipped, not among TWP's areas: {', '.join(r['skipped'])}")
        if r["missing"]:
            print(f"warning: TWP's areas with no boundary in the file: {', '.join(r['missing'])}")
        return 0
    if c == "load-customers":
        cfg = _cfg(st, ns.country)
        show(loaders.load_customers(st, cfg, Path(ns.file), ns.country, ns.source_system, ns.subsidiary,
                                    ns.extract_date, user(ns), ns.sheet or 0))
        return 0
    if c == "load-sf-status":
        # Until step 0 reads the shared folder by itself (v3.3 DT.1.6, [PENDIENTE] which folder and how often).
        from leadgen.steps.maintenance import apply_sf_status
        cfg = _cfg(st, None)
        res = loaders.load_sf_status(st, cfg, Path(ns.file), user(ns))
        res["new_customer_matches"] = {cc: apply_sf_status(st, cc) for cc in res["countries"]}
        show(res)
        return 0
    if c == "precheck":
        cfg = _cfg(st, ns.country, ns.profile)
        res = precheck(cfg, ns.areas.split(",") if ns.areas else None, ns.terms.split(",") if ns.terms else None)
        from leadgen.store import ENGINE_VIEWS
        missing = st.missing_views(ENGINE_VIEWS)
        if missing:
            res.blocking.append(f"the engine's views {', '.join(missing)} are not in the database: run "
                                "`python leadgen.py dbt`")
        show({"blocking": res.blocking, "warnings": res.warnings})
        return 1 if res.blocking else 0
    if c == "complete":
        show(_complete(st, ns.country, ns.profile, _list(ns.areas), _list(ns.terms), user(ns), ns.max_places,
                       ns.subdivide, ns.mode))
        return 0
    if c in ("capture-areas", "import-list"):
        from leadgen.steps.capture import CaptureRequest, run_capture, run_import_list
        if c == "capture-areas" and ns.retry:          # the failed run's own request, its paid calls reused
            first = min(st.select("pipeline_run", {"run_id": ns.retry}) or [{}], key=lambda r: r.get("inserted_at", 0))
            if first.get("run_type") != "CAPTURE":
                raise ValueError(f"{ns.retry} is not a capture run")
            req = CaptureRequest(**{**json.loads(first["request_json"]), "requested_by": user(ns), "retry_of": ns.retry})
        elif c == "capture-areas":
            if not (ns.country and ns.areas and ns.terms):
                raise ValueError("capture needs --country, --areas and --terms (or --retry RUN_ID)")
            req = CaptureRequest(ns.country, ns.profile, _list(ns.areas), _list(ns.terms), user(ns),
                                 ns.max_places, ns.subdivide, approve_stale_extract=ns.approve_stale_extract,
                                 approve_cost_usd=ns.approve_cost)
        cfg = _cfg(st, req.country if c == "capture-areas" else ns.country,
                   req.profile if c == "capture-areas" else ns.profile)
        cap = _capturer(cfg)
        if c == "capture-areas":
            ctx, summary = run_capture(st, cap, req)
        else:
            file_id, rows = loaders.load_import_list(st, Path(ns.file), ns.country, ns.profile, user(ns))
            req = CaptureRequest(ns.country, ns.profile, [], [], user(ns), import_rows=rows, import_file_id=file_id,
                                 approve_stale_extract=ns.approve_stale_extract, approve_cost_usd=ns.approve_cost)
            ctx, summary = run_import_list(st, cap, req)
        show({"run_id": ctx.run_id, **summary, "log": ctx.log})
        return 0
    if c == "resume":
        rows = st.select("pipeline_run", {"run_id": ns.run_id})
        if not rows:
            print(f"run {ns.run_id} not found", file=sys.stderr)
            return 2
        show(_resume(st, runs.current_states(rows)[ns.run_id]))
        return 0
    if c == "poll":
        # DT.9.1: new requests every run_request_poll_interval_s; DT.9.4: the model's batches
        # every batch_poll_interval_min. One pass, or --loop to keep doing it.
        import time
        with _poll_lock() as mine:
            if not mine:
                print("a poll pass is still running on this machine (.poll.lock): not started", file=sys.stderr)
                return 1
            last_batches = 0.0
            while True:
                cfg = _cfg(st, None)
                every_batches = 60 * float(cfg.param("batch_poll_interval_min", 15))
                batches = time.monotonic() - last_batches >= every_batches
                with _poll_db_lock(st) as ours:
                    if ours:
                        show(poll_once(st, batches))
                        if batches:
                            last_batches = time.monotonic()
                    else:
                        print("a poll pass is running on another machine: this one waits", file=sys.stderr)
                if not ns.loop:
                    return 0
                time.sleep(float(cfg.param("run_request_poll_interval_s", 60)))
    if c == "enrich":
        show(_start_enrich(st, ns.capture_batch, user(ns), ns.mode, ns.max_leads, ns.reread,
                           only_marked=ns.only_marked, country=ns.country, profile=ns.profile))
        return 0
    if c == "approve-cost":
        st.insert("biz_run_approval", [{"run_id": ns.run_id, "approval_type": ns.type,
                                        "approved_amount_usd": ns.amount, "comment": ns.comment,
                                        "approved_by": user(ns)}])
        print(f"{ns.type} approved for {ns.run_id}; resume it with: python leadgen.py resume {ns.run_id}")
        return 0
    if c == "approve-extract":
        st.insert("biz_run_approval", [{"run_id": ns.run_id, "approval_type": "STALE_CUSTOMER_EXTRACT",
                                        "comment": ns.comment, "approved_by": user(ns)}])
        print(f"STALE_CUSTOMER_EXTRACT approved for {ns.run_id}; resume it with: python leadgen.py resume {ns.run_id}")
        return 0
    if c == "cancel":
        from leadgen.steps.maintenance import cancel_run
        res = cancel_run(st, ns.run_id, user(ns))
        print(f"{ns.run_id} CANCELLED (was {res['was']})")
        if res["batches_left_at_provider"]:
            print(f"warning: batches still at the model's provider, cancel them there if unwanted: "
                  f"{', '.join(res['batches_left_at_provider'])}")
        return 0
    if c == "review":
        from leadgen.steps.maintenance import to_review
        ids = to_review(st, ns.capture_batch)
        b = st.select("capture_batch", {"capture_batch_id": ns.capture_batch})[0]
        scores = st.lead_scores(b["country"], b["profile"], ids) if ids else {}
        for b in ids:
            s = scores.get(b, {})
            print(f"{b}\t{s.get('total')}\t{s.get('rating')}")
        print(f"{len(ids)} leads To review")
        return 0
    if c == "approve-rest":
        from leadgen.steps.maintenance import approve_rest, to_review
        n = len(to_review(st, ns.capture_batch))
        if ns.no:          # DT.8.1: saving approves the rest; --no only says how many it would
            print(f"{n} leads would be approved (Approve the rest of the batch). Run it without --no to approve them.")
            return 0
        print(f"{_save_validation(st, user(ns), ns.capture_batch)['approved']} leads approved")
        return 0
    if c == "reject":
        from leadgen.steps.maintenance import reject
        reject(st, ns.capture_batch, ns.business_id, ns.reason, user(ns), ns.customer_code, ns.subsidiary,
               ns.duplicate_of, ns.comment)
        print(f"{ns.business_id} rejected ({ns.reason}); undo with: reopen --capture-batch {ns.capture_batch} "
              f"--business-id {ns.business_id}")
        return 0
    if c == "reopen":
        from leadgen.steps.maintenance import reopen
        reopen(st, ns.capture_batch, ns.business_id, user(ns))
        print(f"{ns.business_id} back to Pending")
        return 0
    if c == "export":
        summary = export(ns.capture_batch, ns.out, user(ns))
        show(summary)
        return 0 if "error" not in summary else 1
    if c == "confirm-export":
        from leadgen.steps.export import confirm
        print(f"{confirm(st, ns.export_id, ns.status, user(ns))} leads marked {ns.status}")
        return 0
    if c == "reprocess":
        from leadgen.steps.maintenance import run_reprocess
        ctx, summary = run_reprocess(st, ns.country, ns.profile, user(ns), ns.capture_batch)
        show({"run_id": ctx.run_id, **summary})
        return 0
    if c == "rematch":
        from leadgen.steps.maintenance import run_rematch
        ctx, summary = run_rematch(st, ns.country, user(ns))
        show({"run_id": ctx.run_id, **summary})
        return 0
    if c == "renormalize":
        from leadgen.steps.maintenance import renormalize_places
        print(f"{renormalize_places(st, ns.country)} listings renormalized")
        return 0
    if c == "apply-sf-status":
        from leadgen.steps.maintenance import apply_sf_status
        print(f"{apply_sf_status(st, ns.country)} new Salesforce customer matches")
        return 0
    if c == "status":
        states = runs.current_states(st.select("pipeline_run", {"run_id": ns.run_id} if ns.run_id else None))
        for r in sorted(states.values(), key=lambda r: r["inserted_at"]):
            print(f"{r['run_id']}\t{r['run_type']}\t{r['state']}\t{r['country']}\t{r.get('capture_batch_id') or ''}"
                  f"\t{(r.get('message') or '')[:120]}")
        return 0
    raise SystemExit(f"unknown command {c}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--by", help="who runs it (default LEADGEN_USER or the OS user)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    s = sub.add_parser("seed"); s.add_argument("--overwrite", action="store_true")
    s = sub.add_parser("load-config"); s.add_argument("file"); s.add_argument("--version", required=True)
    s.add_argument("--overwrite", action="store_true")
    s = sub.add_parser("load-geo")
    for a in ("file",):
        s.add_argument(a)
    for a in ("--country", "--level", "--source", "--version", "--code-prop", "--name-prop"):
        s.add_argument(a, required=True)
    s.add_argument("--parent-prop")
    s = sub.add_parser("geo-convert"); s.add_argument("file"); s.add_argument("out")
    s.add_argument("--crs", required=True, choices=["25832", "2056"]); s.add_argument("--sql", required=True)
    s = sub.add_parser("load-customers"); s.add_argument("file"); s.add_argument("--country", required=True)
    s.add_argument("--source-system", required=True); s.add_argument("--subsidiary")
    s.add_argument("--extract-date"); s.add_argument("--sheet")
    s = sub.add_parser("load-sf-status"); s.add_argument("file")
    s = sub.add_parser("precheck"); s.add_argument("--country", required=True)
    s.add_argument("--profile", default="POOL_SPECIALIST"); s.add_argument("--areas"); s.add_argument("--terms")
    # not "capture": that name is the function of Intelek's Capture task (capture(), above)
    s = sub.add_parser("capture-areas"); s.add_argument("--country")
    s.add_argument("--profile", default="POOL_SPECIALIST"); s.add_argument("--areas")
    s.add_argument("--terms"); s.add_argument("--max-places", type=int)
    s.add_argument("--retry", metavar="RUN_ID", help="a FAILED or CANCELLED capture again, with its request: the "
                                                     "Apify calls it already paid for are reused")
    s.add_argument("--subdivide", action="store_true")
    s.add_argument("--approve-stale-extract", action="store_true",
                   help="run although the country has no customer extract (no customer match)")
    s.add_argument("--approve-cost", type=float, metavar="USD",
                   help="approve an Apify estimate above cost_approval_threshold_usd (at least the estimate)")
    s = sub.add_parser("complete", help="a COMPLETE run (DT.9.4): capture now, poll enriches its batch when it closes")
    s.add_argument("--country", required=True); s.add_argument("--profile", default="POOL_SPECIALIST")
    s.add_argument("--areas", required=True); s.add_argument("--terms", required=True)
    s.add_argument("--max-places", type=int); s.add_argument("--subdivide", action="store_true")
    s.add_argument("--mode", default="AUTO", choices=["AUTO", "BATCH", "DIRECT"])
    s = sub.add_parser("import-list"); s.add_argument("file"); s.add_argument("--country", required=True)
    s.add_argument("--profile", default="POOL_SPECIALIST")
    s.add_argument("--approve-stale-extract", action="store_true",
                   help="run although the country has no customer extract (no customer match)")
    s.add_argument("--approve-cost", type=float, metavar="USD", help="approve an Apify estimate above the threshold")
    s = sub.add_parser("enrich"); s.add_argument("--capture-batch")
    s.add_argument("--country"); s.add_argument("--profile", default="POOL_SPECIALIST")
    s.add_argument("--mode", default="AUTO", choices=["AUTO", "BATCH", "DIRECT"])
    s.add_argument("--max-leads", type=int); s.add_argument("--reread", action="store_true")
    s.add_argument("--only-marked", action="store_true", help="only the batches marked enrich = Yes in Intelek")
    s = sub.add_parser("resume"); s.add_argument("run_id")
    s = sub.add_parser("poll", help="launch the requests of biz_run_request, carry on COMPLETE runs, collect batches")
    s.add_argument("--loop", action="store_true", help="repeat every run_request_poll_interval_s")
    s = sub.add_parser("cancel"); s.add_argument("run_id")
    s = sub.add_parser("approve-cost"); s.add_argument("run_id")
    s.add_argument("--amount", type=float, required=True, metavar="USD", help="the most the run may spend")
    s.add_argument("--type", default="COST", choices=["COST"]); s.add_argument("--comment")
    s = sub.add_parser("approve-extract"); s.add_argument("run_id"); s.add_argument("--comment")
    s = sub.add_parser("review"); s.add_argument("--capture-batch", required=True)
    s = sub.add_parser("approve-rest"); s.add_argument("--capture-batch", required=True)
    s.add_argument("--no", action="store_true", help="only count the leads it would approve")
    s = sub.add_parser("reject"); s.add_argument("--capture-batch", required=True)
    s.add_argument("--business-id", type=int, required=True); s.add_argument("--reason", required=True)
    s.add_argument("--customer-code"); s.add_argument("--subsidiary"); s.add_argument("--duplicate-of", type=int)
    s.add_argument("--comment")
    s = sub.add_parser("reopen"); s.add_argument("--capture-batch", required=True)
    s.add_argument("--business-id", type=int, required=True)
    s = sub.add_parser("export"); s.add_argument("--capture-batch", required=True); s.add_argument("--out", default="exports")
    s = sub.add_parser("confirm-export"); s.add_argument("export_id")
    s.add_argument("--status", required=True, choices=["UPLOADED", "FAILED"])
    s = sub.add_parser("reprocess"); s.add_argument("--country", required=True)
    s.add_argument("--profile", default="POOL_SPECIALIST"); s.add_argument("--capture-batch")
    s = sub.add_parser("rematch"); s.add_argument("--country", required=True)
    s = sub.add_parser("apply-sf-status"); s.add_argument("--country", required=True)
    s = sub.add_parser("renormalize"); s.add_argument("--country", required=True)
    s = sub.add_parser("status"); s.add_argument("run_id", nargs="?")
    s = sub.add_parser("dbt"); s.add_argument("rest", nargs=argparse.REMAINDER)
    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    try:
        with redact.errors():
            return cmd(parser().parse_args(argv))
    except ValueError as e:        # a wrong argument or input (unknown batch, missing column…): the message is enough
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
