# Evidence and verification guide

[Plan and dependencies](README.md) · [Interface decisions](interfaces.md) · [Acceptance record](acceptance.md)

## What the two trials establish

Both first turns used separate working directories and new conversations on the same host. Both prompts named the Skill. The design task specified the root twice. The review task used an earlier routed revision, independent of the new layout. Neither agent received the known findings. The tasks differ, so they cannot measure a version improvement or automatic Skill discovery.

| Observation | Design consequence | Still open |
| --- | --- | --- |
| The first design provided editable legends and stopped before routing. Its proposed dimensions differed from starter values. A starter via was below an observed editor minimum. | Show origin, allowable range and unresolved decisions in the handoff. Preserve provisional work. | The noninteractive runner supplied no reply. Real conversational approval behavior remains untested. |
| The review identified copper inside slots and noneditable artwork. Several geometry checks reached the report as counts only. | Include located examples with the limits of each inference. | A new agent's ability to use them requires a separately authorized trial. |
| Two native attempts failed. The saved review lacked power and expected-label evidence. A later isolated controller run supplied power rules and exposed a local fill issue. | Keep missing inputs visible even alongside a failure. Identify the stage of a failed attempt. | The later result belongs to the controller. Concurrent access is one hypothesis. |

No project identifiers, commercial files, board coordinates, prompts, raw receipts or private paths are required in Git. Keep the original trial ledger and the disposable comparisons outside the repository.

## Planning probes

Baseline `0f72be6`, managed main 13.1, Python 3.12 and Node 26. Existing source checks passed for 231 SDK cases, seven Cruncher profile cases and 67 JavaScript cases. Ten inspection cases passed against the installed package. The initial isolated Cruncher runner failed to import the SDK. The rerun supplied both source roots explicitly. These are targeted baseline checks. They do not qualify a future implementation.

### Response size

The throwaway probe changed only the representation of already computed reports. It retained scope, identity where available, policy, failures, advisories and missing evidence. The short version sampled the largest layer and net group per populated family. The prototype used one index and sample. The proposed interface uses a reference and a bounded examples list.

| Input | Full | Counts | Full plus summary | Separate summary |
| --- | ---: | ---: | ---: | ---: |
| Orbit, all checks | 12,583 | 607 | 13,820 | 1,226 |
| Orbit, silk only | 4,646 | 418 | 5,139 | 482 |
| Orbit, selected checks and expected labels | 12,544 | 571 | 13,742 | 1,187 |
| Archived routed review, saved | 27,504 | 695 | 29,337 | 1,822 |
| Same revision, controller readback | 28,081 | 728 | 30,347 | 2,255 |

Values are median UTF-8 bytes over five rotating runs per cell. Minimum and maximum equaled the median. Each run decoded the same input, created a view, encoded and parsed it, and checked retained fields. Every sampled geometry entry resolved to its source. No comparison failed. Repeated trace coverage and pad entry rows alone occupied 18,529 bytes of the full readback. Counts dropped those locations. An appended summary increased output.

For the byte convention, use `len(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))`. The review CLI prints indented JSON by default. Measure that separately. These probes do not measure tokens, price, end-to-end speed, memory use or agent success.

### Decision and verification probes

- Replayed the [synthetic planning case](../../../../tests/test_pcb_planning.py) with a simulated capture. A confirmed 15 mil target retained a 16 mil minimum conflict and a current 20 mil default. The saved-only plan had no native minimum. A single status lost this distinction.
- Traced the [regional comparison](../../../../tests/test_profile_intent.py). A 6 mil escape met the base 4 mil limit and failed the region's 8 mil limit. A candidate with 1,000 repeated routes shared two rule contexts across the comparison.
- Verified an archived controller receipt against the full directory digest. Replaying the SDK produced the original review. The existing `inspection.inspect_native` returned `native.copper.inside_drill` and `native.status` as failures. DRC and ERC had zero findings. The same crop with and without zones kept its frame. A resealed input with the wrong digest was rejected.
- Injected `BRIDGE_NOT_READY` in the [existing task fixture](../../../../tests/test_server_task.py) through synthetic circuit creation. The borrowed and private paths returned the same error code after one open each. Neither closed a session. Only the private fixture stopped its server. This proves the error code alone cannot identify the launch path. It does not reproduce the desktop failure.

## Regression groups

