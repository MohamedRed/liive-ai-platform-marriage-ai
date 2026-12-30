#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export PYTHONNOUSERSITE=1
unset PYTHONPATH
python3 "$root/dataflow/pipelines/streaming/scripts/stage_template.py" "$work/template"
cd "$work/template"
python3 launch.py --help >/dev/null
python3 check_package.py
python3 setup.py -q sdist --dist-dir "$work/dist"
cd "$work"
python3 -m pip install --quiet --no-build-isolation --no-deps --target "$work/worker" "$work"/dist/*.tar.gz
WORKER_PACKAGE="$work/worker" PYTHONPATH="$work/worker" python3 "$root/scripts/matching-smoke/consume.py"
