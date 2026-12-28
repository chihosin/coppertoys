"""Read-only physical configuration checks, independent of rule transfers."""

from ..stackup import MIL, Stackup


def physical_blockers(source, target):
    reasons = ["No qualified physical stack overwrite on this client build"]
    evidence = target.scopes["physical"]
    if not evidence.get("setterAvailable"):
        reasons.append("Missing overwriteCurrentPhysicalStackingConfiguration")
    actual = target.value("physical")
    if actual is None:
        reasons.append(f"getCurrentPhysicalStackingConfiguration: {evidence['status']}")
    if "physical" not in source:
        reasons.append("Observed layers cannot replace a physical configuration")
    if (
        not source.get("stackup")
        or not target.value("stackup")
        or any(v.startswith("stackup:") for v in target.issues)
    ):
        reasons.append("Missing realized stack")
        return reasons
    left, right = [
        Stackup.read(None, s) for s in (source["stackup"], target.value("stackup"))
    ]
    if left.layers != right.layers or left.types != right.types:
        reasons.append("Incompatible layer mapping")
    if any(abs(a - b) > 0.0005 * MIL for a, b in zip(left.copper_mm, right.copper_mm)):
        reasons.append("Copper thickness change")
    for payload, stack in ((source.get("physical"), left), (actual, right)):
        if payload is None:
            continue
        if payload.get("layerCount") != len(stack.layers) or not payload.get("list"):
            reasons.append("Incompatible physical layer count")
        else:
            reasons.append(
                "Material records and via spans require verified client readback"
            )
    return reasons
