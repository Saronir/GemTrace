#!/usr/bin/env bash
# Terminal-independent convergence run. Use the same command to resume.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python_bin="${GEMTRACE_PYTHON:-python3}"
binary="${GEMTRACE_BINARY:-build/gemtrace}"
workers="${GEMTRACE_JOBS:-8}"
profile="${GEMTRACE_PROFILE:-work}"
dest="${GEMTRACE_OUT:-results/scintillation-$profile}"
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
        exec "$python_bin" tools/viewer.py --port 0 --preset scintillation --binary "$binary" \
            --scintillation-results "$dest" "$@";;
    start|run|bench|plan|verify|status|pack|compare) ;;
    *) echo "Use plan, bench, start, run, status, view, compare, verify or pack." >&2; exit 2;;
esac
exec "$python_bin" -u -m tools.research.scintillation "$action" --out "$dest" --profile "$profile" \
    --binary "$binary" --jobs "$workers" "$@"
