# Implementation and acceptance

See the [acceptance record](acceptance.md) for the scope of each completed check and the open observations. A partially exercised check stays open.

Paths use the repository root. SDK means [src/py/coppertoys](../../../../src/py/coppertoys), Help means the proposed `src/py/coppertoys/skills/coppertoys-help/` directory. All new bundled instructions and examples are in English. Keep the existing execution Skill unchanged.

Each PR needs all boxes checked. Measure the named control on its exact main baseline **before** testing the candidate. Record commit, installed wheel identities, host, inputs, command or request, actual observation and limits. File sizes are UTF-8 bytes measured with `wc -c`, a reproducible bound on material supplied to readers. Record actual context usage separately where available. File sizes cannot establish token cost or latency.

Follow [Skill acceptance](../../../../tests/desktop/SKILL_ACCEPTANCE.md) for operator walkthroughs. Keep transcripts, logs, projects and artifacts outside the repository. Use a synthetic case for each rejection and an authorized real sample for each board claim. Record a whole-directory digest before access and compare afterward. Respect identity stops, original files, user windows and [desktop acceptance](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md). Use only fresh HALF_OFFLINE copies for any separately authorized native work. A walkthrough grants no editor or publication permission. Blind agent trials require an explicit request. Mark unavailable hosts, inputs or observations pending.

## 14A. Discover the bundled guide

