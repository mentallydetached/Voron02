#!/usr/bin/env python3
"""Make the profiles for other nozzle sizes from the 0.4 mm ones.

    python3 make_nozzle_profiles.py          # writes every ..._0.6mm_<MATERIAL>.ini next to its 0.4 mm file
    python3 make_nozzle_profiles.py --check  # exit 1 if a generated file is out of date

The 0.4 mm files stay the ones to edit (temperatures, speeds, flow caps, retraction, supports). Each
generated file is its 0.4 mm file with only the settings below changed: the ones that depend on the
nozzle's size. Run this again after changing a 0.4 mm file, and commit both.

The auto-slicer (Voron Print) fetches the file for the nozzle the printer was told about with
SET_NOZZLE (the NOZZLE_0_4 / NOZZLE_0_6 buttons); the profile's start G-code sends NOZZLE= to
PRINT_START, which then uses that nozzle's pressure advance, retraction and Z offset (SAVE_TUNING).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "0.4"
PATTERN = re.compile(r"^Voron02_Ellis_Decorative_11mm3_0\.4mm_([A-Z0-9_]+)\.ini$")

# Per nozzle: the value of each nozzle-dependent setting. Line widths keep the 0.4 mm file's ratios to the
# nozzle (115% normal, 125% first layer, 140% solid infill, 100% top surface). Layer heights follow Bambu
# Lab's 0.6 mm profiles: 0.30 standard (the auto-slicer passes its own layer height on every slice),
# 0.30 first layer, 0.12 to 0.45 adaptive range (75% of the nozzle). The flow caps are not changed: they
# are what the hotend melts, not what the nozzle passes.
NOZZLES = {
    "0.6": {
        "nozzle_diameter": "0.6",
        "extrusion_width": "0.69",
        "first_layer_extrusion_width": "0.75",
        "solid_infill_extrusion_width": "0.84",
        "top_infill_extrusion_width": "0.6",
        "layer_height": "0.3",
        "first_layer_height": "0.3",
        "max_layer_height": "0.45",
        "min_layer_height": "0.12",
        "ironing_spacing": "0.15",
    },
}


def derive(text: str, nozzle: str) -> str:
    values = NOZZLES[nozzle]
    lines = text.split("\n")
    seen = set()
    for i, line in enumerate(lines):
        key = line.split(" = ", 1)[0]
        if " = " in line and key in values:
            lines[i] = f"{key} = {values[key]}"
            seen.add(key)
        elif line.startswith("printer_settings_id = "):
            lines[i] = line.replace(f"({SOURCE}mm)", f"({nozzle}mm)")
    missing = set(values) - seen
    if missing:
        raise SystemExit(f"Not in the 0.4 mm file: {', '.join(sorted(missing))}")
    if lines and lines[0].startswith("#"):
        lines[0] = lines[0].replace(f"{SOURCE} mm nozzle", f"{nozzle} mm nozzle")
    lines.insert(1, f"# Made by make_nozzle_profiles.py from the {SOURCE} mm file: edit that one, then run it again.")
    return "\n".join(lines)


def main() -> int:
    check = "--check" in sys.argv[1:]
    stale = []
    for src in sorted(HERE.glob("*.ini")):
        m = PATTERN.match(src.name)
        if not m:
            continue
        text = src.read_text()
        for nozzle in NOZZLES:
            dst = src.with_name(src.name.replace(f"_{SOURCE}mm_", f"_{nozzle}mm_"))
            new = derive(text, nozzle)
            if dst.exists() and dst.read_text() == new:
                continue
            stale.append(dst.name)
            if not check:
                dst.write_text(new)
    print(("Out of date: " if check else "Wrote: ") + (", ".join(stale) or "nothing"))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
