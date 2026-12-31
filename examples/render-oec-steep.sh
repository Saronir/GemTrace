#!/usr/bin/env bash
# One beauty render of the v0.27 challenger, without rounding its proportions.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
# Keep the measurement conditions identical when comparing the utility leader.
cut="${GEMTRACE_OEC:-steep}"
case "$cut" in
    steep) geometry=(0.4801612494 40.2167372818 39.573725662 0.0398499953 0.5375 0.03) ;;
    p093)  geometry=(0.4688374848 40.3471254001 39.3913220022 0.0408892959 0.5168285029 0.03) ;;
    n2)    geometry=(0.4801612494 40.2167372818 39.373725662 0.0398499953 0.5694522299 0.03) ;;
    5375)  geometry=(0.4801612494 40.2167372818 39.373725662 0.0398499953 0.5375 0.03) ;;
    *) echo "Set GEMTRACE_OEC to steep, p093, n2 or 5375." >&2; exit 2 ;;
esac
out="${1:-renders/local/oec-$cut.png}"
side="${GEMTRACE_SIDE:-512}"
mkdir -p -- "$(dirname -- "$out")"
exec "${GEMTRACE_BINARY:-build/gemtrace}" render \
    --cut old-european --material diamond --diameter 6.5 \
    --table "${geometry[0]}" --crown "${geometry[1]}" --pavilion "${geometry[2]}" \
    --culet "${geometry[3]}" --lower-half "${geometry[4]}" --girdle "${geometry[5]}" \
    --width "$side" --height "$side" --spp "${GEMTRACE_SPP:-2048}" \
    --max-depth 1024 --backend cpu --precision double --threads "${GEMTRACE_JOBS:-0}" \
    --light "${GEMTRACE_LIGHT:-studio}" --illuminant d65 --background dark \
    --yaw 22.5 --elevation 82 --fov 30 --polarization on --seed 2801 \
    --linear --output "$out"
