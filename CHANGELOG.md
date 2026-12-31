# Changelog

## [v0.7.0](https://github.com/chihosin/coppertoys/releases/tag/v0.7.0) — PCB review and saved design checks

### Design and review

- Check schematic pin assignments against physical pads and preview functional blocks offline. Design Profiles can describe schematic styles, board targets and placement constraints.
- Review placement before routing. Keep fixed parts, permitted adjustments and routing approval separate. Use `ctc profile check --scope pcb --explain` to trace a comparison back to the submitted facts and applicable rules.
- Add `--summary --sites` to `coppertoys pcb review` to group findings by physical location. Inspect the selected copper and registered production layers side by side.
- Opt into routing style checks for bends, arcs and pad exits. Compare local alternatives against spacing and existing contacts. Collect independent annotations with the offline viewer.
- Measure differential skew across each section of a signal chain. Trace power and return paths and check Kelvin connections. Task reviews tie measurements to the requested endpoints and project revision.

### Verification and fixes

- Compare the editing preview with saved lines, vias and signed arcs. Report exact geometry, grid compatibility and connectivity separately.
- Check printed legend orientation and paste openings against registered drill geometry. Count each affected via once and flag unsupported aperture transformations.
- Correct false acute junctions at rounded endpoints, direction-dependent spacing and rotated polygon pad placement. Reject stale location reports and ambiguous terminal mappings.

### Installation and compatibility

- Install all four 0.7.0 packages together. Cruncher, KiTherm and the experimental openEMS adapter require SDK `>=0.7.0,<0.8`. The index contract is unchanged.
- Run `coppertoys skill install` to link both the execution Skill and the new optional CopperToys Help guide. Existing upgrades preserve the user's selection.
- The bilingual site now provides separate documentation for stable releases and Main. [Review examples](docs/sdk/pcb-inspection.md) and [outstanding verification](engineering/plans/active/pcb-verification/README.md) describe what the offline checks cover.

## [v0.6.0](https://github.com/chihosin/coppertoys/releases/tag/v0.6.0) — Initial release

- Python SDK for inspecting, designing and editing EasyEDA Pro projects, with physical copper, layout, connectivity and manufacturing checks.
- Python CLI and Cruncher workflows for board review, native verification and fabrication delivery.
- KiTherm and openEMS adapters for thermal and electromagnetic analysis, with optional external solvers.
- Bundled agent Skill, SDK examples and documentation, including the [Orbit example](docs/Orbit.md).
- Verified GitHub Release assets and managed installation on Linux, macOS and Windows x64, with Stable and tested Main builds, rollback and uninstall.

All four Python distributions use version 0.6.0. The add-ons require SDK `>=0.6.0,<0.7`.
