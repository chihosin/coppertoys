# Design Profile v1 acceptance

**Complete for local read-only review.** The operator accepted the five public review surfaces and limits below, conditional on passing technical checks. Those checks passed on the working tree based on `c7a62eb69d2f0199e41abd07ce7672e639533f5b`. This decision covers software behavior only. [Apply and redraw](../../active/design-profile-v2/ACCEPTANCE.md) remains open. No release, design approval, agent trial or manufacturing sign-off was requested.

[Completed checklist](README.md) · [Examples](../../../../examples/README.md#review-design-profiles) · [SDK and CLI guide](../../../../src/py/coppertoys/skills/coppertoys/references/design-profiles.md)

## Results by work item

| ID | Verified behavior | Limit retained in v1 |
| --- | --- | --- |
| PR01 | Five direct getters agreed with the captured rules and observed stack. An independent sixth call confirmed empty physical configuration. Two-layer and four-layer copies preserved saved copper order, including an inner plane. A controlled peer survived normal reads and cancellation. | Both physical methods exist on JLCEDA Pro 4.1.140.8cc86230. No usable configuration was returned. Other builds remain unverified. |
| PR02 | The installed CLI handled plain Markdown and a relocated five-file draft. Its supported token counts agreed with the pinned designmd 0.5.0 results, including 47 colors, 8 typography entries and 10 components upstream and 5, 2 and 7 in the draft. A broken path and an unknown token each returned 2. | The optional reader implements a documented alpha subset. Draft files remain guidance. The base installation reports the required extra when asked to parse Markdown. |
| PR04 | Independent exports matched byte for byte on each reference board. The private snapshot retained all readable values. The portable files contained no original path, source digest, board, PCB or session identifiers. Two uniform controls matched all 14 legacy defaults, including saved radii versus native diameters. | Mixed clearances, custom definitions, private selectors and unknown materials require separate review. Omitted information prevents a lossless export claim. |
| PR05 | The relocated bundle compared with its own source had no comparable changes. Two targets each showed one proposed change from 7 to 6 mil. One protected assignment appeared in the native net rows. The other was present only in the saved records. Human and JSON reports agreed, including the review IDs. | Both comparisons returned 4. The Git diff also explained why the target assignment stayed local. A zero delta never hides incomplete coverage. |
| PR06 | The installed checker inspected 150 items on two pages. The source SVGs from Pro and eight detached outputs were compared at A3 and A4 size. The checker found the clipped heading on page one, wrong title weight on page two and ambiguous text left for review. | Pro exported the source only. Browser font fallback, estimated bounds and theme differences remain visible. The proposed product name and title touch on both pages and were flagged. The review retains `nativeFidelity: unverified` and returns 4. |
| PR07 | Margin first ranked A ahead of B. Area first reversed them only when the outline was adjustable. C failed the return-path requirement. A tighter region, unsupported via span, ambiguous selector or missing proof excluded affected candidates. | Project scripts supply measurements and verification flags. Ranking establishes neither electrical integrity nor fabrication readiness. |

## Native checks and exceptions

Before opening Pro, the run verified the full directory digests of ten existing inputs. Two uniform clearance controls and one two-page fixture with deliberate visual defects were prepared separately. All thirteen digests matched at the final audit. Only fresh local copies were opened. The default desktop endpoint remained disconnected. The private bridge reported global `HALF_OFFLINE` before and after the reads. Its process, socket and the unrelated controlled session stayed stable. A raised cancellation before the profile invocation released the owned copy. The final session list was empty. No profile setter ran.

One separate legacy inspection stopped at `PCB changed during text export` on a populated four-layer copy. The legacy path requests copper text artwork. The v1 capture does not. The affected run was discarded and its sessions were released. The saved input digest remained unchanged. A separate four-layer control without artwork had identical saved rule records and identical native definitions. Only the configuration name differed. Both readers rejected the mixed clearance projection on that control. The same rejection was reproduced from the populated board's direct getter data. The additional artwork check remains unresolved and confers no fabrication evidence.

The first sheet export harness allowed only 20 seconds for page consistency and returned no usable proof. A fresh copy with the established 60-second limit passed both page checks. The independent `getSvgFile` archive supplied the two reference pages. Each before and proposed pair in color and grayscale preserved all 686 text entries, 68 junction positions and 86 no-connect marks across the two pages. All 199 visible pin numbers matched distinct native labels and had non-overlapping browser boxes at paper size. These comparisons cover text and markers on this fixture. They do not establish general print fidelity, connectivity or a native after-image.

## Regression coverage

- The comparison rechecks the profile and target tree before returning. Changed Markdown comments, referenced JSON and target contents invalidate stale results. A different review ID never authorizes a write.
- Tests preserve private classes, region and pair assignments, material data, mixed spacing, layer overrides and unselected definitions. A missing dielectric, changed inner-layer role, duplicate selector or inconsistent radius cannot pass silently.
- Detached previews preserve visible part properties. Pin label sizes were calibrated against the independent SVG on this build. Saved wire endpoints and terminal anchors distinguish branches from crossings. A dashed border marks probable clipping. The text overlay links roles and uncertainty to source IDs. Existing drawings without a profile stayed unchanged.
- The installed checker rejected out-of-range pair widths and ambiguous regions. A synthetic rules-only comparison returned 0 for equality, 3 for a default-only difference and 4 for an unprojected maximum change. An unknown auxiliary layer stayed private and both export modes reported incomplete coverage.

## Performance

Five paired runs per row used identical inputs. Values are local median milliseconds. The native measurements reused one warm, verified session and exclude startup. The controls use the source baseline and implemented prerequisites together because the numbered work items have not landed as separate branches. Session isolation was tested separately.

| Work | Control | Profile | Evidence |
| --- | ---: | ---: | --- |
| Read 400 citations | 0.076 | 3.797 | Both paths opened five files totaling 22,902 bytes. No session, process launch or network access. This gate counts reads. |
| Export 1,000 assignments | 3207.543 | 3662.844 | Five shared results matched. Only the separate physical getter was added. No write or repour. |
| Compare 1,000 assignments | 3673.466 | 3675.723 | One target capture, one width difference, 1,000 protected assignments and revalidation of both inputs. |
| Render 20 sheets | 5.512 | 15.334 | One project read, 400 items and unchanged unstyled drawings. Optional before and after previews took 30.762 ms in a separate run. |
| Check 1,000 routes | 2.103 | 6.059 | Exactly 20 distinct rule resolutions matched direct inspection. No session. |

All count and time limits in the [plan](README.md#common-acceptance-gates) passed. The measurements make no claim about cold startup, larger inputs or another client build.

## Build and evidence

Two independent development builds produced matching SDK and Cruncher wheels for Python 3.12.

The installed focused run passed 64 tests including drawing regressions. Full `bash tools/qualify.sh` passed 1,518 SDK tests plus six subtests, 128 workflow tests and 67 JavaScript tests. It also exercised contracts, distributions, optional packages and documentation. Pro board comparisons used the same profile and bridge code as the final pair. Only the drawing module changed after the board replay build. Sheet acceptance and the 20-sheet measurement used the final drawing code.

Keep the private review page, commands, native data, samples, wheel and source hashes, input inventory, review decision and logs outside Git. Recheck affected inputs and behaviors on a fresh copy after any change. Follow the [desktop checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md) for any future native operation.
