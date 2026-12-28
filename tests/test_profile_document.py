import json
import shutil

import pytest
from coppertoys.profiles.document import load_profile


def test_prose_table_and_tokens(tmp_path):
    p = tmp_path / "DESIGN.md"
    p.write_text(
        """---
name: Test
omitted: [motion, {section: spacing, reason: none}]
---
## Overview

| file |
| --- |
| [`@style/schematic.json`](style/schematic.json) |

```text
`@missing.json`
```

## Colors
```yaml
colors: {main: {blue: "#336699"}}
```
```yaml
typography: {label: {fontWeight: '400'}}
components:
  body: {textColor: "{colors.main.blue}", typography: "{typography.label}"}
```
"""
        + "\n`@style/schematic.json`" * 100
    )
    folder = tmp_path / "style"
    folder.mkdir()
    file = folder / "schematic.json"
    file.write_text(
        json.dumps(
            {
                "format": "easyeda.schematic-style.v1",
                "roles": {"note": {"component": "body", "nativeFontSize": 9}},
            }
        )
    )
    profile = load_profile(p)
    assert profile.data["tokens"]["components"]["body"] == {
        "textColor": "#336699",
        "typography": {"fontWeight": 400},
    }
    assert set(profile.data["hashes"]) == {"DESIGN.md", "style/schematic.json"}
    assert profile.data["locations"]["colors.main.blue"] == 17
    file.write_text(file.read_text() + " ")
    with pytest.raises(ValueError, match="Stale"):
        profile.verify()


@pytest.mark.parametrize(
    "text",
    [
        "---\ncolors: {}\ncolors: {}\n---",
        "---\ncolors: {}\n---\n```yaml\ncolors: {}\n```",
        "---\ncolors: {a: '{colors.b}', b: '{colors.a}'}\n---",
        "---\ncolors: {a: '{spacing.sm}'}\nspacing: {sm: 3px}\n---",
        "---\ncolors: {a: {b: red}, a-b: red}\n---",
        "---\ncolors: {a: invalid}\n---",
        "---\nname: !!python/tuple []\n---",
        "---\nname: &id [*id]\n---",
        "---\nspacing: {xs: .nan}\n---",
        "## Foo\n## Foo",
        "[`@tokens.json`](other.json)",
        "`@../tokens.json`",
        "`@/etc/test.json`",
        "`@https://host/file.json`",
        "`@missing.md`",
    ],
)
def test_invalid(tmp_path, text):
    p = tmp_path / "DESIGN.md"
    p.write_text(text)
    with pytest.raises(ValueError):
        load_profile(p)


def test_duplicate_and_symlink(tmp_path):
    p = tmp_path / "DESIGN.md"
    p.write_text("`@pcb.json`")
    f = tmp_path / "pcb.json"
    f.write_text('{"key":2,"key":3}')
    with pytest.raises(ValueError, match="Duplicate"):
        load_profile(p)
    f.unlink()
    f.symlink_to(p)
    with pytest.raises(ValueError, match="Linked"):
        load_profile(p)


def test_move(tmp_path):
    p = tmp_path / "A"
    p.mkdir()
    (p / "DESIGN.md").write_text("## Unfamiliar heading\n\nGuidance only.")
    q = shutil.copytree(p, tmp_path / "B")
    assert load_profile(p / "DESIGN.md").digest == load_profile(q / "DESIGN.md").digest


def test_swapped_and_aliased_file(tmp_path):
    from coppertoys.profiles.references import Inputs

    p = tmp_path / "note.txt"
    p.write_text("original")
    (tmp_path / "alias.txt").hardlink_to(p)
    inputs = Inputs(tmp_path)
    inputs.read(p.name)
    with pytest.raises(ValueError, match="alias"):
        inputs.read("alias.txt")
    replacement = tmp_path / "other.txt"
    replacement.write_text("original")
    replacement.replace(p)
    with pytest.raises(ValueError, match="Swapped"):
        inputs.finish()
