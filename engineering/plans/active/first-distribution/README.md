# Initial CopperToys release

Prepare v0.6.0 as the initial public release. The four Python distributions and the bundled Skill share this version.

## Handoff

- Follow the [release guide](../../../../RELEASING.md) and [installation guide](../../../../docs/GettingStarted.md) for packaging, checksums and managed installation.
- Run local qualification and installer checks with the current source and locked dependencies. Review [openEMS experimental scope](../../completed/coppertoys-openems/evidence.md#operator-review) and keep independent real-project evidence separate.
- When the GitHub repository is ready, run the hosted Linux release rehearsal and Windows installer checks. Run the separate macOS qualification.
- Obtain approval before creating a release tag or publishing its draft. Verify public downloads and both update channels after publication.

## Local candidate checks

- Full qualification passed on macOS, including 1,595 SDK tests, six subtests, 132 Cruncher tests, 71 JavaScript tests and both solver adapters.
- Release assembly verified four wheels, four source archives, both installers and dependency constraints against SHA-256 checksums. The installed CLI verified official library acquisition and comparison on synthetic native responses. The SDK distribution contains the EPRJ3 format guide.
- A disposable managed installation passed Stable, three local Main snapshots, Skill linking, upgrades, rollback and removal. Bilingual website tests and the 33-page static build passed.
- Hosted CI, public downloads and native platform acceptance remain separate from these local checks.
