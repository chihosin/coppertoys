#!/usr/bin/env bash
# Install only the four selected wheels, with third-party constraints from uv.lock.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dist="$(cd "${1:?expected release directory}" && pwd)"
work="$(mktemp -d "${TMPDIR:-/tmp}/coppertoys-install.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
unset PYTHONPATH
cd "$root"
uv export --locked --python 3.12 --all-packages --all-extras --no-emit-workspace \
    --no-hashes --no-header --no-annotate > "$work/versions.txt"
cd "$work"
uv venv --no-project --python 3.12 env
sdk=("$dist"/coppertoys-*.whl)
workflow=("$dist"/coppertoys_cruncher-*.whl)
em=("$dist"/coppertoys_openems-*.whl)
thermal=("$dist"/coppertoys_kitherm-*.whl)
[[ ${#em[@]} == 1 && ${#sdk[@]} == 1 && ${#workflow[@]} == 1 && ${#thermal[@]} == 1 ]]
uv pip install --python env/bin/python --no-index "${sdk[0]}"
env/bin/coppertoys --version
env/bin/python -IB -c 'from coppertoys import skill_path; assert skill_path().is_file() and skill_path(name="coppertoys-help").is_file()'
uv pip install --python env/bin/python --constraint versions.txt \
    "${sdk[0]}[design,solid,films,typeface,profile]" "${workflow[0]}" "${thermal[0]}[solver]" "${em[0]}"
uv pip check --python env/bin/python
env/bin/ctc version
env/bin/coppertoys-kitherm --help
env/bin/coppertoys-openems coupon --out demo
env/bin/coppertoys-openems prepare --path demo/source/line.eprj3 --board b --settings demo/settings.json --out case
test -s case/case.json
env/bin/python -IB "$root/examples/check_led.py"
env/bin/python -IB - <<'PY'
from importlib.metadata import version
from coppertoys.layout_rules import LayoutRules
from coppertoys_kitherm import export_project
import gmsh, scipy
assert version("coppertoys") == version("coppertoys-cruncher")
print("Thermal", version("coppertoys-kitherm"), "Gmsh", gmsh.__version__, "SciPy", scipy.__version__)
PY
