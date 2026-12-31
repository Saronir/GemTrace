#!/usr/bin/env bash
# Opt-in Linux/gfx1201 build. No system install and no changes to build-hip.
set -euo pipefail
cd "$(dirname "$0")/.."
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo "JOBS must be a positive integer" >&2; exit 2; }
for tool in git cmake make python3; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 2; }
done
if [[ -z ${HIP_PATH:-} && -z ${ROCM_PATH:-} ]]; then
    if command -v hipconfig >/dev/null; then
        HIP_PATH="$(hipconfig -p)"
    elif command -v hipcc >/dev/null; then
        HIP_PATH="$(dirname "$(dirname "$(command -v hipcc)")")"
    elif [[ ! -x /opt/rocm/bin/hipcc && -x /opt/rocm/core-10.1/bin/hipcc ]]; then
        HIP_PATH=/opt/rocm/core-10.1
    fi
fi
export HIP_PATH="${HIP_PATH:-${ROCM_PATH:-/opt/rocm}}"
export ROCM_PATH="${ROCM_PATH:-$HIP_PATH}" HIP_PLATFORM=amd
export PATH="$HIP_PATH/bin:$ROCM_PATH/bin:$PATH"
export LD_LIBRARY_PATH="$HIP_PATH/lib:$ROCM_PATH/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
[[ -x "$HIP_PATH/bin/hipcc" ]] || { echo "Set HIP_PATH to your ROCm 7+ SDK directory" >&2; exit 2; }
root=${HIPRT_ROOT:-"$PWD/build-hiprt/deps/HIPRT"}
pin=0629d08568fff39f9a36bf9ee800fc7bac5bb096
if [[ ! -e "$root" ]]; then
    mkdir -p "$(dirname "$root")"
    GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --branch 3.2.0.ceba893 \
        https://github.com/GPUOpen-LibrariesAndSDKs/HIPRT.git "$root"
fi
root="$(realpath "$root")"
[[ "$(git -C "$root" rev-parse HEAD)" == "$pin" ]] &&
    git -C "$root" diff --quiet HEAD -- || {
        echo "Expected an unmodified HIP RT checkout at $pin. Set HIPRT_ROOT to a fresh path." >&2
        exit 2
    }
cmake -S "$root" -B build-hiprt/sdk -DCMAKE_BUILD_TYPE=Release \
    -DNO_UNITTEST=ON -DFORCE_DISABLE_CUDA=ON -DBAKE_KERNEL=ON -DBITCODE=OFF -DHIP_PATH="$HIP_PATH"
cmake --build build-hiprt/sdk --target hiprt03002 --parallel "$jobs"
test -s "$root/hiprt/cache/Kernels.h"
make -j"$jobs" hiprt HIPRT_ROOT="$root" HIPCC="$HIP_PATH/bin/hipcc"
build-hiprt/gemtrace devices
