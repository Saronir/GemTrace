#!/usr/bin/env bash
# Terminal-independent convergence run. Use the same command to resume.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python_bin="${GEMTRACE_PYTHON:-python3}"
binary="${GEMTRACE_BINARY:-build/gemtrace}"
workers="${GEMTRACE_JOBS:-8}"
profile="${GEMTRACE_PROFILE:-work}"
dest="${GEMTRACE_OUT:-results/validation-$profile}"
action="${1:-plan}"
if (($#)); then shift; fi
for arg in "$@"; do
    case "$arg" in
        --out|--out=*|--profile|--profile=*|--binary|--binary=*)
            echo "Use GEMTRACE_OUT, GEMTRACE_PROFILE or GEMTRACE_BINARY." >&2; exit 2 ;;
    esac
done
case "$action" in
    view)
        exec "$python_bin" tools/viewer.py --port 0 --preset validation --binary "$binary" \
            --validation-results "$dest" "$@";;
    start|run|plan|verify|status|pack) ;;
    *) echo "Use plan, start, run, status, view, verify or pack." >&2; exit 2;;
esac
if [[ -z "${GEMTRACE_PYTHON:-}" && ( "$action" =~ ^(start|run|verify)$ || -n "${GEMTRACE_MEASUREMENTS:-}" ) ]]; then
    for py in python3 .venv-deep/bin/python3 ../GemTrace/.venv-deep/bin/python3 ../GemTrace-v0.26.0/.venv-deep/bin/python3; do
        if "$py" -c 'import sys, numpy; assert sys.version_info >= (3,10)' >/dev/null 2>&1; then
            python_bin="$py"
            break
        fi
    done
fi
if [[ -n "${GEMTRACE_MEASUREMENTS:-}" ]]; then
    set -- --measurements "$GEMTRACE_MEASUREMENTS" "$@"
fi
exec "$python_bin" -u -m tools.research.validation "$action" --out "$dest" --profile "$profile" \
    --binary "$binary" --jobs "$workers" "$@"
