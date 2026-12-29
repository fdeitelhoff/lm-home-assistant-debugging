"""Lokale Strukturtests mit erfundenen Daten, keine Messwerte."""
import json

import pytest

from werkzeuge.traces import capture

SINCE = "2026-01-01T10:00:00Z"
TARGET = {"domain": "automation", "item_id": "lm_flurlicht_single"}


def sample(label="privateRun", start=SINCE):
    return {
        **TARGET,
        "run_id": label,
        "timestamp": {"start": start, "finish": "2026-01-01T10:00:01.100+00:00"},
        "state": "stopped",
        "script_execution": "failed_conditions",
        "last_step": "condition/0/entity_id/0",
        "context": {"user_id": "privateID"},
        "config": {"token": "privateToken"},
        "trace": {
            "condition/0/entity_id/0": [{
                "timestamp": start,
                "result": {"result": False, "state": "privateValue"},
                "changed_variables": {"this": "privateState"},
            }],
            "privatePath": [{"timestamp": "privateText"}],
        },
    }


def test_only_selected_new_traces():
    row = sample()
    calls = []

    def call(data):
        calls.append(data)
        if data["type"] == "trace/list":
            return [{**row, "item_id": "other"}, {**row, "domain": "script"},
                    sample("earlier", "2026-01-01T10:59:59+01:00"), row]
        return row

    output = capture(call, "single", SINCE)
    assert calls == [{"type": "trace/list", **TARGET},
                     {"type": "trace/get", **TARGET, "run_id": "privateRun"}]
    assert output["status"] == "ok"
    trace, = output["runs"]
    assert trace["script_execution"] == "failed_conditions"
    assert trace["steps"] == [{
        "timestamp": "2026-01-01T10:00:00.000000+00:00",
        "path": "condition/0/entity_id/0", "result": False,
    }]
    assert "private" not in json.dumps(output)


def test_sort_by_start_and_separate_non_triggers():
    rows = {
        "b": sample("b", "2026-01-01T11:00:00.5+01:00"),
        "a": sample("a"),
        "c": {**sample("c"), "not_triggered": True},
    }

    def call(data):
        return list(rows.values()) if data["type"] == "trace/list" else rows[data["run_id"]]

    output = capture(call, "single", SINCE)
    assert output["status"] == "ok"
    assert len(output["not_triggered"]) == 1
    assert [r["start"] for r in output["runs"]] == [
        "2026-01-01T10:00:00.000000+00:00",
        "2026-01-01T10:00:00.500000+00:00",
    ]


def test_private_values_and_errors_do_not_escape():
    row = {**sample(), "state": "private", "script_execution": "private",
           "last_step": "private", "trace": {"action/1": [{"result": {"result": 1}}]}}

    def call(data):
        if data["type"] == "trace/list":
            return [sample("lost"), row, sample("mismatch")]
        if data["run_id"] == "lost":
            raise RuntimeError("private")
        return row

    output = capture(call, "single", SINCE)
    assert output["status"] == "partial"
    assert len(output["runs"]) == 1
    assert output["runs"][0]["steps"][0]["result"] is None
    assert "private" not in json.dumps(output)


@pytest.mark.parametrize("reply", [None, {}, [None], [sample("private", "invalid")]])
def test_invalid_response(reply):
    output = capture(lambda data: reply, "single", SINCE)
    assert output == {"status": "unavailable", "runs": [], "not_triggered": []}


def test_missing_rights_and_empty_are_different():
    def denied(data):
        raise PermissionError("private")

    assert capture(denied, "single", SINCE)["status"] == "unavailable"
    assert capture(lambda data: [], "single", SINCE)["status"] == "ok"
    assert capture(lambda data: [], "single", "2026-01-01")["status"] == "unavailable"
    assert capture(lambda data: [], "other", SINCE)["status"] == "unavailable"
