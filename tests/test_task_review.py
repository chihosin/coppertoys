"""Scope, evidence and judgment for a selected task."""

from pathlib import Path
from runpy import run_path

import pytest
from coppertoys.task_review import review_items
from test_circuit_requirements import circuit, stack


@pytest.fixture
def inputs():
    identity = {
        "task": "feed",
        "stage": "saved",
        "version": "v1",
        "board": "board",
        "project_sha256": "a" * 64,
        "source_sha256": "b" * 64,
        "variant_sha256": "c" * 64,
    }
    expected = {
        "id": "width",
        "roles": {"segment": "line-1"},
        "source": "drawing A",
        "units": "mm",
        "limit": {"metric": "min_width_mm", "minimum": 0.2},
    }
    report = {
        "evidence": dict(identity),
        "evaluated": [
            dict(expected, check="min_width_mm", value=0.2, status="measured")
        ],
        "unresolved": [],
        "excluded": [],
    }
    return identity, [expected], report


def judgment(inputs, decision="accept"):
    row = review_items(*inputs)["evaluated"][0]
    return {
        "id": "width",
        "decision": decision,
        "reviewer": "Sam",
        "reason": "Reviewed the neck at the pad",
        "record_sha256": row["record_sha256"],
    }


def test_example(tmp_path):
    manifest = circuit(tmp_path / "test", stack())
    drawing = tmp_path / "drawing"
    drawing.write_text("Drawing A, section 2. Feed length <= 3 mm.")
    sample = run_path(str(Path(__file__).parents[1] / "examples/task_review.py"))
    result = sample["review_path"](manifest, drawing, "board")
    assert result["status"] == "measured"
    row = result["evaluated"][0]
    assert row["value"] == pytest.approx(2.54)
    assert row["report_locator"] == "/evaluated/0"
    assert row["judgment"] is None


@pytest.mark.parametrize(
    "field",
    [
        "task",
        "board",
        "stage",
        "version",
        "source_sha256",
        "variant_sha256",
        "project_sha256",
    ],
)
def test_wrong_evidence(inputs, field):
    inputs[2]["evidence"][field] = "f" * 64
    with pytest.raises(ValueError):
        review_items(*inputs)


def test_omission_and_scope(inputs):
    identity, _expected, report = inputs
    old = judgment(inputs)
    report["evaluated"].clear()
    result = review_items(*inputs)
    assert result["status"] == "incomplete"
    assert result["unresolved"][0]["roles"] == {"segment": "line-1"}
    with pytest.raises(ValueError):
        review_items(*inputs, judgments=[old])
    assert review_items(identity, [], report)["status"] == "incomplete"


def test_source_conflicts(inputs):
    row = inputs[2]["evaluated"][0]
    row["roles"] = {"segment": "line-2"}
    with pytest.raises(ValueError):
        review_items(*inputs)
    inputs[2]["evaluated"].append(dict(row, value=0.1))
    with pytest.raises(ValueError):
        review_items(*inputs)


def test_judgments_bound_to_all_evidence(inputs):
    decision = judgment(inputs)
    result = review_items(*inputs, judgments=[decision])
    inputs[2]["evaluated"][0]["value"] = 0.3
    assert result["evaluated"][0]["value"] == 0.2
    assert result["evaluated"][0]["judgment"] == decision
    with pytest.raises(ValueError):
        review_items(*inputs, judgments=[decision])


def test_exception_preserves_violation(inputs):
    inputs[2]["evaluated"][0]["value"] = 0.1
    with pytest.raises(ValueError):
        review_items(*inputs, judgments=[judgment(inputs)])
    result = review_items(*inputs, judgments=[judgment(inputs, "exception")])
    assert result["status"] == "failed"
    assert result["failed"][0]["judgment"]["reviewer"] == "Sam"
    assert result["failed"][0]["value"] == 0.1


def test_rejection_preserves_measurement(inputs):
    result = review_items(*inputs, judgments=[judgment(inputs, "reject")])
    assert result["status"] == "review"
    assert result["advisory"][0]["finding_status"] == "measured"


def test_inconsistent_assessment(inputs):
    report = inputs[2]
    report["failed"] = [dict(report["evaluated"][0], status="failed")]
    with pytest.raises(ValueError):
        review_items(*inputs)


def test_missing_return_blocks_confirmation(inputs):
    report = inputs[2]
    report["unresolved"].append({"id": "width", "reason": "missing return"})
    assert review_items(*inputs)["status"] == "incomplete"
    with pytest.raises(ValueError):
        review_items(*inputs, judgments=[judgment(inputs)])


def test_unresolved_counted_once(inputs):
    report = inputs[2]
    row = report["evaluated"][0]
    row.update(status="unresolved", value=None, reason="missing copper")
    report["unresolved"].append(dict(row))
    assert review_items(*inputs)["coverage"]["unresolved"] == 1


def test_stale_overall_status(inputs):
    inputs[2]["status"] = "failed"
    with pytest.raises(ValueError):
        review_items(*inputs)


@pytest.mark.parametrize(
    "field,value",
    [
        ("requested", [{"id": "different"}]),
        ("coverage", {"requested": 2, "evaluated": 1, "unresolved": 1, "excluded": 0}),
        ("excluded", [{"id": "width", "reason": "no data"}]),
    ],
)
def test_contradictory_scope_cannot_support_a_decision(inputs, field, value):
    inputs[2][field] = value
    with pytest.raises(ValueError):
        review_items(*inputs)


def test_resolved_pad_must_match_the_report_request(inputs):
    report = inputs[2]
    report["requested"] = [dict(inputs[1][0], endpoints={"segment": {"pad": "P"}})]
    observation = report["evaluated"][0]
    observation["endpoints"] = {"segment": {"pad": "P"}}
    assert review_items(*inputs)["status"] == "measured"
    observation["endpoints"]["segment"]["pad"] = "N"
    with pytest.raises(ValueError):
        review_items(*inputs)
