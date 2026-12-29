"""Optionale, gekürzte Belege aus der internen Trace-Schnittstelle von HA.

Der WebSocket-Client liefert nur den Wert von „result“ und begrenzt die Wartezeit.
Die Daten aus der Oberfläche können Geheimnisse enthalten. Deshalb gelangen nur
ausgewählte Felder in den Bericht. Ein Fehler hier darf die Messung nicht ändern.
"""

from collections.abc import Callable
from datetime import datetime, timezone

_MODES = {"single", "restart", "queued", "parallel"}
_PATHS = {
    "trigger", "trigger/0", "condition/0", "condition/0/entity_id/0",
    "action/0", "action/1", "action/2",
}
_EXECUTIONS = {
    "finished", "failed_conditions", "failed_single", "failed_max_runs",
    "cancelled", "aborted", "error", "disallowed_recursion_detected",
    "not_triggered",
}


def _utc(value: str) -> str:
    """Normalisiert Zeitstempel vor dem Vergleich auf dieselbe UTC-Darstellung."""
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Zeitzone fehlt")
    return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _safe(value, options):
    return value if isinstance(value, str) and value in options else None


def _reduce(detail: dict) -> dict:
    times = detail["timestamp"]
    steps = []
    for path, entries in detail["trace"].items():
        if path not in _PATHS:
            continue
        for entry in entries:
            result = entry.get("result")
            test = result.get("result") if isinstance(result, dict) else None
            stamp = entry.get("timestamp")
            steps.append({
                "path": path,
                "timestamp": _utc(stamp) if stamp else None,
                "result": test if type(test) is bool else None,
            })
    return {
        "start": _utc(times["start"]),
        "finish": _utc(times["finish"]) if times.get("finish") else None,
        "state": _safe(detail.get("state"), {"running", "stopped"}),
        "script_execution": _safe(detail.get("script_execution"), _EXECUTIONS),
        "last_step": _safe(detail.get("last_step"), _PATHS),
        "steps": steps,
    }


def capture(call: Callable[[dict], object], mode: str, since: str) -> dict:
    """Liest ab Fallbeginn nur die gewählte Variante, ohne Rohdaten zu speichern.

    „runs“ umfasst auch Abbrüche an Bedingungen und abgewiesene zweite Starts.
    „not_triggered“ enthält separat protokollierte Prüfungen ohne Auslösung.
    Leere Listen lassen sich nur zusammen mit Zeitfenster und Ereignissen deuten.
    """
    output = {"status": "unavailable", "runs": [], "not_triggered": []}
    try:
        if mode not in _MODES:
            return output
        lower = _utc(since)
        target = {"domain": "automation", "item_id": f"lm_flurlicht_{mode}"}
        summaries = call({"type": "trace/list", **target})
        if not isinstance(summaries, list):
            return output
    except Exception:
        return output

    incomplete = False
    for summary in summaries:
        try:
            if any(summary[k] != v for k, v in target.items()):
                continue
            start = _utc(summary["timestamp"]["start"])
            if start < lower:
                continue
            run_id = summary["run_id"]
            if not isinstance(run_id, str) or not run_id:
                raise ValueError("Laufkennung fehlt")
            detail = call({"type": "trace/get", **target, "run_id": run_id})
            if any(detail[k] != v for k, v in target.items()) or detail["run_id"] != run_id:
                raise ValueError("Trace nicht zuordenbar")
            safe = _reduce(detail)
            if safe["start"] != start:
                raise ValueError("Startzeit weicht ab")
            skipped = detail.get("not_triggered", summary.get("not_triggered", False))
            output["not_triggered" if skipped is True else "runs"].append(safe)
        except Exception:
            # Auch Ausnahmetexte können vertrauliche Anfragedaten enthalten.
            incomplete = True

    for key in ("runs", "not_triggered"):
        output[key].sort(key=lambda run: run["start"])
    if incomplete:
        if output["runs"] or output["not_triggered"]:
            output["status"] = "partial"
    else:
        output["status"] = "ok"
    return output
