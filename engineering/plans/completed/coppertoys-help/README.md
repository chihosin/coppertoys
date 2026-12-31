# An optional guide for CopperToys users

**Implementation complete.** See the [acceptance record](acceptance.md) and [open host and user checks](../../active/pcb-verification/README.md#help-and-interaction-review). Use `$coppertoys-help` for someone who has a schematic and wants to know what to do next, why it matters and what a good result looks like. It can also explain a single feature or help someone resume an existing board. Keep `$coppertoys` as the execution entry. Users can request a guided job in ordinary language and continue in the same conversation.

## Implementation order and ownership

The original plan put discovery first. Installation and workflow guidance shared that baseline. Resuming from saved evidence required both. Each row links to its [acceptance checklist](stages.md). Owner review of interactions remains open.

| PR | Depends on | Change | Files in scope | Review |
| --- | --- | --- | --- | --- |
| [14A](stages.md#14a-discover-the-bundled-guide) | main | Package and locate a useful help entry | New Skill, SDK client, path command, package and document checks | Entry and answers |
| [14B](stages.md#14b-install-both-skills-by-default) | 14A | Link both entries by default and support selecting one | Manager, install and channel probes, setup docs | Install, update and rollback |
| [15A](stages.md#15a-guide-a-layout-decision) | 14A | Teach the PCB workflow one decision at a time | Help workflow reference and Skill acceptance cases | Examples and interaction boundaries |
| [15B](stages.md#15b-resume-from-saved-evidence) | 14B + 15A | Advise from existing evidence | Help assessment and troubleshooting references, acceptance cases and user guide | Reports and handoff |
| [16A](stages.md#16a-decide-whether-the-sdk-needs-a-change) | 15B | Compare with today's single entry and decide whether an SDK gap remains | Acceptance record and anonymized cases | Results and decision |

The owner approved all three decisions and implementation through 16A. The [acceptance record](acceptance.md) distinguishes installed behavior from pending user and platform checks. A possible 16B needs a separate proposal. [User experience and evidence](guide.md) specifies the behavior to review.

## Approved decisions

1. **One installation command.** `coppertoys skill install` links both entries. Use `--name` to select one. Help remains explicitly invoked in Codex. An upgrade alone leaves the user's selection intact. The [previous decision](../../completed/progressive-skill/README.md) deferred a split until repeated accidental work. We have no such finding. The new reason to test a second entry is that beginners may lack the vocabulary to ask for the right task. Compare it with a short example in the existing user guide before recommending it widely.
2. **Teach the work through decisions.** Show the current outcome, the tradeoff and a useful next action. Adapt to a user's starting point and delegation. Keep the [existing Skill](../../../../src/py/coppertoys/skills/coppertoys/SKILL.md) in charge of design work. Preserve every existing placement hold. Introduce no new approvals, mandatory tools, process presets or per-project progress files.
3. **Reuse public evidence first.** Explain what is known, what the user has decided and what remains unverified separately. Keep rules in Design Profile, calculations in the SDK and recurring operations in Cruncher. Only propose a shared SDK addition for a reproducible gap across unrelated projects.

## Alternatives and compatibility

| Option | Benefit | Cost and decision |
| --- | --- | --- |
| One entry with a new documentation example | No installation change | Requires knowing where to start. Use as the control and fallback. |
| Optional help plus the current execution entry | Beginners can ask for a walkthrough. Experienced users keep their existing starting context. | A second installation target needs lifecycle tests. Recommended for the trial. |
| Public Skill for every stage or a persistent workflow engine | Direct stage lookup or a saved cursor | Duplicates the existing topic references and makes progress drift from the actual board. Defer. |

Keep the help entry small. `references/getting-started.md` covers first use and `references/troubleshooting.md` covers common failures. Load `references/pcb-workflow.md` for guidance and `references/project-assessment.md` for a scoped assessment. Link only existing files within the Skill. Resolve specialist guidance on demand from the primary `SKILL.md` returned by the same installation's [skill_path()](../../../../src/py/coppertoys/client.py). A shared installation directory or a sibling symlink is unnecessary. Missing or mismatched local guidance limits the answer to what can be supported.

### Public surface

| Request | Observable result |
| --- | --- |
| `coppertoys.skill_path()` or `coppertoys skill path` | Existing primary `SKILL.md` file and existing CLI response shape |
| `coppertoys.skill_path(name="coppertoys-help")` or `coppertoys skill path --name coppertoys-help` | Bundled help `SKILL.md` file, whether linked or unlinked |
| `coppertoys skill install` | Link both Skills together. Keep the primary `path` and `status` fields and add `paths` keyed by Skill name. |
| `coppertoys skill install --name coppertoys-help` | Link just help at the selected destination |
| `coppertoys skill status --name coppertoys-help` | Inspect just that destination using existing linked, absent or conflict semantics |
| `coppertoys skill uninstall --name coppertoys-help` | Remove only the matching owned link |

The [manager](../../../../src/py/coppertoys/_manage.py) supports both entries. The named path command above returned a usage error on the baseline. Use the two literal names. Keep the primary default for path, status and uninstall. Preserve single-Skill JSON results and the existing `--agent` or `--dir` options. Keep the standalone installer importable outside an installed SDK. Support old wheels with their zero-argument lookup.

### Why version switching matters

A throwaway POSIX probe exercised the installed manager's `_switch` with three synthetic version trees under an isolated home. The first help-capable tree had been prepared as an older manager would prepare it, with only the primary alias. A second tree contained both aliases. The last was a rollback to a primary-only package. Values below are marker contents or observed link states.

| Public help link policy | First enable | Update | Rollback |
| --- | --- | --- | --- |
| Pin the first wheel directory | 1 | 1 | 1 |
| Always target `current/skill-help` without checking | Dangling | 2 | Dangling |
| Prepare the alias when needed and retire an owned link on downgrade | 1 | 2 | Absent |

The primary marker remained readable. The implementation uses the third policy. The probe simulated alias preparation and retirement. It did not exercise a packaged installer, its ownership register, fault recovery, pruning or Windows junctions. See the [14B results](acceptance.md) for the installed checks and remaining platform coverage.

## Review record

The planning baseline passed 132 existing tests across managed installation, delivery contracts, public API, placement review, PCB planning, board review, review views, delivery summaries, change impact and native explanations. These results cover existing behavior only. See [installed results and open checks](acceptance.md) for the implementation.

- [x] Owner accepted the three decisions and requested implementation.
- [ ] Each PR has independent unit, live, performance and review evidence.
- [x] 16A records a provisional recommendation. Install both entries by default, keep guidance optional and defer further SDK changes.
