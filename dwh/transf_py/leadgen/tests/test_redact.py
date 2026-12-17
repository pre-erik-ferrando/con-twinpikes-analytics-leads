"""No secret in an error, on screen or in the database (2026-12-17: a password was shown in Intelek's error and
written in pipeline_run)."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import traceback
from pathlib import Path
from urllib.parse import quote_plus

import pytest
import requests

from leadgen import apify, redact
from leadgen.store import MemoryStore

ROOT = Path(__file__).resolve().parents[4]
SECRET = "Pa55/wörd+x&9"
FORMS = (SECRET, quote_plus(SECRET), json.dumps(SECRET)[1:-1])


@pytest.fixture(autouse=True)
def _only_this_secret(monkeypatch):
    monkeypatch.setattr(redact, "_registered", set())
    for v in redact.SECRET_VARS:
        monkeypatch.delenv(v, raising=False)


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location("leadgen_cli", ROOT / "leadgen.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _clean(text: str) -> bool:
    return not any(f in text for f in FORMS)


class _Leaky:
    """The worst library: its error carries the secret as it is and inside a URL."""
    build = ""

    def run(self, actor_in, max_charge_usd):
        try:
            raise KeyError(SECRET)
        except KeyError as e:
            raise requests.HTTPError(f"401 for url: https://x.test/runs?token={quote_plus(SECRET)}&a=1 ({SECRET})") from e


@pytest.mark.parametrize("secret", [{"token": SECRET}, {"user": "someone@x.test", "password": SECRET}, SECRET])
def test_the_error_intelek_shows_and_the_database_never_have_the_secret(store, cli, monkeypatch, secret):
    monkeypatch.setattr(cli, "store", lambda: store)
    monkeypatch.setattr(cli, "load_dotenv", lambda path: None)
    monkeypatch.setattr(cli, "_capturer", lambda cfg: _Leaky())
    monkeypatch.setenv("DBT_CH_HOST", "h")
    monkeypatch.setenv("APIFY_TOKEN", "")
    monkeypatch.setattr("leadgen.steps.capture.extract_check", lambda *a: (None, None))
    with pytest.raises(Exception) as e:
        cli.capture("AT", "Salzburg", "Salzburg(Stadt)", by="ops", apify_token=secret)
    shown = "".join(traceback.format_exception(e.type, e.value, e.tb))
    assert _clean(shown) and _clean(json.dumps(store.tables, default=str, ensure_ascii=False))
    if not (isinstance(secret, dict) and "password" in secret):          # that one stops before calling Apify
        assert "***" in shown
        failed = store.select("pipeline_run", {"state": "FAILED"})
        assert len(failed) == 1 and "***" in failed[0]["message"]


def test_an_error_whose_text_is_not_in_its_args_is_replaced():
    class Odd(Exception):
        def __str__(self):
            return f"odd {SECRET}"
    redact.register(SECRET)
    with pytest.raises(RuntimeError, match=r"Odd: odd \*\*\*") as e:
        with redact.errors():
            raise Odd()
    assert _clean("".join(traceback.format_exception(e.type, e.value, e.tb)))


def test_an_ordinary_error_is_left_as_it_is():
    redact.register(SECRET)
    with pytest.raises(ValueError, match="^region is required$"):
        with redact.errors():
            raise ValueError("region is required")


def test_nothing_known_is_still_masked_where_a_secret_goes():
    assert redact.mask("GET https://x.test/a?token=abc&b=1") == "GET https://x.test/a?token=***&b=1"
    assert redact.mask("clickhouse://me:hunter2@host:8123/db") == "clickhouse://me:***@host:8123/db"
    assert redact.mask("Authorization: Bearer abcdef123") == "Authorization: Bearer ***"


def test_every_row_written_is_masked_also_inside_lists_and_updates():
    redact.register({"host": "db.host.test", "password": SECRET})
    s = MemoryStore()
    s.insert("pipeline_run", [{"run_id": "r", "run_type": "CAPTURE", "state": "FAILED", "country": "AT", "requested_by": "ops",
                               "profile": "POOL_SPECIALIST", "message": f"db.host.test {SECRET}"}])
    assert s.select("pipeline_run")[0]["message"] == "db.host.test ***"      # the host is not a secret
    assert redact.values([{"a": [SECRET, {"b": SECRET}], "n": 1}]) == [{"a": ["***", {"b": "***"}], "n": 1}]


def test_an_update_is_masked_too(store):
    redact.register(SECRET)
    store.insert("biz_run_approval", [{"run_id": "r", "approval_type": "COST", "approved_by": "ops"}])
    store.update("biz_run_approval", 1, {"comment": f"x {SECRET}"})
    assert store.select("biz_run_approval")[0]["comment"] == "x ***"


def test_what_the_command_line_prints_is_masked(cli, capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    cli.show({"error": f"bad key {SECRET}"})
    assert _clean(capsys.readouterr().out)


# --------------------------------------------------------------------------- the repository itself
def _tracked(*patterns):
    out = subprocess.run(["git", "ls-files", *patterns], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / f for f in out.splitlines() if (ROOT / f).is_file()]


def test_no_code_puts_a_secret_in_a_url():
    name = r"(?:access_?token|token|api_?key|apikey|password|secret)"
    bad = re.compile(rf"params\s*=\s*\{{[^}}]*[\"']{name}[\"']\s*:|[?&]{name}=\{{", re.I)
    files = [f for f in _tracked("*.py") if f.name != Path(__file__).name]
    assert files and not [str(f.relative_to(ROOT)) for f in files if bad.search(f.read_text(encoding="utf-8"))]
    assert bad.search('get(url, params={"token": t})') and bad.search('f"{u}?token={t}"')
    assert "Authorization" in apify.ApifyCapturer("t0ken", "", session=object()).auth


def test_no_secret_is_written_in_the_repository():
    bad = re.compile(r"apify_api_[A-Za-z0-9]{20,}|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}"
                     r"|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----")
    found = []
    for f in _tracked():
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue                                     # a binary (the Word definitions)
        if bad.search(text):
            found.append(str(f.relative_to(ROOT)))
    assert not found
    assert not [f for f in _tracked() if f.name == ".env"]
