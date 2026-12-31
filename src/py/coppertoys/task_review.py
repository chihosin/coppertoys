"""Reconcile a task's numeric checks with a single version of an SDK assessment."""

from copy import deepcopy
from math import isfinite

from ._assessment import assessment, bind_identity, digest


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty review text")
    return value


def _number(value):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError("Expected finite review measurement")
    return value


def _index(items):
    result = {}
    for item in items:
        key = _text(item.get("id"))
        if key in result:
            raise ValueError(f"Duplicate review id {key}")
        result[key] = item
    return result


def _check(item, row):
    roles = item.get("roles")
    if not isinstance(roles, dict) or not roles:
        raise ValueError("Missing review objects")
    for name, selector in roles.items():
        _text(name)
        _text(selector)
    _text(item.get("source"))
    _text(item.get("units"))
    limit = item.get("limit", {})
    metric = _text(limit.get("metric"))
    if not set(limit) & {"minimum", "maximum"} or set(limit) - {
        "metric",
        "minimum",
        "maximum",
    }:
        raise ValueError("Expected numeric review bounds")
    low = _number(limit["minimum"]) if "minimum" in limit else -float("inf")
    high = _number(limit["maximum"]) if "maximum" in limit else float("inf")
    if low > high:
        raise ValueError("Contradictory review bounds")
    if row is None:
        return {
            **item,
            "check": metric,
            "status": "unresolved",
            "reason": "missing observation",
        }
    if row.get("check") != metric or any(
        key not in row or digest(row[key]) != digest(value)
        for key, value in item.items()
    ):
        raise ValueError(f"Observation differs from review request {item['id']}")
    status = row.get("status")
    if status == "unresolved":
        _text(row.get("reason"))
    elif status in ("measured", "review", "failed"):
        value = _number(row.get("value"))
        if status == "measured" and not low <= value <= high:
            return {
                **row,
                "status": "failed",
                "reason": "outside explicit review bounds",
            }
    else:
        raise ValueError("Unknown finding status")
    return row


def review_items(identity, expected, observations, *, judgments=()):
    """Compare independent requests with one scoped report. Never infer approval.

    Use one id per metric and object group. Supply context captured at measurement
    time in observations['evidence']. Rebuild identity independently at review.
    """
    identity, expected, report, judgments = deepcopy(
        (identity, list(expected), observations, list(judgments))
    )
    for key in (
        "task",
        "stage",
        "version",
        "board",
        "project_sha256",
        "source_sha256",
        "variant_sha256",
    ):
        if key == "variant_sha256" and key in identity and identity[key] is None:
            continue
        bind_identity({}, key, _text(identity.get(key)))
    evidence = report["evidence"]
    if any(
        k not in evidence or digest(evidence[k]) != digest(v)
        for k, v in identity.items()
    ):
        raise ValueError("Stale review evidence")
    requests = _index(expected)
    observed = _index(report["evaluated"])
    bound = requests
    if "requested" in report:
        bound = _index(report["requested"])
        if bound.keys() != requests.keys() or any(
            key not in bound[uid] or digest(bound[uid][key]) != digest(value)
            for uid, request in requests.items()
            for key, value in request.items()
        ):
            raise ValueError("Contradictory request scope")
    if any(row.get("id") in observed for row in report["excluded"]):
        raise ValueError("Evaluated object also excluded")
    if "coverage" in report:
        counts = {
            "requested": len(requests),
            **{
                key: len(report[key]) for key in ("evaluated", "excluded", "unresolved")
            },
        }
        if digest(counts) != digest(report["coverage"]):
            raise ValueError("Contradictory coverage counts")
    for group, status in (("failed", "failed"), ("advisory", "review")):
        matches = [row for row in observed.values() if row.get("status") == status]
        if group in report and report[group] != matches:
            raise ValueError(f"Contradictory {group} findings")
    gaps = [
        gap
        for gap in report["unresolved"]
        if gap.get("status") != "unresolved" or gap != observed.get(gap.get("id"))
    ]
    if "status" in report and observed.keys() == requests.keys():
        computed = assessment(
            evidence,
            expected,
            report["evaluated"],
            unresolved=gaps,
            excluded=report["excluded"],
        )
        if computed["status"] != report["status"]:
            raise ValueError("Contradictory assessment status")
    blocked = {row.get("id") for row in gaps + list(report["excluded"])}
    decisions = _index(judgments)
    if (observed.keys() | decisions.keys()) - requests.keys():
        raise ValueError("Unexpected review id")
    proof = {
        "identity": identity,
        "report_sha256": digest(report),
        "scope_sha256": digest(expected),
    }
    pointers = {uid: f"/evaluated/{index}" for index, uid in enumerate(observed)}
    rows = []
    for uid, item in requests.items():
        finding = _check(bound[uid] if uid in observed else item, observed.get(uid))
        row = dict(
            finding,
            report_locator=pointers.get(uid),
            record_sha256=digest([proof, uid]),
        )
        decision = decisions.get(uid)
        if decision:
            if row["record_sha256"] != decision.get("record_sha256"):
                raise ValueError("Stale reviewer judgment")
            _text(decision.get("reviewer"))
            _text(decision.get("reason"))
            action = decision.get("decision")
            if (
                action not in ("accept", "reject", "exception")
                or (action != "reject" and uid in blocked)
                or (action == "accept" and row["status"] != "measured")
                or (action == "exception" and row["status"] == "unresolved")
            ):
                raise ValueError("Judgment conflicts with evidence")
            if action == "reject" and row["status"] == "measured":
                row = dict(row, status="review", finding_status="measured")
        row["judgment"] = decision
        rows.append(row)
    return assessment(
        proof, expected, rows, unresolved=gaps, excluded=report["excluded"]
    )
