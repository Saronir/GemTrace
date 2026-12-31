#!/usr/bin/env bash
# Quick start for a fresh source release. Run in a terminal with the scientific
# environment activated or set GEMTRACE_PYTHON to its interpreter.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if [[ "${1:-}" == paired ]]; then
    shift
    exec bash examples/paired-overnight.sh launch "$@"
fi
export GEMTRACE_PROFILE="${GEMTRACE_PROFILE:-work}"
export GEMTRACE_JOBS="${GEMTRACE_JOBS:-8}"
which_study=certification
case "${1:-}" in
    both|certification|scintillation|validation|focus) which_study="$1"; shift ;;
esac
if [[ "$which_study" == both ]]; then
    if [[ -n "${GEMTRACE_OUT:-}" || ! "$GEMTRACE_PROFILE" =~ ^(work|pilot|smoke)$ ]]; then
        echo "Use distinct default result directories and a shared work, pilot or smoke profile for both." >&2
        exit 2
    fi
    if ! [[ "$GEMTRACE_JOBS" =~ ^[1-9][0-9]{0,2}$ ]] || (( GEMTRACE_JOBS < 2 || GEMTRACE_JOBS > 128 )); then
        echo "Choose a total of 2 to 128 jobs for both workers." >&2
        exit 2
    fi
    for arg in "$@"; do
        case "$arg" in
            --jobs|--jobs=*) echo "Use GEMTRACE_JOBS to divide the CPU budget." >&2; exit 2 ;;
        esac
    done
fi
if [[ -z "${GEMTRACE_PYTHON:-}" ]]; then
    for py in python3 .venv-deep/bin/python3 ../GemTrace/.venv-deep/bin/python3 ../GemTrace-v0.27.0/.venv-deep/bin/python3 ../GemTrace-v0.26.0/.venv-deep/bin/python3; do
        if "$py" -c 'import sys, numpy; assert sys.version_info >= (3,10)' >/dev/null 2>&1; then
            export GEMTRACE_PYTHON="$py"
            break
        fi
    done
fi
if [[ -z "${GEMTRACE_PYTHON:-}" ]] || ! "$GEMTRACE_PYTHON" -c 'import numpy,sys; assert sys.version_info >= (3,10)'; then
    echo "Activate a Python 3.10+ environment with NumPy, or set GEMTRACE_PYTHON." >&2
    exit 2
fi
export GEMTRACE_PYTHON="$("$GEMTRACE_PYTHON" -c 'import sys; print(sys.executable)')"
if [[ -z "${GEMTRACE_BINARY:-}" ]]; then
    make -j"${GEMTRACE_BUILD_JOBS:-$(nproc)}"
fi
"${GEMTRACE_BINARY:-build/gemtrace}" --version
if [[ "$which_study" == both ]]; then
    extra=$(( (GEMTRACE_JOBS + 2) / 3 ))
    primary=$(( GEMTRACE_JOBS - extra ))
    echo "Certification gets $primary jobs and scintillation gets $extra."
    GEMTRACE_JOBS="$primary" bash examples/certification-work.sh plan "$@"
    GEMTRACE_JOBS="$extra" bash examples/scintillation-work.sh plan "$@"
    GEMTRACE_JOBS="$primary" bash examples/certification-work.sh start "$@"
    GEMTRACE_JOBS="$extra" bash examples/scintillation-work.sh start "$@"
else
    bash "examples/$which_study-work.sh" plan "$@"
    bash "examples/$which_study-work.sh" start "$@"
fi
echo "Monitor with the matching examples/*-work.sh status command and the same profile."