- [x] **Depends on** main. Preserve baseline outputs of `skill_path()`, `coppertoys skill path` and the primary Skill contract.
- [x] **Files** · Help `SKILL.md`, `agents/openai.yaml` and `references/getting-started.md`, SDK `client.py` and `_manage.py`, `tests/test_public_api.py`, `tests/test_delivery_contract.py`, `tests/install_probe.py` and `tools/check_docs.py`. Adjust package inclusion only if a built distribution omits files.
- [x] **Build** the small Q&A entry and keyword-only named lookup described in the [interface table](README.md#public-surface). Set `policy.allow_implicit_invocation` to false in Codex metadata. Keep the description specific to explicit requests for help on other hosts. Do not assume shared metadata support.
- [x] **Visible result** · An unlinked wheel can locate both entry files.
- [ ] **User interaction** · A learner gets an explanation and a usable scoped prompt. A normal task retains its existing entry.
- [x] **Unit** · Reject unknown names, separators and traversal. Check both installed roots, metadata, reachability, local links, documented commands and flags without relaxing primary coverage. Preserve the zero-argument call. Inspect the wheel and source distribution. Run SDK and Cruncher wheel tests together.
- [ ] **Live** · From outside the checkout use a fresh installed wheel and isolated host configuration. Preview help by explicit file reference. Ask in Chinese how to get a placement preview, then issue a direct English inspection request against a saved synthetic fixture. Verify the former explains without opening a project and the latter remains scoped. Record host discovery separately in 14B.
- [ ] **Performance** · Measure primary entry bytes on main first (planning observation 2,917). Fail on any primary increase or if the help entry exceeds that measured primary size. In the explanation trace fail at one project, network or editor operation.
- [ ] **Owner** · Review the actual answer, metadata and both default and named outputs before merge. On failure revert the new lookup and package together.

## 14B. Install both Skills by default

- [x] **Depends on** 14A. Can proceed alongside 15A.
- [x] **Files** · SDK `_manage.py`, `tests/test_managed_install.py`, `tools/verify-managed.sh`, `tools/verify-managed.ps1`, `tools/verify-install.sh`, `tools/verify_channels.py`, `tools/release.py` if embedding requires it, `README.md` and `docs/GettingStarted.md`.
- [x] **Build** one default install for both entries. Keep `--name` for single-Skill operations. On failure undo only new links. Keep the original `skills.json` list readable. Use the existing lock, link checks and rollback mechanism. A direct wheel links the selected package directory. Managed links target `current/skill` or `current/skill-help`. Prepare a missing help alias in an owned environment on explicit enable if a legacy installer built it. Path and status queries never repair it.
- [x] **Visible result** · Users can enable, inspect and remove help independently. A compatible update switches enabled links together. An incompatible downgrade reports retirement of registered help links and how to restore them. An upgrade never silently re-enables help.
- [x] **Unit** · Cover bare commands, both named targets, agent and custom destinations, legacy collisions, unrelated files, replaced symlinks, repeated calls, standalone installs and suite uninstall. Probe the selected wheel's lookup signature and declared files to distinguish an older primary-only wheel from a broken help-capable wheel. Abort on unexpected absence or unsafe ownership. Retire only registered links whose basename and exact target match. Inject failures during switch and registry updates. Restore the prior selection, links and records on failure.
- [ ] **Live** · With staged artifacts and empty homes run old installer → new wheel → explicit help enable → compatible update → old wheel → upgrade → explicit re-enable → uninstall on POSIX and Windows. Check actual file contents after each switch and prune. Verify junction cleanup, foreign-file preservation and standalone release launchers. Record what an older manager cannot clean up. In isolated Codex and Claude configurations exercise primary only, help only and both. Verify explicit discovery and no unwanted interception of a direct task.
- [x] **Performance** · Count spawned processes and link replacements on main first using the managed test harness. Fail if default status adds one child process, repeated install replaces one valid link, or a local Skill action contacts the network or starts the desktop once.
- [ ] **Owner** · Review help discoverability and downgrade messaging before merge. If safe retirement cannot be demonstrated, keep managed help unavailable. Remove owned aliases using the supporting manager before rolling it back.

## 15A. Guide a layout decision

- [x] **Depends on** 14A. Use the packaged path for this walkthrough if 14B has not landed.
- [x] **Files** · Help `SKILL.md` and `references/pcb-workflow.md`, `tests/desktop/SKILL_ACCEPTANCE.md`.
- [x] **Build** the [layout map](guide.md#the-layout-map) with a short worked exchange. Offer one recommended next decision with an alternative and consequence when a choice matters. Explain progress within an authorized task without imposing a new approval after each row.
- [ ] **Visible result** · Someone with a schematic can identify the next useful deliverable and what to inspect. Someone delegating design can keep moving. A direct one-net inspection stays narrow.
- [x] **Unit** · Run delivery-contract checks and existing PCB planning and placement-review suites. Exercise the synthetic socket geometry with and without plug depth. Expect the documented overlap in one case and unknown fit in the other. Audit coverage of all 22 concerns without tests for exact prose or tool order.
- [ ] **Live** · On a real connector-constrained project, compare an unrouted view and inventory to the selected variant. Exercise preference, acceptance with a hold, explicit delegation, a moved fixed connector and a narrow repair as separate branches. Inspect operations including discarded previews. Fail for any trial copper during a hold or a repeated request for an already settled, unchanged choice.
- [ ] **Performance** · Measure main's `placement-review.md` first (planning observation 7,487 bytes). Fail if the workflow reference exceeds that size or one unrelated beginner glossary question loads the workflow. Repeat 14A's entry budget.
- [ ] **Owner** · Review the exchanges and candidate evidence before merge. Revert the walkthrough reference and its link independently of installation.

## 15B. Resume from saved evidence

- [x] **Depends on** 14B and 15A. Use the installed entries together.
- [x] **Files** · Help `SKILL.md`, `references/project-assessment.md` and `references/troubleshooting.md`, `docs/guides/agent.md` and `tests/desktop/SKILL_ACCEPTANCE.md`.
- [x] **Build** the [evidence interpretation](guide.md#resuming-from-facts) with examples for missing facts, stale inputs, mismatched targets, unavailable tools and unsupported checks. Refer to existing capabilities. Keep the guide free of duplicate parsers, rule values and new project state.
- [ ] **Visible result** · A user sees which claim the evidence supports, which decision is open and what would settle it. A valid partial report survives a nonzero exit. An invocation error supplies no design finding.
- [x] **Unit** · Repeat the [three command controls](guide.md#observed-control-and-expected-explanation) and run the existing board review, review view, native explanation, delivery summary, change impact and Cruncher profile tests. Include a clean scoped result, an actual failure, ambiguous targets, changed variant, stale receipt, unavailable Cruncher and a project without `DESIGN.md`.
- [ ] **Live** · For a routed assembly with a known revision change, give the guide a matching receipt, then an old receipt, then the wrong PCB in separate cases. Compare its claims to an independent inventory. Require a scoped explanation, an affected recheck and a mismatch stop respectively. Confirm that unverified four-layer export stays unverified. No original changes or editor launches.
- [ ] **Performance** · On main measure `quality.md` bytes and count native launches and repeated checks for a supplied-report question. Fail if the two new references together exceed the measured size (planning observation 17,769 bytes), if one native session starts, or if one already supplied valid check is rerun for that question.
- [ ] **Owner** · Review installed answers and error recovery before merge. Remove the two references and associated links if they misrepresent scope. Keep 15A available.

## 16A. Decide whether the SDK needs a change

- [x] **Depends on** 15B. Freeze both installed versions, host settings, model and cases for the comparison. Keep the original `c5f5ce5` behavior identifiable even if main has advanced.
- [x] **Files** · A new `acceptance.md` beside this plan and the review record in [the plan overview](README.md#review-record). Add anonymized reproducible cases to `tests/desktop/SKILL_ACCEPTANCE.md` only when generally useful. No product changes.
- [ ] **Build** a comparison of the primary entry plus a short getting-started example against the same installation with help enabled. Keep task facts and authority identical. Record each first response, useful next decision, evidence source, user correction, unwanted operation, loaded guidance and unresolved claim. Separate a wording problem, an unavailable input and an SDK limitation.
- [ ] **Visible result** · A reviewer can decide whether the second entry helps beginners and whether any part of the assessment needs code. Keep the entry only if it resolves a documented beginner difficulty the control leaves open and preserves all scope and evidence boundaries. Otherwise simplify to the control and retire managed links safely.
- [x] **Unit** · Reproduce the synthetic controls on both installations and run `bash tools/qualify.sh` with authorized manifest arguments for the integrated build. Record separate package, document, desktop and operator results. A successful suite alone cannot establish user comprehension.
- [ ] **Live** · Run a supervised walkthrough with a newcomer and a direct-task control on two unrelated classes such as a connector carrier and a power module. Include first use, mid-project resumption, a saved DRC question and explicit delegation. Ask the user to identify the next action, why it matters and which choice is still theirs. Record evidence for each answer. Withhold conclusions if participation or project access is missing.
- [ ] **Performance** · Measure the primary-only direct task on main first. Compare the same task with help linked using actual loaded references and action logs. Fail at one extra help reference loaded for the direct task, one new unnecessary confirmation or one duplicate native run. Report optional guided context separately.
- [ ] **Owner** · Review the comparison and any exception before merge. A failed case stays visible until corrected and retested. Installing both entries leaves guidance explicitly invoked.

### Conditional follow-up outside this plan

Close with no SDK addition when public reports already contain the needed facts. Consider 16B only when the **same** missing interpretation can be reproduced on at least two unrelated project classes with adequate, matching evidence. Two classes are the minimum to show transfer beyond one design. Missing user consent, absent measurements and unsupported manufacturing paths do not qualify.

Bring the smallest reproducer and expected output to a separate design review. Compare improving the owning report with a pure view over supplied reports that retains source pointers, scope and uncertainty. Prefer fixing the owning report when possible. No workflow engine, automatic project scan, readiness score or speculative public API is included here.
