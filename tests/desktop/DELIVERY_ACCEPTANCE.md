# Pro project verification record

Keep separate records for each project, assembly plan and delivery revision. Save results in independent directories and retain raw records. Never target online projects, original folders or current user windows for native writes.

| Stage | Record |
| --- | --- |
| Before opening | SDK and workflow versions, wheel digests, Pro path and version, initial global mode, active sessions, full original directory digest and task scope |
| Design inputs | Sheets, PCB, layer order, units, origin, fixed positions, permitted changes, nets, expectations per pin, keepouts, process and assembly lists |
| During operation | Copy path, session ID and verified HALF_OFFLINE mode, project ID, Board and PCB UUIDs, scripts, commands, exit codes, failing examples and whether optional external routing was enabled |
| After saving | Close and independently reopen the copy. Check sheets, electrical checks, pin groups, import differences, coordinates, pads, vias, actual copper, clearance, pour state and DRC. |
| After export | Keep native inspection and manufacturing records, original artwork, drills, BOM and placement coordinates. Reread each layer. Verify polarity, manual assembly, omitted and mechanical parts, missing materials, reruns and rejection of tampering. |
| On exit | Check that the original directory and unrelated sessions are unchanged and dedicated sessions have been released. Separate preview, software verification, engineering acceptance and physical electrical testing. |

Record independent expectations before reading tool output. Repeated regressions on a known project do not qualify as new blind trials. List unknown fields, unverifiable drills, missing models, unsupported layer orders and host interfaces separately. Never grant automatic acceptance on that basis.

See [project operations](../../packages/coppertoys_cruncher/Desktop.md), [manufacturing readback](../../docs/Fabrication.md) and the [bundled guide](../../src/py/coppertoys/skills/coppertoys/SKILL.md) for tool usage.

For agent behavior and placement decisions, see [Skill acceptance](SKILL_ACCEPTANCE.md). Keep candidate review separate from native delivery checks.

## Headless task cleanup

- On an isolated host, test a private cold start and a borrowed bridge separately. For each, run one task, two sequential tasks, and two overlapping tasks. Use distinct fresh HALF_OFFLINE copies. Repeat with cancellation during open and after acquisition.
- For [matrix D](../../engineering/plans/active/pcb-review-evidence/evidence.md#desktop-matrix-d) repeat each condition three times. Include an application-level open and vary one factor at a time. Separate cancellation from timing controls. A proposed 9C fix needs the same first divergence at least twice and none across three matched controls. A shared host leaves private qualification open.
- Record start and end times, the command sequence, the first failure, and any cleanup errors. Compare SDK `EasyEDAError.desktop_context` with the corresponding CLI diagnostics. Check the stage, bridge, open count, session acquisition, and cleanup against the independent trace. Keep full diagnostics private.
- Compare opens, polls, closes, and stops with the same operation on the baseline. Check surviving sessions, ownership files, global mode, and original digests. A failed open must leave no successful check receipt. A missing session ID leaves editor resources unverified.
- Record the pre-existing bridge socket and peer PID on macOS. Run a scoped inspection on a fresh copy, then repeat with cancellation. Verify the same service survives even when there were no other sessions. Check unrelated session identities and the source digest again.
- In a separate test environment with Pro closed, test success, startup failure and cancellation. Record the private socket, server PID and final session list. Verify the private server exits gracefully only after the task releases its sessions. Verify the default endpoint never receives a stop.
- In an isolated fixture, introduce a second agent, a visible window or a replacement socket before cleanup. Confirm the service and unrelated sessions survive. Never use a real user window for this test. Record skipped or inconclusive checks separately.

## Native check and export sessions

- Record the global mode without changing it. Use a controlled second session on a different copy. Run `native-check`, then `native-films` on the unchanged closed copy. Verify each new session with `mode query --session` where supported. Verify the film receipt against the check, project and exported bytes.
- Repeat with a mismatched project ID in a separate test receipt. Require rejection without output. After each run, verify the original global mode, project digests and bridge identity. Confirm that the second session still answers and only the task session closed. Use a simulated desktop for modes or windows unavailable in the fixture.

## Bind evidence to the revision

Run native verification separately. Keep save and reopen records, two distinct session IDs, reopened directory digest, artwork record and independent geometry comparison together under one controlled run. See [release checks](../../RELEASING.md) for entry points. Matching design names from another run cannot substitute for same-run evidence.

Compare ERC IDs and terminals sheet by sheet per revision. List DNP, manual and mechanical parts. Record rejection for incomplete stackup or inconsistent trace inventories. For positive four-layer cases also verify physical layer order, signals and reference planes, through vias, differential paths, vertical distances, keepouts and independent exports. Track diagnostic boards, derived projects, originals and electrical tests separately. For format reports with limited details, count by severity from summary.
