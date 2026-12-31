# Integrated SDK qualification

The local qualification of the PCB changes uses the source tree based on `31782ff`. Compare artifacts from the same run. The package version alone cannot distinguish these changes from the initial release.

## Reproduction

1. Follow [regression checks](../../../../CONTRIBUTING.md#regression-checks) with the locked dependencies. Append the selected manifest copies to `bash tools/qualify.sh`. Verify their full inventories before and after the run.
2. Use the [packaging procedure](../../../../RELEASING.md) with that qualification directory. Compare the SDK and Cruncher wheels tested in isolation and together with the files in the assembled package. Verify all four distributions, both installed Skills and the offline HTML template.
3. For a desktop claim, follow the [separate checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md). Replaying an archived receipt checks compatibility with that saved revision only.

## Review findings

The focused comparison exercised the same 343 cases on the incoming implementation and on the integrated fixes. The initial run failed 24 cases. The corrected run passed all 343. The failures included disabled copper, ignored aperture scaling, changed notch angles, ambiguous terminals, stale source identities and omitted branch evidence. Several parameter combinations exercise the same defect.

The default routing report and summary stayed identical on both archived native controls. On a larger draft, two apparent three-way acute joins resolved to two-way bends of about 135 degrees. Checking the stored endpoints against the readback grid explained the difference. Five alternating runs per version after warmup showed overlapping elapsed time ranges for all three default comparisons. This comparison includes review, summary and serialization on preloaded projects. It excludes editor startup and the optional style report.

## Local qualification on 2026-12-31

| Check | Observed result on macOS |
| --- | --- |
| Installed packages | 2,419 SDK tests and six subtests, 159 Cruncher tests, 67 openEMS adapter tests and 25 thermal adapter tests passed. The thermal mesh test also passed with the solver extra installed. |
| Contracts and release | The TypeSpec check, 71 JavaScript tests, two index contract tests and 14 release tests passed. All 19 copied manifests matched their expected directory digests. |
| Documentation | Both installed Skills matched the source. The checker covered 128 documents, 1,283 links and 263 CLI examples. |
| Distribution | The four wheels and four source archives matched the assembled files byte for byte. The SDK wheel SHA-256 starts with `6ccc0a020fb0` and Cruncher with `ec6edd6e4d7c`. The four-package install and the managed install, channel changes, rollback and removal passed in disposable environments. |
| Independent review | The installed viewer rendered 13 cases. Desktop save, reload and export and mobile import preserved the decisions. Reconciliation excluded the test judgments from calibration. |

Replaying seven saved revisions retained three warnings and four failures. Those outcomes are expected for the inputs. The installed SDK reproduced the recorded route comparisons. With a 1 mm parallel search range it reproduced all 13 existing labels. At 0.2 mm one decision changed. These labels came from the development set and cannot establish accuracy on new boards.

## Scope

The [pending checks](../../active/pcb-verification/README.md) require separate evidence. Do not infer physical performance, supplier approval or readiness for production from these results.
