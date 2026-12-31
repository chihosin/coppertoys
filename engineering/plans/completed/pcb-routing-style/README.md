# Routing style and independent review

Phase 20 implements optional routing assessment, saved arc comparison, and local path review. See [qualification](acceptance.md) and [open evidence](../../active/pcb-verification/README.md). The [SDK guide](../../../../docs/sdk/pcb-inspection.md#review-directions-and-rounded-bends) defines the public options.

| Unit | Decision | Regression |
| --- | --- | --- |
| 20A | Count authored lines and arcs once. Determine directions and tangent turns independently of arc tessellation. Group contacts sharing an endpoint without merging nearby branches along a passing trace. | [Junctions](../../../../tests/test_junctions.py) and [styles](../../../../tests/test_routing_style.py) |
| 20B | Enable assessment on explicit selection or a linked profile. Bind exceptions to the current revision, ordered source IDs, net, layer and reason. Keep placement ranking and native rules independent. | [Intent](../../../../tests/test_profile_intent.py) and [change impact](../../../../tests/test_change_impact.py) |
| 20C | Walk outward from each land to the first reachable anchor. Evaluate alternatives under the same spacing and endpoint constraints. Preserve original advice, blockers and tradeoffs. The single-ended planner can explicitly restrict off-grid turns. | [Detours](../../../../tests/test_detours.py) and [alternatives](../../../../tests/test_route_alternatives.py) |
| 20D | Compare signed DOT arcs on request. Reversing endpoints reverses the sweep. Keep exact and grid-aware comparisons separate. | [Saved geometry](../../../../tests/test_route_checks.py) |
| 20E | Use the existing [summary and location viewer](../pcb-output-evidence/README.md). Keep unverified topology visible alongside measured geometry. | [Review](../../../../tests/test_board_review.py) and [views](../../../../tests/test_review_view.py) |

## Independent judgments

Freeze the neutral selection and drawing before revealing recommendations. A saved FILL remains fixed when dynamic pours are hidden. Bind the complete batch to its projects and checks before export. Reconcile each return with the original packet. Exclude uncertain, contradictory and duplicate labels as described in the [review guide](../../../../src/py/coppertoys/skills/coppertoys/references/independent-review.md). Use [local alternatives](../../../../src/py/coppertoys/skills/coppertoys/references/route-alternatives.md) to inspect measured consequences. A geometry comparison cannot authorize editing.

## Related circuit checks

- [Terminal assignments](../../../../tests/test_terminals.py) and [block previews](../../../../tests/test_schematic_blocks.py) keep schema v2 read-only. Native commands retain v1.
- [Signal chains](../../../../tests/test_signal_chains.py) require matching endpoints, series links and a supported path. Check each section before combining delay or signed skew.
- [Power paths](../../../../tests/test_power_paths.py) separate supply, return and Kelvin connections. Use sourced load and geometry assumptions.
- [Circuit requirements](../../../../tests/test_circuit_requirements.py) distinguish missing centerline length from missing copper area. [Task review](../../../../tests/test_task_review.py) reconciles resolved objects, evidence, limits and reviewer judgments.
