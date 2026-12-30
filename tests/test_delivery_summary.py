import json
from copy import deepcopy

import pytest
from coppertoys import inspection, profiles
from test_four_layer_artwork import bundle


@pytest.fixture
def evidence(tmp_path):
    project, check, films = bundle(tmp_path)
    parts = {"name": "demo", "parts": {"J1": {"fit": "manual", "lcsc": "C100"}}}
    path = tmp_path / "variant.json"
    path.write_text(json.dumps(parts, indent=2))
    args = (project.manifest, check, films)
    report = inspection.inspect_design(
        *args, artwork=True, allow_four_layer=True, variant=path
    )
    assert report["status"] == "measured", report
    process = {
        "id": "demo",
        "revision": "A",
        "vendor": "demo",
        "service": "synthetic",
        "mask": "green",
        "finish": "OSP",
        "routing": "mill",
        "units": "mm",
        "source": "https://example.org/demo",
        "layers": {
            str(k): {"role": "outer" if k < 3 else "inner", "oz": 1}
            for k in [1, 19, 15, 2]
        },
        "rules": [{"layer": 1, "check": "tool", "minimum": 0.01}],
    }
    analysis = inspection.inspect_process(*args, variant=parts, profile=process)
    return report, path, args, process, analysis


def test_join_supplied_measurements(evidence, tmp_path):
    report, path, args, process, analysis = evidence
    before = deepcopy(report)
    agreement = profiles.compare_process(
        profiles.init_profile(tmp_path / "profile", layers=4),
        args[0],
        check=args[1],
        process=process,
        variant=json.loads(path.read_bytes()),
    )
    brief = inspection.summarize_delivery(
        report,
        required=("native", "assembly", "artwork", "reopen", "process"),
        process=analysis,
        agreement=agreement,
        variant=path,
    )
    assert brief["approval"] is None
    assert brief["evidence"]["variant_sha256"] == analysis["evidence"]["variant_sha256"]
    assert brief["evidence"]["variant_file_sha256"] == report["variant"]["sha256"]
    assert brief["status"] == "failed"
    assert any(item["source"] == "agreement" for item in brief["failed"])
    assert any(item["check"] == "reopen" for item in brief["unresolved"])
    assert report == before
    covered = inspection.summarize_delivery(
        report,
        required=["assembly", "artwork", "process"],
        process=analysis,
        variant=path,
    )
    assert covered["status"] == "measured", covered
    assert covered["coverage"]["evaluated"] == 3


def test_same_status_wrong_receipt_and_changed_variant(evidence):
    report, path, _, _, analysis = evidence

    def summary(**opts):
        return inspection.summarize_delivery(
            report, required=["process"], process=analysis, **opts
        )

    assert summary()["status"] == "incomplete"
    for key in [
        "check_sha256",
        "films_sha256",
        "project_sha256",
        "pcb",
        "variant_sha256",
    ]:
        old = analysis["evidence"][key]
        analysis["evidence"][key] = "a" * 64
        with pytest.raises(ValueError):
            summary(variant=path)
        analysis["evidence"][key] = old
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        summary(variant=path)


def test_missing_and_excluded_do_not_gain_coverage(evidence):
    report, path, _, _, analysis = evidence
    analysis["requested"].append({"layer": 2, "check": "tool", "minimum": 0.01})
    assert len(analysis["evaluated"]) >= 2
    options = {"required": ["process"], "variant": path, "process": analysis}
    assert inspection.summarize_delivery(report, **options)["status"] == "incomplete"
    analysis["excluded"] = analysis.pop("evaluated")
    analysis["evaluated"] = []
    with pytest.raises(ValueError):
        inspection.summarize_delivery(report, **options)
    for item in analysis["excluded"]:
        item["reason"] = "not fitted"
    brief = inspection.summarize_delivery(report, **options)
    assert brief["status"] == "incomplete"
    assert brief["excluded"]


