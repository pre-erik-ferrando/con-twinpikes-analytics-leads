"""One launch for the whole run (definition v3.3, DT.9.1 and DT.9.4): `leadgen.py run` is a capture that
enriches its batch when it closes. The chain is kept in the capture's request (`then_enrich`), so
`resume <capture run>` always knows what comes next: the capture if it waits for approval, else the
enrichment of its batch (started, or resumed while it waits for approval or for the model's batches)."""
from __future__ import annotations

import json

from .. import runs


def _first(rows: list[dict]) -> dict:
    return min(rows, key=lambda r: r["inserted_at"]) if rows else {}


def enrich_run(store, capture_batch_id: str) -> dict | None:
    """The batch's latest enrichment run (its current row), if any."""
    rows = [r for r in store.select("pipeline_run", {"capture_batch_id": capture_batch_id}) if r["run_type"] == "ENRICH"]
    states = runs.current_states(rows)
    starts = {rid: _first([r for r in rows if r["run_id"] == rid])["inserted_at"] for rid in states}
    return states[max(starts, key=starts.get)] if states else None


def next_action(store, run_id: str) -> tuple[str, dict]:
    """What `resume` does for a run started with `run`:
    ("capture", capture row)  the capture is not closed: resume it (it says what is missing);
    ("start_enrich", {capture_batch_id, llm_mode, max_leads, requested_by})  closed, batch not enriched yet;
    ("enrich", enrich row)    the enrichment exists: resume it, or report it if it ended (CLOSED, FAILED…);
    ("single", row)           not a chained run: plain resume."""
    rows = store.select("pipeline_run", {"run_id": run_id})
    if not rows:
        raise ValueError(f"run {run_id} not found")
    cur = runs.current_states(rows)[run_id]
    request = json.loads(_first(rows).get("request_json") or "{}")
    chain = request.get("then_enrich")
    if cur["run_type"] != "CAPTURE" or not chain:
        return "single", cur
    if cur["state"] != "CLOSED":
        return "capture", cur
    enr = enrich_run(store, cur["capture_batch_id"])
    if enr is None:
        return "start_enrich", {"capture_batch_id": cur["capture_batch_id"], "requested_by": cur["requested_by"],
                                "llm_mode": chain.get("llm_mode") or "AUTO", "max_leads": chain.get("max_leads")}
    return "enrich", enr
