#!/usr/bin/env bash
# From the project root, e.g. SILK=0 SPP=128 bash examples/trans-sapphire.sh clear.png
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${GEMTRACE:-build/gemtrace}" render \
  --cut emerald --diameter 6.5 --ratio 1.35 --corner .15 --table .69 --crown 31 --pavilion 44 \
  --material pink-sapphire --zoning trans --silk "${SILK:-0.24}" --absorption-scale 1.35 \
  --birefringence uniaxial --optic-axis-yaw 0 --optic-axis-elevation 90 \
  --light studio --light-rotation 126 --light-size .80 --light-fill 1.15 \
  --background backlit --illuminant blackbody --temperature 6050 \
  --yaw 0 --elevation 88 --fov 30 --exposure 1.4 \
  --width 600 --height 810 --spp "${SPP:-512}" --seed 42 --max-depth 256 \
  --backend cpu --precision double --threads "${THREADS:-8}" \
  --output "${1:-renders/local/trans-sapphire.png}"
