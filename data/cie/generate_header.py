#!/usr/bin/env python3
"""Verify original CIE files and generate the compiled 380--780 nm subsets.

No network calls. The generated data retain CIE's CC BY-SA 4.0 licence.
"""
from pathlib import Path
import csv
import hashlib
import json

HERE=Path(__file__).resolve().parent
SOURCES=(
    ("observer","CIE_xyz_1931_2deg.csv","CIE_xyz_1931_2deg.csv_metadata.json"),
    ("illuminant_d65","CIE_std_illum_D65.csv","CIE_std_illum_D65.csv_metadata_v2.json"),
    ("illuminant_d50","CIE_std_illum_D50.csv","CIE_std_illum_D50.csv_metadata.json"),
    ("illuminant_a","CIE_std_illum_A_1nm.csv","CIE_std_illum_A_1nm.csv_metadata_v2.json"),
)
lines=[
    "// SPDX-License-Identifier: CC-BY-SA-4.0",
    "// Data: International Commission on Illumination (CIE).",
    "// Generated subsets (380--780 nm) of the official 1 nm observer/illuminants.",
    "// See data/cie/README.md and original metadata for attribution and changes.",
    "// Regenerate with: python3 data/cie/generate_header.py",
    "#pragma once",
    '#include "gemtrace/math.hpp"',
    "#include <array>",
    "namespace gemtrace::cie_tables {",
]
for symbol,filename,metadata in SOURCES:
    content=(HERE/filename).read_bytes()
    meta=json.loads((HERE/metadata).read_text())
    for item in meta["checksums"]:
        digest=hashlib.new(item["hashMethod"],content).hexdigest()
        if digest!=item["checksum"]:
            raise SystemExit(f"Official checksum mismatch for {filename}")
    rows=list(csv.reader(content.decode("utf-8-sig").splitlines()))
    rows=[row for row in rows if 380<=float(row[0])<=780]
    if [float(row[0]) for row in rows]!=list(range(380,781)):
        raise SystemExit(f"Unexpected wavelength grid in {filename}")
    kind="Vec3" if symbol=="observer" else "double"
    lines.append(f"// {meta['identifier']['identifier']}")
    lines.append(f"inline constexpr std::array<{kind},401> {symbol} = {{{{")
    for row in rows:
        values=",".join(row[1:])
        lines.append("    "+("Vec3{"+values+"}" if kind=="Vec3" else values)+",")
    lines.append("}};")
lines.append("} // namespace gemtrace::cie_tables")
destination=HERE.parents[1]/"include/gemtrace/cie_tables.hpp"
destination.write_text("\n".join(lines)+"\n")
print(f"Verified four source tables; generated {destination}")
