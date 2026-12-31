#!/usr/bin/env bash
# Run against a clean checkout with uv, Python 3.12 and Node.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$(pwd -P)"
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1
run="${1:-$(mktemp -d)}"
mkdir -p "$run"
run="$(cd "$run"; pwd)"
uv build --no-sources --wheel --out-dir "$run/dist" .
wheel=("$run"/dist/*.whl)
test "${#wheel[@]}" = 1
shasum -a 256 "${wheel[0]}"
node --test tests/*.test.mjs
envdir="$run/none"
uv venv --python 3.12 --no-project "$envdir"
python="$envdir/bin/python"
uv pip install --no-index --python "$python" "${wheel[0]}"
uv pip check --python "$python"
uv pip freeze --python "$python" > "$run/base.txt"
(
    cd "$run"
    env -i HOME="$run" PATH="" "$python" -IB - base "$run/dist" "$root" < "$root/tests/install_probe.py"
    version="$("$python" -IB -m coppertoys --version)"
    test "$version" = "$("$envdir/bin/coppertoys" --version)"
    test "$version" = "coppertoys $("$python" -IB -c 'import coppertoys as sdk; print(sdk.__version__)')"
)
uv pip install --python "$python" "coppertoys[design,films,production,solid,typeface,profile] @ file://${wheel[0]}" pytest
uv pip check --python "$python"
uv pip freeze --python "$python" > "$run/none.txt"
"$python" -IB -c 'from coppertoys import candidate, design'
"$envdir/bin/coppertoys" --version
for command in native-index native-display native-pair-holes native-check native-films; do
    "$envdir/bin/coppertoys" "$command" --help >/dev/null
done
"$envdir/bin/coppertoys" pcb review --help | grep -F -- '--sites' >/dev/null
status=0
"$envdir/bin/coppertoys" pcb review --path "$run/absent.eprj3" --sites \
    > "$run/invalid-sites.json" || status=$?
test "$status" = 1
"$python" -IB -c 'import json,sys; assert json.load(sys.stdin)["error"]["message"] == "--sites requires --summary"' < "$run/invalid-sites.json"
"$python" -I -m pytest -c /dev/null -p no:cacheprovider -q -rs tests
