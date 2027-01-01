#!/usr/bin/env python3
"""Make the profiles for other nozzle sizes from the 0.4 mm ones.

    python3 make_nozzle_profiles.py          # writes every ..._0.25mm_ and ..._0.6mm_<MATERIAL>.ini next to its 0.4 mm file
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
# 0.30 first layer, 0.12 to 0.45 adaptive range (75% of the nozzle). The 0.6 mm flow caps are not changed: they
# are what the hotend melts, not what the nozzle passes. The 0.25 mm one (E3D's small Revo, yellow sock; there is no
# 0.2 mm one) passes less than the hotend melts: NOZZLE_CAPS. Its first layer is Prusa's for that nozzle.
NOZZLES = {
    "0.25": {
        "nozzle_diameter": "0.25",
        "extrusion_width": "0.29",
        "first_layer_extrusion_width": "0.32",
        "solid_infill_extrusion_width": "0.35",
        "top_infill_extrusion_width": "0.25",
        "layer_height": "0.12",
        "first_layer_height": "0.2",
        "max_layer_height": "0.18",
        "min_layer_height": "0.05",
        "ironing_spacing": "0.06",
    },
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

# Per nozzle: settings that get at least this value; a material whose 0.4 mm file asks for more keeps its own,
# and a file without the setting gets the line. The 0.6 mm first layer (0.30 mm x 0.75 mm) lays 1.8 times the
# plastic per mm of the 0.4 mm one (0.25 x 0.50), and the first 0.6 mm PLA print (2026-12-14, drawer parts)
# showed a bad elephant's foot: 0.3 mm compensation, alongside SAVE_TUNING NOZZLE=0.6 Z_ADJUST=0.07 (the
# lift the 0.4 mm nozzle needed). ABS and ASA keep their 0.5.
NOZZLE_MINIMUMS = {
    "0.6": {"elefant_foot_compensation": 0.3},
}

# Per nozzle: mm3/s at most, by material. 0.25 mm: what Prusa's profiles that come with PrusaSlicer 2.9 give that nozzle
# (Bambu's for its 0.2 mm one: 2 for PLA). TPU: a guess, a third of what it gets through 0.4 mm. Not tried here yet (2026-12-31).
NOZZLE_CAPS = {
    "0.25": {"PLA": 3, "PETG": 2, "ABS": 1.7, "ASA": 1.7, "TPU": 1},
}


def derive(text: str, nozzle: str, material: str = "") -> str:
    values = dict(NOZZLES[nozzle])
    cap = NOZZLE_CAPS.get(nozzle, {}).get(material.split("_")[0])
    if cap:
        values["max_volumetric_speed"] = f"{cap:g}"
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
    for key, low in NOZZLE_MINIMUMS.get(nozzle, {}).items():
        at = next((i for i, line in enumerate(lines) if line.split(" = ", 1)[0] == key and " = " in line), None)
        if at is None:
            end = len(lines) - 1 if lines and lines[-1] == "" else len(lines)
            lines.insert(end, f"{key} = {low:g}")
        elif float(lines[at].split(" = ", 1)[1] or 0) < low:
            lines[at] = f"{key} = {low:g}"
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
            new = derive(text, nozzle, m[1])
            if dst.exists() and dst.read_text() == new:
                continue
            stale.append(dst.name)
            if not check:
                dst.write_text(new)
    print(("Out of date: " if check else "Wrote: ") + (", ".join(stale) or "nothing"))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
