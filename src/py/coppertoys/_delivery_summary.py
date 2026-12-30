"""Project requested coverage without re-running inspections or granting approval."""

import hashlib
from collections import Counter
from pathlib import Path

from ._assessment import assessment, bind_identity, digest
from .eprj3 import decode

_SCOPES = {"native", "reopen", "artwork", "legend", "assembly", "process", "agreement"}
_FINDINGS = {"failed": "failed", "missing": "unresolved", "warnings": "review"}
_RESULTS = {"failed": "failed", "unresolved": "unresolved", "advisory": "review"}
_KEYS = ("project_sha256", "pcb", "check_sha256")
_FILMS = (*_KEYS, "board", "films_sha256")
_PROCESS = ("profile_sha256", "variant_sha256")


def _identity(report, sources, variant):
    native = report.get("native", {})
    films = report.get("film_receipt", {})
    plan = report.get("variant", {})
    strict_silk = report.get("films", {}).get("silk", {})
    identity = {}
    for key, value in (
        ("project_sha256", report.get("project_sha256")),
        ("pcb", native.get("pcb")),
        ("check_sha256", native.get("sha256")),
        ("films_sha256", films.get("sha256")),
        ("variant_file_sha256", plan.get("sha256")),
        ("silk_font_sha256", strict_silk.get("sha256")),
        ("gerber_sha256", films.get("files", {}).get("gerber.zip")),
    ):
        if value is not None:
            bind_identity(identity, key, value)
    minimum = report.get("requests", {}).get("minimum_silk_iou")
    if minimum is not None:
        bind_identity(identity, "minimum_silk_iou", minimum)
    if variant is not None:
        raw = Path(variant).read_bytes()
        data = decode(raw)
        if not isinstance(data, dict) or not data.get("name") or not data.get("parts"):
            raise ValueError("Expected a populated variant file")
        bind_identity(identity, "variant_file_sha256", hashlib.sha256(raw).hexdigest())
        bind_identity(identity, "variant_sha256", digest(data))
        if plan and plan.get("name") != data["name"]:
            raise ValueError("Mismatched variant name")

    for name, source in sources.items():
        if not isinstance(source, dict) or not isinstance(source.get("evidence"), dict):
            raise TypeError(f"Missing {name} evidence")
        evidence = source["evidence"]
        keys = _FILMS if name != "agreement" else (*_KEYS, "board")
        if name == "legend":
            keys += ("gerber_sha256",)
            if "inventory" not in source:
                raise ValueError("Missing legend inventory")
        if name == "process":
            keys += ("sections_sha256",)
        if name in ("process", "agreement"):
            keys += _PROCESS
        if name == "agreement":
            keys += ("design_profile_sha256",)
        for key in keys:
            bind_identity(identity, key, evidence.get(key))
        for key in (
            "silk_font_sha256",
            "labels_sha256",
            "minimum_silk_iou",
            "sections_sha256",
            "gerber_sha256",
        ):
            if evidence.get(key) is not None:
                bind_identity(identity, key, evidence[key])
    return identity


def _group(check, source, status, field, items, limit):
    row = {"check": check, "source": source, "status": status, "count": len(items)}
    if isinstance(items[0], str):
        row["reason"] = items[0]
    elif isinstance(items[0], dict) and items[0].get("reason"):
        row["reason"] = items[0]["reason"]
    if limit:
        row["pointer"] = f"/{field}/0"
        row["examples"] = [f"/{field}/{i}" for i in range(min(limit, len(items)))]
    return row


def _subject(name, item):
    if name == "process":
        return digest(item.get("rule", item))
    if name == "legend":
        return item["check"], item.get("layer"), tuple(item.get("objects", ()))
    return item["check"], item.get("layer"), item.get("net")


def _auxiliary(rows, excluded, name, source, limit, bound):
    checked = source["evaluated"]
    status = next(
        (
            key
            for key, field in (
                ("failed", "failed"),
                ("incomplete", "unresolved"),
                ("review", "advisory"),
            )
            if source[field]
        ),
        "measured",
    )
    unresolved = Counter(digest(row) for row in source["unresolved"])
    for row in checked:
        if row["status"] == "unresolved":
            unresolved[digest(row)] -= 1
    if any(n < 0 for n in unresolved.values()) or any(
        row["status"] not in ("measured", "failed", "unresolved", "review")
        for row in checked
    ):
        raise ValueError(f"Invalid {name} findings")
    if status != source["status"] or any(
        [item for item in checked if item["status"] == state] != source[field]
        for field, state in (("failed", "failed"), ("advisory", "review"))
    ):
        raise ValueError(f"Inconsistent {name} assessment")
    for field, status in _RESULTS.items():
        if source[field]:
            rows.append(_group(name, name, status, field, source[field], limit))
    if source["excluded"]:
        for item in source["excluded"]:
            if not (item.get("reason") or item.get("exception")):
                raise ValueError("Exclusion requires a reason")
        excluded.append(
            _group(name, name, "excluded", "excluded", source["excluded"], limit)
        )
    requested = Counter(_subject(name, item) for item in source["requested"])
    seen = Counter(_subject(name, item) for item in checked)
    for item in source["unresolved"] + source["excluded"]:
        if "check" in item and item.get("status") != "unresolved":
            seen[_subject(name, item)] += 1
    if (
        name == "legend"
        and not source["evidence"].get("labels_sha256")
        and not source["unresolved"]
    ):
        raise ValueError("Missing independent legend expectations")
    if not checked or not requested or requested - seen:
        rows.append(
            {
                "check": name,
                "status": "unresolved",
                "reason": "no evaluated targets"
                if not checked
                else "incomplete requested scope",
            }
        )
    elif bound and source["status"] == "measured":
        rows.append({"check": name, "status": "measured", "count": len(checked)})


