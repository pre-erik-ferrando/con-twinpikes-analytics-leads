"""Locks across processes and machines, on the database (ops.engine_lock), insert-only like every engine table.

A process claims a lock by inserting a CLAIM row, then reads the live claims of that lock: the earliest one (by the
server's time, then by holder) wins; a loser inserts its RELEASE and gets nothing. The winner releases when done. A
claim older than its time to live counts as dead (a process that crashed holding it), so a lock is never held for
ever. Two claims in the same millisecond are ordered by holder, so exactly one wins.

Used where a file lock (one machine) is not enough: the poll pass, which collects the model's batches and pays for
retries (Intelek's runner and a `poll --loop` elsewhere), and the max + 1 numbering of pk_row in the tables Intelek
reads (two captures that finish together).
"""
from __future__ import annotations

import contextlib
import time
import uuid
from datetime import timedelta


def claim(store, name: str, ttl_s: float) -> str | None:
    """The holder id if this process now holds the lock, else None (its claim is released at once)."""
    holder = uuid.uuid4().hex
    store.insert("engine_lock", [{"lock_name": name, "holder": holder, "action": "CLAIM"}])
    since = store.now() - timedelta(seconds=ttl_s)
    rows = store.select("engine_lock", {"lock_name": name})
    released = {r["holder"] for r in rows if r["action"] == "RELEASE"}
    live = [r for r in rows if r["action"] == "CLAIM" and r["holder"] not in released and _naive(r["inserted_at"]) >= _naive(since)]
    first = min(live, key=lambda r: (_naive(r["inserted_at"]), r["holder"]), default=None)
    if first is not None and first["holder"] == holder:
        return holder
    release(store, name, holder)
    return None


def release(store, name: str, holder: str) -> None:
    store.insert("engine_lock", [{"lock_name": name, "holder": holder, "action": "RELEASE"}])


@contextlib.contextmanager
def held(store, name: str, ttl_s: float):
    """`with held(...) as mine:` mine is True while this process holds the lock, False if another one does."""
    holder = claim(store, name, ttl_s)
    try:
        yield holder is not None
    finally:
        if holder is not None:
            release(store, name, holder)


@contextlib.contextmanager
def waited(store, name: str, ttl_s: float, wait_s: float, step_s: float = 0.2, sleep=time.sleep):
    """held(), retried for up to wait_s seconds: for short sections (numbering a few rows). TimeoutError after."""
    deadline = time.monotonic() + wait_s
    while True:
        holder = claim(store, name, ttl_s)
        if holder is not None:
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"lock {name} is held by another process")
        sleep(step_s)
    try:
        yield
    finally:
        release(store, name, holder)


def _naive(value):
    """The server's time without a zone (the client may give one), to compare claims."""
    return value.replace(tzinfo=None) if getattr(value, "tzinfo", None) else value
