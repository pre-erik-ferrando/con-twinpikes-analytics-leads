"""No secret in an error, a log or the database: every one is shown as ***.

On 2026-12-17 a wrong secret travelled in a URL, and the library's error showed it in Intelek and in
pipeline_run. Three barriers since then, none of which depends on where the text comes from:
- `errors()`: every exception that leaves leadgen.py, for Intelek or the terminal;
- `values()`: every row the store writes;
- `mask()`: every message of a run and everything the command line prints.
A secret is known because `register` was given it (Intelek's) or because it is in SECRET_VARS (`.env`).
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import quote, quote_plus

MASK = "***"
SECRET_VARS = ("DBT_CH_PASSWORD", "APIFY_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OUTLINE_API_TOKEN")
NOT_SECRET = {"host", "port", "user", "username", "schema", "database"}    # fields of a secret that are not one
MIN_LENGTH = 6          # a shorter value would also hide ordinary text

_registered: set[str] = set()
# secrets nobody registered, by where they are: a URL's parameter, its user:password@, or an authorization header
_PATTERNS = (
    (re.compile(r"(?i)([?&](?:access_?token|token|api_?key|key|password|pwd|secret)=)[^&\s\"'<>]+"), r"\1" + MASK),
    (re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)[^/\s@]+(?=@)"), r"\1" + MASK),
    (re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/=-]{6,}"), r"\1" + MASK),
)


def register(secret) -> None:
    """A secret as Intelek gives it: text, its fields (a dict) or their JSON. Everything in it but NOT_SECRET."""
    if isinstance(secret, dict):
        for field, value in secret.items():
            if str(field).strip().lower() not in NOT_SECRET:
                register(value)
    elif isinstance(secret, (list, tuple)):
        for value in secret:
            register(value)
    elif isinstance(secret, str) and secret.strip():
        try:
            parsed = json.loads(secret)
        except ValueError:
            parsed = None
        if isinstance(parsed, (dict, list)):
            register(parsed)
        else:
            _registered.add(secret.strip())


def _known() -> list[str]:
    """Every known secret in the forms it can take in a text, the longest first."""
    out = set()
    for s in _registered | {os.environ.get(v, "").strip() for v in SECRET_VARS}:
        if len(s) >= MIN_LENGTH:
            out |= {s, quote(s), quote(s, safe=""), quote_plus(s), json.dumps(s)[1:-1],
                    json.dumps(s, ensure_ascii=False)[1:-1], repr(s)[1:-1]}
    return sorted(out, key=len, reverse=True)


def _replace(text: str, known: list[str]) -> str:
    for s in known:
        if s in text:
            text = text.replace(s, MASK)
    return text


def mask(text):
    """A message without secrets: the known ones, and whatever sits where a secret goes (_PATTERNS)."""
    if not isinstance(text, str):
        return text
    text = _replace(text, _known())
    for pattern, shown in _PATTERNS:
        text = pattern.sub(shown, text)
    return text


def values(rows: list[dict]) -> list[dict]:
    """Rows about to be written, without known secrets. Not _PATTERNS: a website's own text stays as it is."""
    known = _known()
    if not known:
        return rows

    def clean(v):
        if isinstance(v, str):
            return _replace(v, known)
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return type(v)(clean(x) for x in v)
        return v
    return [{k: clean(v) for k, v in r.items()} for r in rows]


class errors:
    """`with errors():` an exception that leaves the block shows no secret, nor do the ones that caused it."""

    def __enter__(self):
        return self

    def __exit__(self, _type, exc, _tb) -> bool:
        seen, todo, dirty = set(), [exc], False
        while todo:
            e = todo.pop()
            if e is None or id(e) in seen:
                continue
            seen.add(id(e))
            todo += [e.__cause__, e.__context__]
            if mask(str(e)) == str(e) and mask(repr(e.args)) == repr(e.args):
                continue
            e.args = tuple(mask(a) if isinstance(a, str) else a for a in e.args)
            dirty = dirty or mask(str(e)) != str(e)         # its text does not come (only) from its args
        if dirty:
            raise RuntimeError(f"{type(exc).__name__}: {mask(str(exc))}") from None
        return False
