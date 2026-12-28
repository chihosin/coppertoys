# Design Profile v2 acceptance

[Apply and redraw](README.md) · [Read-only evidence](../../completed/design-profile-v1/ACCEPTANCE.md)

PR03 passed local acceptance on 2026-12-28. The operator approved private experiments on named test inputs. PR08 and PR10 have native trial evidence. Public writers remain disabled. No approval covers production use, unattended batch edits or release. See the [common acceptance gates](README.md#common-acceptance-gates).

| ID | Evidence | Remaining gate |
| --- | --- | --- |
| PR03 | [Electrical equivalence](#pr03-electrical-equivalence) passed for the two-page positive pair, exact title change, two negative controls and the 20-sheet workload. | Recheck on the intended base before merge. A passing comparison grants no approval to edit. |
| PR08 | [Blank controls](#pr08-blank-board-controls) and [targeted imports](#pr08-selected-dimensions) verified the inner API payload and independent readback. | Pro panel review, matching control coverage, an eligible performance baseline, CLI and operator acceptance remain open. |
| PR09 | The physical preflight distinguishes realized geometry and configuration. Both real boards returned empty physical configuration. | A capable build must prove compatible configuration readback, material semantics, spans, dimensional tolerance and independent reopen. No physical setter was called. |
| PR10 | [Selected styles](#pr10-selected-styles) passed electrical comparison, change isolation and repeat checks. The corrected fixture passed independent print comparison. | Comparable performance runs, CLI and operator acceptance remain separate gates. |
| PR11 | A detached mapping preserved 999 unselected rows. Tests reject duplicate identities, reversed pairs, changed priority, unproven overlap, class mappings, unknown writable fields and dangling definitions. | Requires PR08. Effective rule lookup and native failure recovery remain unproven. No assignment setter ran. |
| PR12 | Detached simulation rejects locked wire groups, shared occurrences, collapsed segments and partial batches. Repeating the same two-segment move returned no changes. | Requires PR10, a complete bound PCB check and separate approvals for populated projects. No redraw was applied. |

## PR03 electrical equivalence

The installed comparator checked two independent JLCEDA Pro 4.1.140.8cc86230 sessions against the same multilingual two-page input. Each side had 59 PCB components, 57 electrical parts, 291 physical pads and 127 terminal groups. Both pages returned a complete schematic netlist and an identified baseline ERC warning. The PCB netlist and physical pads were read separately. Every page passed the 60-second consistency barrier. All five two-page runs reported zero PCB DRC findings.

| Input relative to the first read | Outcome | Observed evidence |
| --- | --- | --- |
| Unmodified copy | Equivalent | No differences or missing evidence |
| Visible title only | Equivalent with the exact test allowance | The wrong text or missing allowance gave a difference |
| One net alias | Different | A label conflict and affected pins were located. Each page reported two ERC findings |
| One NC flag removed | Different | The affected terminal lost its NC status and had a missing wire. Each page reported two ERC findings |

The fixtures were prepared separately. Every two-page variation retained the original PCB bytes. No editor save, routing, repour or profile writer was used for this work item. The allowed title substitution is a comparator test. PR10 still forbids changing text content.

Pro assigns each isolated project a new library ID. Treat only the current project's own library ID as local. Retain footprint identity and all pad records. The two PCB-only mounting holes omitted from both netlists were reconciled against specific saved components, footprint definitions, pad identities and native readback. Each had explicit BOM and conversion exclusions, an unnumbered, unconnected non-plated hole and no electrical net. Report them separately and include them in both component comparisons. General native checks and their mechanical requirements are unchanged.

Regression tests cover inherited values, bus order, repeated labels, empty attributes, rotated symbols with nonzero origins, coincident terminals, necessary zero-length wires, intentional shorts, duplicate pad numbers, unknown ERC targets and native value types. ERC identity includes the affected primitives and terminal details. Only exact coordinates of approved moves can be reported separately. Missing evidence, stale files, inconsistent wait data and contradictions between schematic and PCB names block a positive verdict.

### Twenty-sheet workload

A compact manifest was rewritten by Pro on first open. The digest check stopped the run before inspection. A fresh fixture with the same decoded manifest in the original serialization passed the open check. Adding 18 text-only sheets to the two populated sheets changed 57 generated channel IDs and 10 generated net names covering 20 pins. The two independent reads agreed with each other and preserved terminal partitions. Both reported one native import discrepancy. This pair now returns incomplete.

A separate benchmark fixture used an explicit one-to-one mapping for these generated IDs at construction. The original and the negative control were retained unchanged. The test verified the terminal and pad partition under the mapping before opening Pro. Both independent captures of this fixture had zero DRC findings and agreed across all 20 sheets. Each capture used one session and one native invocation for 20 schematic netlists and one PCB netlist.

Five alternating pairs compared trunk inspection and the installed comparator using those same two live reports. Both paths compiled one graph per side. Neither reopened a document or requested another native reading. Trunk reported the known PCB-only identity discrepancy. The comparator independently reconciled the holes. This is a count gate. The five pairs measure offline consumption of two live captures and do not measure repeated editor startup.

## PR08 blank-board controls

The approved experiment used six fresh HALF_OFFLINE copies, each with an independent reopen. The two API calls used the original inner configuration from the target. The four other trials called save alone. All six reopens matched all four rule getters and the observed stack, with no components and zero DRC findings. Each source directory retained its digest. Only test evidence was kept.

| Initial state | Action on each layer count | Saved result |
| --- | --- | --- |
| Original two-layer and four-layer fixtures | Ordinary save | Added 14 primitive settings on each board and changed manifest metadata. No rule records changed |
| Previously round-tripped two-layer and four-layer fixtures | Ordinary save | Entire directory digests stayed identical |
| Separate copies of those previously round-tripped fixtures | One unchanged overwrite and save | Active record bodies and order outside the document header stayed identical. Manifest version and update time changed. Both directory digests changed |

Compared with ordinary first saves, the earlier first overwrites added a creepage rule on both boards. The four-layer overwrite also added height and net-length tolerance rules and changed seven existing definitions, including spacing records. Matching getters alone cannot qualify a writer. Do not use a preparatory overwrite to normalize a target.

The internal proposal now rejects stale directories, missing route or selector checks, incomplete reads, unavailable setters and unresolved rule references. The blank controls have mixed clearances. They remain ineligible for default transfer. These controls used no changed values. The later uniform fixtures have independent identities and approvals.

## PR08 selected dimensions

On Pro 4.1.140.8cc86230, both previously saved, uniform blank targets passed one unchanged native round trip before the changed trials. The two-layer copy had 164 records and the four-layer copy had 172. Each transfer used three private sessions for capture, mutation and independent reopen, with one overwrite of the target’s inner configuration and one save. Readback matched all four rule scopes and the observed stack. Both DRC checks passed on each board. Neither board contained components or routed copper. A separate re-export and a repeated application yielded no further edits, setters or output.

| Field | Initial mil | Requested and reopened mil | Saved result |
| --- | ---: | ---: | --- |
| Default track | 6 | 8 | Width 8 |
| Via outer diameter | 20 | 22 | Radius 11 |
| Via drill | 12 | 10 | Radius 5 |

The paired legacy controls stopped at Pro source validation. Three primitive settings saved by Pro lacked the required display field on both fixtures. Those transfers remain diagnostic results. The current trial path validates every stream before mutation and after saving. Replaying the original requests with the installed build returned `INVALID_SOURCE` before either setter. Both destinations remained absent. Two new blank fixtures with explicit display settings passed source validation and matched every reviewed getter. The failed controls yield no performance comparison. Do not repair or normalize a user project to make it eligible.

On the revised fixtures, both unchanged overwrites preserved the explicit display flags. Both selected transfers passed source validation, exact saved-record checks and independent native readback. Re-export and repeat required zero edits and no additional overwrite. The two-layer saved-record reference used the destination directory as the new project name. This extra manifest change excluded it from paired evidence. The subsequent four-layer trials used the same project stem in distinct temporary directories.

Five local development pairs alternated the existing saved-record operation with the private native trial on the same four-layer input. Every pair matched all four rule getters and the stack after reopen. All ten results passed DRC and the independent saved-value check. The saved-record reference used two sessions. Each native trial used three sessions and one overwrite. The medians were 37.08 s and 57.14 s respectively. These timings include private copies, client startup, additional identity checks and session closure. Review preparation, the extra re-export and the repeat are separate. The session delta met the proposed count limit on this fixture. Formal performance remains open until the dependencies land and a fresh trunk baseline is recorded.

Private task sessions support headless execution only. No visible rule panel was inspected. Native configuration readback does not establish panel fidelity.

## PR09 physical stack

The installed CLI returned incomplete coverage and exit 4 for a matching layer count and for a two-to-four-layer comparison. The latter also reported an incompatible layer mapping. The configured stack getter returned empty even though the overwrite method was present. The local client documentation did not establish a writable material schema. Tests cover plane roles, layer identity, missing thickness, reversed spans and the 0.0005 mil copper tolerance. An independent capable build is still required.

## PR10 selected styles

Each test uses a multilingual two-page fixture, seven selected items and 143 unselected items. Only font size, weight and color are in scope. The first trial wrote each affected page once. Independent Pro inspections matched the saved terminal graph, 57 netlist components and 59 PCB components, including two PCB-only holes. PCB files were byte-identical. Both pages reached consistency, each retained one existing ERC finding by identity, and both DRC checks passed. A repeated application made no edits. A real one-millisecond consistency barrier timed out with a distinct diagnostic. Rechecking the separate alias fixture produced an electrical difference.

The first native print comparison found seven changed text styles and matching text content. Six labels intersected a decorative horizontal line in both prints. Enlarging the text emphasized the overlap. Reject this visual result. The installed geometry check now flags all six labels in the original input and rejects the selection before editing. A separate synthetic baseline places its divider outside the labels before review. The style writer may never move that divider.

On the newly approved fixture, the installed trial applied the same seven field sets. Both saved pages passed Pro format validation. Separate before and after sessions verified all page barriers, both netlists and ERC identities, zero DRC errors and unchanged PCB bytes. A second application made zero changes. The two independent native print exports retained all 686 text contents. Four labels on page one and three on page two changed as approved. Their seven text offsets changed with font size. Other SVG differences were generated IDs on text and circle elements. Color and grayscale details showed clear separation from the divider. This check covers only the seven items.

For the failure controls, the installed trial forced a real consistency timeout before staging and returned `SCHEMATIC_CONSISTENCY_TIMEOUT`. The separate PR03 alias pair was replayed through closed-copy validation using its existing native reports. Seven comparison and transaction modules matched the earlier wheel byte for byte. The changed alias failed the electrical comparison. Neither failure created an output. The alias control did not require another alias edit.

The existing `SchematicEdit.write_copy` command can edit properties and visibility. Its public API cannot express the selected free-text style changes. A comparison on different properties would need a separately approved workload. No sheet performance pass is claimed.

## Isolation and remaining gates

A second owned test session survived an independent project inspection. In a separate cancellation test the cancelled capture released its session and private copy. The peer retained its identity, server and project, then closed normally. The default desktop endpoint was disconnected at baseline. No check on an unrelated live user window is implied.

The profile dependencies are local working tree changes. Record the post-dependency trunk first for release measurements. Do not count an incomplete control, a mock or a different workload as a paired run. No result proves manufacturing readiness or compatibility with another build.

## Local regression

The paired SDK and Cruncher installation passed 184 focused tests. Full `bash tools/qualify.sh` passed 1,595 SDK tests plus six subtests, 128 workflow tests, 71 JavaScript tests, contracts, wheel tests and documentation. The independent wheel builds matched the qualification wheel hashes. Raw projects, exact approvals, print proofs, command logs, builds, per-run timings and source hashes stay outside Git.
