# PCB diagnostics and evidence acceptance

[Plan](README.md) · [Interfaces](interfaces.md) · [Fixtures and methods](evidence.md)

**2026-12-30 · Local candidate after `0f72be6` · SDK and Cruncher 0.6.0**

Phases 7 through 9B are implemented. The owner approved separate optional views, the output and work budgets, and a controlled reproduction before 9C. No spontaneous desktop startup failure occurred. **9C is deferred.** The borrowed bridge survived all runs. Private cold starts still need a separate machine or a closed editor. One routed fixture changed its rule representation on open, limiting full native review on that board.

## Installed regression coverage

Ran `bash tools/qualify.sh` on the cumulative phase 7 and 8 file sets reconstructed over the baseline, then checked those results against the combined working tree. Phase 8 excludes the phase 9 failure handling in the two shared Cruncher files. All three qualifications passed.

| Included work | SDK tests | Cruncher tests | JavaScript tests |
| --- | ---: | ---: | ---: |
| 7A and 7B | 1,749 | 137 | 71 |
| Through 8B | 1,757 | 140 | 71 |
| Through 9B | 1,782 | 142 | 71 |

The combined run also passed contract generation and index checks, wheel installation, solver package tests, documentation links and CLI examples. The single Skill entry, shared protocol and receipt format stayed unchanged. One independent reviewer examined diagnostics and rules. A second reviewed native evidence and cleanup. Regression tests cover the corrections below.

## Phase 7 results

After warmup, five alternating runs per mode used the same saved inputs, Python 3.12 and pinned dependencies. Each size was constant across all five. The detailed candidate command matched baseline stdout and stderr byte for byte, including exit 2 for incomplete evidence. The summary preserved this status. Every sampled pointer resolved. No unmapped checks or unexpected failures occurred on either input.

| Input | Canonical bytes, full → summary | Retained | CLI stdout bytes, full → summary | Retained |
| --- | ---: | ---: | ---: | ---: |
| Orbit | 12,583 → 3,126 | 24.8% | 27,215 → 5,000 | 18.4% |
| H | 29,084 → 6,296 | 21.6% | 59,652 → 10,460 | 17.5% |

Both fit the 50% canonical and 60% stdout budgets. Median elapsed seconds with minimum and maximum follow. These timings support no speed claim.

| Input | Baseline full | Candidate full | Candidate summary |
| --- | --- | --- | --- |
| Orbit | 0.280 (0.276–0.289) | 0.278 (0.274–0.282) | 0.276 (0.276–0.280) |
| H | 1.800 (1.773–1.883) | 1.805 (1.777–1.881) | 1.793 (1.739–1.862) |

- Instrumented CLI calls on Orbit, H and the archived routed trial each made one project read, one review, one copper audit and one pass through each selected geometry screen. No desktop or SVG call occurred. An independent stroke and zone intersection check on H matched all 19 covered IDs among 253 traces. The two inspection crops shared the same frame, layer, net and trace. Frozen coverage alone cannot justify deleting a trace.
- **7B live limitation.** The full H review rejected native evidence with `Stale RULE` on both versions. Four rule records differed after opening the copy, including a copper rule. Routing and copper alone worked with the receipt. Keep the identity check. A complete H power comparison still needs a matching rule snapshot. On the archived routed trial, adding matching evidence replaced missing power with a located pad attachment observation. Missing expected labels and the independent drill failure stayed visible.
- Review caught malformed findings that could appear as measured jogs. Reason-only records now remain unresolved or report an unmapped source. Oversized coordinates cannot abort the whole summary.

## Phase 8 results

