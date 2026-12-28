# Third-party notices

CopperToys is an independent project maintained by Chiho Sin.
The repository's [MIT license](LICENSE) applies to the original project
materials, including source code, tests, documentation, examples, build scripts,
generated contracts and project-created assets. Copyright (c) 2026 Chiho Sin.

KiCad Monkey and KiCad Cruncher are independent projects used as design and
compatibility references. Where their source material is incorporated or adapted,
the original Wavenumber LLC MIT notice also applies to those portions. The
reference revision is [c85d679](https://github.com/wavenumber-eng/kicad_monkey/tree/c85d679c8de4bbba2abe9d966185f7d45cc93556).
The archived development snapshot used for comparison was
`13c1ea58128a487adce26d35231e62f2d46a24d3`. Neither reference project
is required to run the CopperToys SDK or Cruncher.

## Files with supplemental KiCad Monkey or KiCad Cruncher attribution

The following files contain incorporated or adapted source material, including
selected compatibility declarations and documented rendering adaptations.
The source attributions below apply to the identified files. The full upstream MIT
license is reproduced at the end of this document.

Under `src/py/coppertoys/`:

- `board_artwork.py`
- `design_json.py`
- `drawing.py`
- `easyeda_design.py`
- `easyeda_library.py`
- `easyeda_pcb.py`
- `easyeda_project.py`
- `easyeda_schematic.py`
- `fab/_fab_micro_step.py`
- `fab/_micro_step.py`
- `fab/fab.py`
- `fab/output.py`
- `fab/text.py`
- `footprint.py`
- `footprint_metadata.py`
- `graphic_svg.py`
- `net_labels.py`
- `netlist.py`
- `object_collection.py`
- `pad.py`
- `pcb_graphics.py`
- `pcb_objects.py`
- `schematic_types.py`
- `symbol_graphics.py`
- `symbol_svg.py`
- `variants.py`

Under `packages/coppertoys_cruncher/src/py/coppertoys_cruncher/`:

- `assembly.py`

The SDK includes this document in its wheel and source distribution. Cruncher
includes its own [package-specific third-party notices](packages/coppertoys_cruncher/THIRD_PARTY_NOTICES.md),
with the same upstream MIT license, for independent distribution.

## Fonts, vendored code and third-party notices

- `src/py/coppertoys/fab/newstroke.json` is Newstroke glyph data by
  Vladimir Uryvaev under CC0-1.0. The subset was obtained through KiCad Monkey
  and is bundled with the Python text renderer. See
  [its provenance](src/py/coppertoys/fab/NOTICE.txt).
- `docs/src/styles/landing-sc.woff2` is a subset of Fusion Pixel by TakWolf,
  under the SIL Open Font License 1.1. The original notice is in
  [LICENSE-fusion-pixel.txt](docs/src/styles/LICENSE-fusion-pixel.txt).
  The website build also publishes the notices of its other distributed fonts
  and Lucide/Feather icons.
- `docs/src/styles/coppertoys-display.woff2` is the project's own display
  typeface, generated from custom stroke paths, under the project MIT license.
- `packages/coppertoys_kitherm/src/py/coppertoys_kitherm/_vendor/kitherm/` contains
  selected KiTherm sources, under GPL-3.0-or-later. See the separate
  [thermal distribution notices](packages/coppertoys_kitherm/NOTICE.md).
  This combined thermal package is distributed under GPL-3.0-or-later.
- License and notice files retain their respective upstream notices. Dependency
  packages installed separately are governed by their own licenses.

The desktop editor and its CLI are supplied by the user. Product and service
names identify the supported file formats and integrations. No third-party
board project, customer exports, desktop installer or router is bundled.

The Python compatibility inventory is qualified against a local source snapshot.
The revisions above identify its history. They do not identify uncommitted
files. Keep the reference file digests with the external qualification record.
User scripts, comparison boards, original design files and editor receipts stay
outside all distributions. Test results do not grant redistribution rights.

## Upstream MIT notice

```text
MIT License

Copyright (c) 2026 Wavenumber LLC

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