Use Bash from the repository root with the [development environment](../../../../CONTRIBUTING.md#regression-checks). Run SDK, downstream and JavaScript checks separately. Add new tests to the corresponding group.

```bash
# R. Review, geometry and views
python -IB -m pytest -q -p no:cacheprovider tests/test_{board_review,copper_review,routing_review,review_view}.py

# P. Rules, intent and consent
python -IB -m pytest -q -p no:cacheprovider tests/test_{pcb_planning,placement_review,profile_intent,profile_review,profile_capture,route_checks}.py
python -IB -m pytest -q -p no:cacheprovider -o "pythonpath=$PWD/src/py $PWD/packages/coppertoys_cruncher/src/py" packages/coppertoys_cruncher/tests/test_profile.py

# N. Native operations, cleanup and delivery
python -IB -m pytest -q -p no:cacheprovider tests/test_{server_task,native_session_mode,refill_session,native_design,native_explanation,delivery_contract}.py
node --test tests/{native-repour,profile_bridge,read_bridge}.test.mjs
```

Run `tests/test_installed_inspection.py` against the installed SDK outside the source import path. For 8A and 8B add `test_layout_rules.py`, `test_profile_board.py` and `test_pcb.py`. For 9A include `test_inspection_copper.py`, `test_native_films.py` and the Cruncher production tests.

## Live fixtures

1. **Orbit** is the public synthetic control. Run `python examples/review_board.py "$WORK/orbit-case"` with a new output directory. Compare the example report with `coppertoys pcb review --path "$WORK/orbit-case/orbit/orbit.eprj3"`. The latter includes power without native rules. Expect `incomplete`, missing power and expected labels, and exit 2. A silk-only review must omit unrelated checks.
2. **U** is an authorized, unrouted project with known rules. Predeclare a legal default difference and a conflicting target in external profiles. Use fresh copies for capture. Check the profile source and original editor values separately.
3. **H** is an authorized routed board from a different product family than the trial. Select it before viewing candidate output. Require mixed routing, pours, editable text or artwork and at least one scoped rule. Use a second board if a case is absent. Declare expected objects from physical layer views and native rule readback. Test an intentional exception and a defect with an independent reviewer. Preserve the original trial as a regression input only.

Record the entire directory digest **before** inspection or copying. Follow [desktop acceptance](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md). Use fresh HALF_OFFLINE copies for every native attempt. Match path, project, session, Board, PCB and digest. Stop on any mismatch. Keep receipts outside the project. Release only acquired sessions. Recheck original files, global mode and unrelated sessions afterward.

### Desktop matrix D

On an isolated host, test a private cold start and a borrowed bridge separately. For each mode compare one task, two sequential tasks and two overlapping tasks on distinct fresh copies. Repeat with cancellation during open and after acquisition. Simulate unsafe replacements in controlled fixtures. Never use a user's window as a test subject.

Record the client version, mode, start and end times, task ownership, operation sequence, first error, cleanup, surviving sessions and digest checks. Keep identifying details private. Compare successful and failed calls at the same boundary. Change only one suspected cause per follow-up. Without a reproducible difference, retain the observations and defer recovery changes.

## Measurement protocol

Use the same machine, installed versions, selected checks and matched inputs. Measure the parent baseline first. Warm both versions, then alternate at least five runs per side. Separate cold starts from warm runs. Record median, range, failures, exit codes and work counts. Count errors in the totals. Exclude incomplete runs from speed comparisons. Investigate any difference smaller than the observed variation before claiming an improvement.

For 7A and 7B use Orbit with all checks and the preselected dense H report. The 50% canonical budget leaves room for additional examples and coverage details. The 60% stdout budget also allows for formatting. Both limits were approved before implementation. Compare each separately to its own full response. A silk-only result has no ratio target. Retain all critical evidence regardless of size. For 8 and 9 use call counts and side effects as the primary cost checks. Measure the user-visible command time too. The budgets in the plan are review decisions, separate from measured baseline facts.

## Integration and review

Run `bash tools/qualify.sh` at each phase boundary. Check both installed wheels and the bundled examples. Follow [Skill acceptance](../../../../tests/desktop/SKILL_ACCEPTANCE.md) for a future authorized trial. Grade the submitted evidence and side effects, allowing different commands and valid design choices. Check a narrowly scoped request, explicit delegation and an existing routing hold.

If the owner later authorizes agent evaluation, freeze the baseline and candidate separately. Use the same neutral task, board digest, model and budget in fresh sessions. Keep expected locations private. Record whether each concern was localized, counted only, missed or misclassified. Include a held-out board and an intentional exception. Count invented passes, unintended changes and unnecessary requests for approval. Any false approval or unauthorized edit fails the trial. Measure discovery separately with an untagged prompt. Report individual outcomes until repeated matched runs support a comparison.

Keep a private record per change with the source revision, package versions, inputs, commands, observed results, thresholds, missing coverage, rollback and reviewer. Report unit, live and cost results separately. A simulated check cannot close a desktop requirement. A passing native check cannot close assembly, RF or hardware validation.
