#!/usr/bin/env bash
# Run locally from any directory, or on a clean CI runner.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
work="$(mktemp -d "${TMPDIR:-/tmp}/coppertoys-qualification.XXXXXXXX")"
work="$(cd "$work" && pwd)"
echo "Qualification results in $work"
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1
uv lock --check --python 3.12
uv export --locked --python 3.12 --all-packages --all-extras --no-emit-workspace \
    --no-hashes --no-header --no-annotate > "$work/versions.txt"
export UV_CONSTRAINT="$work/versions.txt"
uvx --from ruff==0.17.7 ruff check --no-cache src/py examples tests packages/coppertoys_{cruncher,kitherm,openems}/{src,tests} tools
uv run --no-project --python 3.12 python -IB -m unittest discover -s tools -p 'test_release.py'
(
    cd src/tsp
    npm ci --ignore-scripts --no-audit --no-fund
    npm run check:contracts
)
bash tests/wheel.sh "$work/sdk"
bash packages/coppertoys_cruncher/tests/wheel.sh "$root" "$work/workflow"
py="$work/workflow/env/bin/python"
uv pip install --python "$py" -r contracts/requirements.txt gerbonara==1.6.3
uv pip check --python "$py"
"$py" -IB -m pytest -c /dev/null -p no:cacheprovider -q contracts/test_index.py
"$py" -IB tests/index_cli.py "$@"
uv build --no-sources --out-dir "$work/dist" .
uv build --no-sources --out-dir "$work/dist" packages/coppertoys_cruncher
for wheel in "$work"/{sdk,workflow}/dist/*.whl; do
    cmp "$wheel" "$work/dist/${wheel##*/}"
done
uv build --no-sources --out-dir "$work/thermal" packages/coppertoys_kitherm
uv build --no-sources --out-dir "$work/openems" packages/coppertoys_openems
"$py" -IB tools/artifacts.py "$work/dist" "$work/thermal" "$work/openems"
uv venv --no-project --python 3.12 "$work/openems/env"
em="$work/openems/env/bin/python"
uv pip install --python "$em" "$work/dist"/coppertoys-*.whl "$work/openems"/*.whl pytest
uv pip check --python "$em"
"$em" -IB -c 'from importlib.util import find_spec; assert not any(find_spec(n) for n in ("openEMS","CSXCAD","coppertoys_kitherm"))'
"$em" -IB -m pytest -c /dev/null -q -p no:cacheprovider packages/coppertoys_openems/tests
export COPPERTOYS_OPENEMS_BIN="$work/openems/env/bin/coppertoys-openems"
echo "Verified packages in $work/dist, $work/thermal and $work/openems"
uv venv --no-project --python 3.12 "$work/thermal/env"
thermal="$work/thermal/env/bin/python"
uv pip install --python "$thermal" "$work/dist"/coppertoys-*.whl "$work/thermal"/*.whl pytest
uv pip check --python "$thermal"
"$thermal" -IB -c 'from importlib.util import find_spec; assert all(find_spec(n) is None for n in ("kitherm", "scipy", "gmsh"))'
"$thermal" -IB -m pytest -c /dev/null -q -p no:cacheprovider packages/coppertoys_kitherm/tests
wheel=("$work/thermal"/coppertoys_kitherm-*.whl)
uv pip install --python "$thermal" "${wheel[0]}[solver]"
uv pip check --python "$thermal"
"$thermal" -IB -c 'import scipy, gmsh; from importlib.util import find_spec; assert find_spec("kitherm") is None'
"$thermal" -IB -m pytest -c /dev/null -q -p no:cacheprovider packages/coppertoys_kitherm/tests -k test_mesh_install
COPPERTOYS_KITHERM_BIN="$work/thermal/env/bin/coppertoys-kitherm" "$py" -IB tools/check_docs.py
echo "External project qualification requires a separate pinned evidence inventory."
if [[ -n "${COPPERTOYS_EVIDENCE_INDEX:-}" ]]; then
    "$py" -IB tests/sdk_parity/qualification.py "$COPPERTOYS_EVIDENCE_INDEX" \
        "${COPPERTOYS_EVIDENCE_ROOT:?missing evidence root}" \
        "${COPPERTOYS_REFERENCE_ROOT:?missing reference root}" \
        --sha256 "${COPPERTOYS_EVIDENCE_SHA256:?missing independent inventory digest}"
fi
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf 'qualified=%s\n' "$work" >> "$GITHUB_OUTPUT"
fi
