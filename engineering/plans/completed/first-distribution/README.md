# Initial CopperToys release

GitHub published [v0.6.0](https://github.com/chihosin/coppertoys/releases/tag/v0.6.0) on 2026-12-28. The four Python distributions and the bundled Skill share this version.

## Handoff

The initial distribution is complete. Use the [release guide](../../../../RELEASING.md) for future builds and [installation guide](../../../../docs/GettingStarted.md) for channel selection. Check each candidate against its own artifacts. The initial release predates the [PCB review changes](../pcb-output-evidence/README.md).

## Local candidate checks

- Full qualification passed on macOS, including 1,595 SDK tests, six subtests, 132 Cruncher tests, 71 JavaScript tests and both solver adapters.
- Release assembly verified four wheels, four source archives, both installers and dependency constraints against SHA-256 checksums. The installed CLI verified official library acquisition and comparison on synthetic native responses. The SDK distribution contains the EPRJ3 format guide.
- A disposable managed installation passed Stable, three local Main snapshots, Skill linking, upgrades, rollback and removal. Bilingual website tests and the 33-page static build passed.
- Hosted CI, public downloads and native platform acceptance remain separate from these local checks.
