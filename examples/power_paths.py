"""Synthetic shunt and return. All dimensions and qualifications are illustrative."""

import json

from coppertoys.copper import CopperBoard, Trace
from coppertoys.design import Pad
from coppertoys.power_paths import evaluate_power_paths, power_channel
from coppertoys.stackup import Stackup
from shapely import Point, Polygon, box


def example():
    def pad(ref, pin, net, x, y):
        return Pad(
            ref,
            pin,
            net,
            (1,),
            (x, y),
            Point(x, y).buffer(0.5),
            Polygon(),
            Polygon(),
            False,
        )

    board = CopperBoard(
        [
            pad("J", "1", "P", 1, 2),
            pad("RS", "1", "P", 9, 2),
            pad("ADC", "1", "P", 9, 5),
            pad("J", "2", "N", 1, 7),
            pad("OUT", "1", "N", 9, 7),
        ],
        [
            Trace("P", 1, 0.5, (1, 2), (9, 2), "feed"),
            Trace("P", 1, 0.1, (9, 2), (9, 5), "sample"),
            Trace("N", 1, 0.5, (1, 7), (9, 7), "back"),
        ],
        [],
        [],
        box(0, 0, 12, 9),
        Stackup((1, 2), ("TOP", "BOTTOM"), (0.035, 0.035), (1.5,), "fixture"),
    )

    def path(role, net, endpoints, width, rms, peak):
        return {
            "id": role,
            "role": role,
            "net": net,
            "endpoints": endpoints,
            "load": "fixture",
            "condition": "pulse",
            "rms_a": rms,
            "peak_a": peak,
            "widths": [
                {
                    "layer": 1,
                    "width_mm": width,
                    "min_copper_mm": 0.032,
                    "rms_a": rms,
                    "peak_a": peak,
                    "source": "synthetic test limits",
                }
            ],
        }

    shunt = ("RS", "1")
    force = path("force", "P", (("J", "1"), shunt), 0.5, 1, 2)
    force["return_id"] = "return"
    force["drop"] = {
        "resistivity_ohm_mm": 0.00002,
        "max_peak_mv": 45,
        "source": "fixture assumptions",
    }
    sense = path("sense", "P", (shunt, ("ADC", "1")), 0.1, 0.001, 0.002)
    back = path("return", "N", (("OUT", "1"), ("J", "2")), 0.5, 1, 2)
    check = {"force": "force", "sense": "sense", "force_pin": shunt, "sense_pin": shunt}
    return board, [force, sense, back], [check]


if __name__ == "__main__":
    board, branches, checks = example()
    demand = power_channel(
        branches[0], branches[2], layer=1, outer_mm=[0.15, 0.15], gap_mm=0.2
    )
    report = evaluate_power_paths(board, branches, kelvin=checks)
    print(json.dumps({"demand": demand, "report": report}, indent=2, allow_nan=False))