- **8A.** Saved plans on U, H and a second routed board J matched the baseline with no desktop calls. U used one native capture per version (15.34 and 15.80 seconds). Only transient session evidence differed among pre-existing fields. Independent editor rule readback confirmed that a 5 mil target is legal against a 10 mil track default, while the 18 mil via target falls below the 19.685 mil minimum. Mixed clearances kept the full default set unresolved. The explanation identifies the six readable size fields as partial. It leaves the existing approval record, conflict lists and placement decision intact. Only synthetic inputs exercised approval.
- **8B.** External test profiles selected actual route widths from H and J. One 12.205 mil route met a scoped 12 mil target. Empty saved selectors remained unresolved. On J a 10 mil route met its saved 5 mil minimum and failed a scoped 12 mil profile minimum. A second 5 mil route met the saved minimum but missed the 10 mil preference. Withholding the region on both boards produced an unknown comparison. The commands retained exit 4 with insufficient evidence. No supplied assertion became a verified board measurement.
- The repeated-route test made two rule resolutions across two distinct contexts including 1,000 repeated routes. The review uncovered a declared pair whose other member differed from the supplied peer. Both CLI and SDK now identify the pair's own rule. A missing length rule no longer hides known width limits. Ranking and existing decisions stayed unchanged.

## Phase 9 results

The baseline and candidate used JLCEDA Pro 4.1.148 on macOS. Each operation used a fresh HALF_OFFLINE copy with the full source inventory checked before and after. All six native checks per version returned sealed failed checks with exit 3. There were zero operational failures in these runs. Each task opened and closed one owned session and made two bridge invocations. Operation counts matched the baseline. Offline replay matched the live breakdown on all six receipts. The simulated writer test also checked one copper audit per check, no extra audit or session for replay and identical sealed bytes.

| Check | Baseline seconds | Candidate seconds | Independent result |
| --- | ---: | ---: | --- |
| H | 18.70 | 19.49 | Zero DRC, four sheets with one ERC warning each, four component identity differences, clean copper audit |
| Archived routed trial, single | 16.25 | 17.00 | Zero DRC and ERC, matching connections, two traces within drill slots |
| Routed then U, sequential | 16.24 / 15.11 | 16.87 / 15.35 | Same routed result. U had 165 DRC findings and 33 disconnected nets |
| Routed and U, overlapping | 17.75 / 16.21 | 17.43 / 16.32 | Same outcomes as sequential execution |

The counts above were cross-checked against the recorded editor data. A separate pass compared numbered pins and component identity sets, and tested buffered trace strokes against holes. No films, manufacturing approval, hardware checks or new blind trials were attempted.

- **9A.** The explanation verifies the exact receipt from the current invocation. A regression replaces it with another valid receipt with the same summary but different DRC details. The CLI rejects the replacement. A historical receipt can retain its recorded success when a newer copper check is absent. The current geometry outcome is incomplete and the existing delivery guard still requires complete evidence.
- **9B.** Injected cancellation at open dispatch and after acquisition returned 130 with no receipt. The first case opened no session. The second closed its one acquired session. Injecting the same bridge error at open and invoke on the borrowed path gave exit 1, one attempted open and matching SDK and CLI diagnostics. Only the second case acquired a session. It closed successfully. No injected failure produced a receipt. A separate test preserves the first error when identity validation, final copy verification or cleanup also fails.
- **Remaining desktop coverage.** The existing service, global mode and session inventory were unchanged. No foreign session or server was closed. Private startup, socket replacement and mode changes were simulated. The shared host cannot qualify a private cold start, an interrupted open already in flight or its timing. The live matrix records individual observations, not five-run startup distributions. Do not attribute a cause to the earlier blind trials or add recovery logic from these results.

Resume with [matrix D](evidence.md#desktop-matrix-d) on an isolated host. If a failure recurs, preserve the first divergent operation and its control for review before any retry, wait or scheduling change. Private copies, local traces, wheel hashes and per-run measurements stay outside the repository.

## Phase 18C follow-up

Two archived open diagnostics replayed on both fixture paths. Each used one open, zero retries, zero additional diagnostics and zero foreign closes. Late sessions remained unclaimed. The shared host supplied successful borrowed application opens only. A separate client help timeout occurred before open and supplies no evidence of a command-space trigger. The isolated cold-start, overlap and cancellation matrix remains open. **9C stays deferred.** See the [phase 18C record](../pcb-verification/README.md#desktop-startup).
