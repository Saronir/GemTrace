#!/usr/bin/env bash
# Start anywhere. Only one writer per output directory. Rerun to resume.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python_bin="${GEMTRACE_PYTHON:-python3}"
renderer="${GEMTRACE_BINARY:-build/gemtrace}"
dest="${GEMTRACE_OUT:-results/fire-night}"
workers="${GEMTRACE_JOBS:-8}"
mode="${1:-run}"
if [[ $# -gt 0 ]]; then shift; fi
case "$mode" in
    plan|bench|run|verify) ;;
    *) echo 'Use fire-night.sh [plan|bench|run|verify] [--hours H] [--finalists FILE] [--stacks N]' >&2; exit 2 ;;
esac
# Avoid sending the post-run verification to a different directory.
for arg in "$@"; do
    case "$arg" in
        --out|--out=*|--profile|--profile=*) echo 'Set GEMTRACE_OUT or use python3 -m tools.research.firelab for another profile.' >&2; exit 2 ;;
    esac
done
cmd=("$python_bin" -u -m tools.research.firelab)
args=(--profile night --jobs "$workers" --binary "$renderer" --out "$dest")
if [[ $mode != plan ]]; then
    "$python_bin" -c 'import sys, numpy; assert sys.version_info >= (3,10), "Use Python >= 3.10"'
fi
"${cmd[@]}" "$mode" "${args[@]}" "$@"
if [[ $mode == run && -f "$dest/complete.json" ]]; then
    "${cmd[@]}" verify "${args[@]}"
fi