def test_failure_and_gaps_survive_zero_limit(evidence):
    report, _, args, _, _ = evidence
    legend = inspection.inspect_legend(*args)
    report["failed"].append("native.status")
    report.update(status="failed")
    brief = inspection.summarize_delivery(
        report,
        required=["native", "legend", "process"],
        legend=legend,
        examples_per_check=0,
    )
    assert brief["status"] == "failed" and brief["failed"][0]["count"] == 1
    assert {x["check"] for x in brief["unresolved"]} == {"legend", "process"}
    assert all("pointer" not in row for row in brief["evaluated"])
    brief = inspection.summarize_delivery(report, required=["legend"], legend=legend)
    for item in brief["failed"] + brief["unresolved"]:
        subject = {"legend": legend, "application": report}[item["source"]]
        for key in item["pointer"].split("/")[1:]:
            subject = subject[int(key)] if isinstance(subject, list) else subject[key]
        assert subject
    del report["film_receipt"]
    brief = inspection.summarize_delivery(report, required=["legend"], legend=legend)
    assert any(
        item.get("reason") == "missing film receipt" for item in brief["unresolved"]
    )


@pytest.mark.parametrize("required", [[], ["unknown"], ["reopen", "reopen"], "native"])
def test_bad_request(required):
    with pytest.raises(ValueError):
        inspection.summarize_delivery({}, required=required)


def test_no_strict_or_independent_claim_from_ordinary_readback(evidence):
    _, _, args, _, _ = evidence
    report = inspection.inspect_design(*args)
    assert report["status"] == "measured"
    result = inspection.summarize_delivery(
        report, required=["native", "artwork", "reopen", "assembly"]
    )
    assert result["status"] == "incomplete"
    assert {x["check"] for x in result["unresolved"]} == {
        "reopen",
        "assembly",
        "artwork",
    }
    with pytest.raises(ValueError):
        inspection.summarize_delivery(
            report, required=["native"], examples_per_check=-1
        )


def test_conflict_keeps_location_without_positive_film_binding(evidence):
    report, path, _, _, analysis = evidence
    report.update(
        status="failed",
        failed=["films"],
        film_conflicts={"top": {"silk_mask_hits": [{"xy": [1, 3]}, {"xy": [1, 4]}]}},
    )
    del report["film_receipt"]
    report.pop("artwork_sha256")
    briefs = [
        inspection.summarize_delivery(
            report,
            required=["artwork", "process"],
            process=analysis,
            variant=path,
            examples_per_check=n,
        )
        for n in (0, 1)
    ]
    for brief in briefs:
        assert not any(row["status"] == "measured" for row in brief["evaluated"])
        assert any(
            row["check"] == "artwork" and row["count"] == 2 for row in brief["failed"]
        )
    assert briefs[0]["coverage"] == briefs[1]["coverage"]
    assert not any("pointer" in row for row in briefs[0]["failed"])
    assert any(
        row["pointer"] == "/film_conflicts/top/silk_mask_hits/0"
        for row in briefs[1]["failed"]
    )


def test_partial_or_cross_kind_evidence_cannot_supply_artwork_or_legend(evidence):
    report, path, _, _, analysis = evidence
    report["artwork_sha256"] = {"a": "malformed"}
    with pytest.raises(ValueError):
        inspection.summarize_delivery(report, required=["artwork"])
    with pytest.raises(ValueError):
        inspection.summarize_delivery(report, required=["legend"], legend=analysis)
    analysis["evaluated"][0]["status"] = "unresolved"
    with pytest.raises(ValueError):
        inspection.summarize_delivery(
            report, required=["process"], process=analysis, variant=path
        )


def test_missing_inner_file_hash_with_other_valid_members(evidence):
    report, *_ = evidence
    del report["artwork_sha256"]["Gerber_InnerLayer2.G2"]
    summary = inspection.summarize_delivery(report, required=["artwork"])
    assert summary["status"] == "incomplete"
    assert summary["unresolved"][0]["reason"] == "strict artwork member hashes"
