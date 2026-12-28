# Technical review

This review supports the [maintenance decisions and implementation record](README.md). The reference is the official client format documentation, the local SDK development snapshot and the installed mainland Pro executable. Source inspection, execution, archived evidence and proposals have different scopes.

## Source baseline

| Project and immutable revision | Tracked paths | What the review established |
| --- | ---: | --- |
| [EasyEDA client CLI, 5452c63](https://github.com/easyeda/easyeda-client-cli/tree/5452c638fca802ea29e27277479a56d869feb10a) | 4 | The tracked files are the README, [agent guidance](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/cli-for-ai.md), [command reference](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/easyeda-cli.md) and [format reference](https://github.com/easyeda/easyeda-client-cli/blob/5452c638fca802ea29e27277479a56d869feb10a/easyeda-format.md). The executable and Bridge ship with desktop Pro. A documentation commit cannot pin the installed implementation. |

## Findings that determine reuse

### Native library identity

Use [Pro library inspection](../../../../src/py/coppertoys/circuit.py) to read exact LCSC device matches, including symbol and footprint geometry and model references. Compare official library identities to [saved definitions](../../../../src/py/coppertoys/library.py) through the SDK's [native report comparison](../../../../src/py/coppertoys/library_compare.py).

### Client execution and admission

The installed JLCEDA Pro version was 4.1.128.eafc08c8. The SDK's [desktop transport](../../../../src/py/coppertoys/_desktop.py) already unwraps command responses. [`validate_source`](../../../../src/py/coppertoys/native.py) checks the inner validity and error count. Keep both checks. A successful process and outer `ok` can carry `value.ok=false`.

The local [client](../../../../src/py/coppertoys/client.py) tracks project and session ownership. Keep editor reads and writes bound to the verified target and release only sessions acquired by the SDK.

At the time of the review the desktop reported ONLINE with a disconnected Bridge. Only executable discovery, status and file format checks were exercised here. No mode change, native session, live library binding, refill, export or solver run took place. Native reopen and manufacturing evidence below came from an earlier run tied to the same directory digest.

### Native coordinate and planning constraints

The [local planner](../../../../src/py/coppertoys/planning/paths.py) supports bounded via search and offsets against a supplied differential spine. [Plane tools](../../../../src/py/coppertoys/planning/planes.py) create return reservations and stitching proposals. [Coverage](../../../../src/py/coppertoys/geometry.py) checks reference copper after refill.

Keep coordinate conversion at the adapter boundary. Native PCB mil map to board mm as `(0.0254*x, -0.0254*y)`. Preserve side, local pad angle, component pose, physical layer order, drill type and sheet identity separately.

## Controlled results

For generated or modified projects, check both native format validity and actual saved copper. A declared pour alone can leave a physical break. A deliberately incomplete test project indexed successfully while the SDK library health check rejected missing META and Pro reported format errors. Native validation, indexing and library health establish different properties. An earlier generated draft indexed successfully despite five missing PCB fields (including preferenceConfig and display) and a dangling schematic BLOB reference reported by Pro. Keep native format validation independent of the index.

### Existing board and independent checks

On a digest-checked copy of the archived Simcom A7680C Shield revision P8, Pro validated all four source streams with zero errors or warnings. Each stream had one informational cross-document reference. The SDK found 293 pads, 304 tracks, 73 vias and five zones. Saved-copper inspection found zero shorts, disconnected nets, open ends or isolated fills. The [SDK receipt checks](../../../../src/py/coppertoys/native.py) matched the archived native receipt to the copy, with zero PCB DRC items, zero connection differences and four schematic ERC warnings. The status remains **warnings**. [Delivery verification](../../../../src/py/coppertoys/delivery.py) matched the archived evidence and files. The KiTherm conversion resolved 61 footprints with explicit plated-slot approximation enabled.

Physical geometry checks must account for joined outline segments, local and component rotation, non-plated and slotted holes, actual fill caches, and instance-specific schematic terminals. For a rotated pad pair in the archived board, SDK minimum land spacing was 0.200 mm. An independent cross-section of the top Gerber along the centers showed 0.18254 mm of uncovered space. The center-line cut is a separate measurement and does not establish the global minimum. The independent pad-to-via measurement agreed with the SDK at 0.180 mm. Another open finding was a nominal 0.060 mm same-net gap between vias; compare that gap and the near-threshold 0.300 mm hole spacing with the fabricator's actual process rules.

Use the [desktop acceptance checklist](../../../../tests/desktop/DELIVERY_ACCEPTANCE.md) for new native evidence. Keep original projects, copies and raw evidence outside Git.