def _artwork_coverage(report):
    from .native_films import _DRILL_FILMS, _LAYER_FILMS, _OUTLINE, _inner_films

    members = report.get("artwork_sha256")
    if not isinstance(members, dict) or not members:
        return False
    for name, value in members.items():
        if not name:
            raise ValueError("Missing artwork filename")
        bind_identity({}, "member_sha256", value)
    layers = report.get("layers", ())
    result = report.get("films", {})
    sides = result.get("layers", {})
    if len(layers) not in (2, 4) or "drills" not in result:
        return False
    if len(layers) == 4 and report["requests"].get("allow_four_layer") is not True:
        return False
    required = {_OUTLINE[0], *(spec[0] for spec in _inner_films(layers).values())}
    for side, specs in _LAYER_FILMS.items():
        areas = sides.get(side, {}).get("areas", {})
        if "copper" not in areas:
            return False
        required.update(specs[k][0] for k in areas)
    for kind, data in result["drills"].items():
        if kind != "via_subset" and data["count"]:
            required.add(_DRILL_FILMS[kind][0])
    return required <= members.keys() and all(
        f"inner_{layer}" in sides for layer in layers[1:-1]
    )


def _require(report, check):
    native = report.get("native", {})
    if not (
        report.get("project_sha256") and native.get("sha256") and native.get("pcb")
    ):
        return "missing project or native check identity"
    if check == "native":
        if not all(k in native for k in ("drc", "connections", "erc", "status")):
            return "native check details"
    elif check == "reopen":
        reopen = report.get("reopen", {})
        sessions = reopen.get("sessions", ())
        if (
            not isinstance(sessions, (list, tuple))
            or len(sessions) != 2
            or not all(sessions)
            or sessions[0] == sessions[1]
            or not reopen.get("saved_sha256")
        ):
            return "independent reopen"
        bind_identity({}, "saved_sha256", reopen["saved_sha256"])
    elif check != "agreement" and not report.get("film_receipt", {}).get("sha256"):
        return "missing film receipt"
    elif check == "artwork":
        if report.get("requests", {}).get(
            "artwork"
        ) is not True or not _artwork_coverage(report):
            return "strict artwork member hashes"
    elif check == "assembly" and not (
        report.get("films", {}).get("assembly")
        and report.get("variant", {}).get("sha256")
        and report["variant"].get("groups")
    ):
        return "assembly and variant review"
    return None


def summarize_delivery(
    report,
    *,
    required,
    legend=None,
    process=None,
    agreement=None,
    variant=None,
    examples_per_check=1,
):
    """Summarize application-check/1 and optional bound SDK assessments.

    Supply the original variant path to compare file and mapping identities.
    Pointers address the named source. The result cannot verify provenance.
    """
    if (
        not isinstance(required, (tuple, list))
        or not required
        or any(not isinstance(key, str) or key not in _SCOPES for key in required)
        or len(set(required)) != len(required)
    ):
        raise ValueError("Expected distinct delivery checks")
    if type(examples_per_check) is not int or examples_per_check < 0:
        raise ValueError("Expected a nonnegative example limit")
    if not isinstance(report, dict) or report.get("schema") != "application-check/1":
        raise ValueError("Expected application-check/1")
    if not all(isinstance(report.get(key), list) for key in _FINDINGS):
        raise ValueError("Malformed application findings")
    expected = next(
        (
            state
            for field, state in (
                ("failed", "failed"),
                ("missing", "incomplete"),
                ("warnings", "warnings"),
            )
            if report[field]
        ),
        "measured",
    )
    if report.get("status") != expected:
        raise ValueError("Inconsistent application result")
    if agreement is not None and "process" in required and "agreement" not in required:
        required = [*required, "agreement"]
    supplied = {"legend": legend, "process": process, "agreement": agreement}
    sources = {k: v for k, v in supplied.items() if k in required and v is not None}
    identity = _identity(report, sources, variant)
    rows, excluded = [], []
    states = {"application": report["status"]}
    for field, status in _FINDINGS.items():
        if report[field]:
            rows.append(
                _group(
                    "application",
                    "application",
                    status,
                    field,
                    report[field],
                    examples_per_check,
                )
            )
    if "films" in report["failed"]:
        for side, items in report.get("film_conflicts", {}).items():
            hits = items.get("silk_mask_hits")
            if hits:
                rows.append(
                    _group(
                        "artwork",
                        "application",
                        "failed",
                        f"film_conflicts/{side}/silk_mask_hits",
                        hits,
                        examples_per_check,
                    )
                )
    for check in required:
        reason = _require(report, check)
        if check in supplied:
            if check not in sources:
                reason = f"missing {check} assessment"
            else:
                source = sources[check]
                states[check] = source["status"]
                if (
                    check in ("agreement", "process")
                    and report.get("variant")
                    and variant is None
                ):
                    reason = "original variant file required for comparison"
                try:
                    _auxiliary(
                        rows, excluded, check, source, examples_per_check, not reason
                    )
                except (KeyError, TypeError, AttributeError) as exc:
                    raise ValueError(f"Invalid {check} assessment") from exc
        elif not reason:
            rows.append({"check": check, "status": "measured"})
        if reason:
            rows.append({"check": check, "status": "unresolved", "reason": reason})
    result = assessment(identity, required, rows, excluded=excluded)
    result.update(source_status=states, approval=None)
    result["coverage"]["evaluated"] = len(
        {
            row["check"]
            for row in rows
            if row["check"] in required and row["status"] != "unresolved"
        }
    )
    return result
