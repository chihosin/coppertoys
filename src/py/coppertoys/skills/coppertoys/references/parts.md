# Official Pro library evidence

Use `ctc parts fetch` to query an exact LCSC part number. Cruncher calls the CopperToys SDK, which queries the official EasyEDA Pro library API. The SDK command `coppertoys lib inspect` returns the same inspection report. Use `ctc parts compare` to review the resulting report against one embedded DEVICE. Component instances can override definitions. Check the actual placement, netlist and BOM separately.

## Query the library

Use an authorized Pro session on a verified HALF_OFFLINE copy. Confirm the path and session identity as described in [project operations](operations.md). Write the report to a fresh path outside the project.

```sh
ctc parts fetch --session "$SESSION" --lcsc C21190 --out "$PRO_REPORT"
```

Check `status`, the exact supplier ID and all returned matches. The SDK uses the native device, symbol and footprint APIs. The report contains library and document UUIDs, device properties, named pins, pad geometry and available 3D model bindings. An unavailable or ambiguous result requires review. Use a current report for the selected part. Omit `--out` to print only JSON, or use `--client` to select the Pro executable. A failed native query leaves the report path absent.

## Compare a saved project

Choose the exact embedded DEVICE UUID from the SDK library health report. Use the saved Pro report as comparison input. The SDK compares library-source identities, supplier and manufacturer part numbers, pin and pad mappings and supported pad geometry. It also checks model references and native transforms.

```sh
ctc health --path "$MANIFEST"
ctc parts compare --pro "$PRO_REPORT" --path "$MANIFEST" --device "$DEVICE" --out "$REPORT"
```

The comparison is read-only and does not launch Pro. An optional `--expected-sha256` binds the input report to its independently recorded digest. The result records both the report and saved project digests.

Review `conflicts` and `incomplete` before any relink. Missing sources, duplicate identities, multi-unit symbols, unsupported pad geometries and unavailable model data can prevent a match. A matching model binding or transform does not establish that the physical 3D model is available or fits the board. Verify geometry and effective schematic and PCB properties after importing or reopening a copy.
