#!/usr/bin/env python3
"""Make the profiles for other nozzle sizes from the 0.4 mm ones.

    python3 make_nozzle_profiles.py          # writes every ..._0.6mm_, 0.4HF, 0.6HF and 0.8HF next to its 0.4 mm file
    python3 make_nozzle_profiles.py --check  # exit 1 if a generated file is out of date

The 0.4 mm files stay the ones to edit (temperatures, speeds, flow caps, retraction, supports). Each
generated file is its 0.4 mm file with only the settings below changed: the ones that depend on the
nozzle's size. Run this again after changing a 0.4 mm file, and commit both.

The auto-slicer (Voron Print) fetches the file for the nozzle the printer was told about with
SET_NOZZLE (the NOZZLE_04, NOZZLE_06, NOZZLE_HF06 buttons); the profile's start G-code sends NOZZLE= to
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
# 0.30 first layer, 0.12 to 0.45 adaptive range (75% of the nozzle). The walls are as thick in mm as the 0.4 mm
# nozzle's three, never thinner: two from 0.6 mm on. HF = E3D's Revo High Flow nozzle of that size: only its flow cap
# differs (NOZZLE_FLOW). A bigger standard nozzle keeps the 0.4's cap: that is what the hotend melts.
SIX = {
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
    "perimeters": "2",
}
NOZZLES = {
    "0.4HF": {},
    "0.6": SIX,
    "0.6HF": SIX,
    "0.8HF": {
        "nozzle_diameter": "0.8",
        "extrusion_width": "0.92",
        "first_layer_extrusion_width": "1",
        "solid_infill_extrusion_width": "1.12",
        "top_infill_extrusion_width": "0.8",
        "layer_height": "0.4",
        "first_layer_height": "0.3",
        "max_layer_height": "0.6",
        "min_layer_height": "0.16",
        "ironing_spacing": "0.2",
        "perimeters": "2",
    },
}

# Per nozzle: settings that get at least this value; a material whose 0.4 mm file asks for more keeps its own,
# and a file without the setting gets the line. The 0.6 mm first layer (0.30 mm x 0.75 mm) lays 1.8 times the
# plastic per mm of the 0.4 mm one (0.25 x 0.50), and the first 0.6 mm PLA print (2026-12-14, drawer parts)
# showed a bad elephant's foot: 0.3 mm compensation, alongside SAVE_TUNING NOZZLE=0.6 Z_ADJUST=0.07 (the
# lift the 0.4 mm nozzle needed). ABS and ASA keep their 0.5.
NOZZLE_MINIMUMS = {
    "0.6": {"elefant_foot_compensation": 0.3},
    "0.6HF": {"elefant_foot_compensation": 0.3},
    "0.8HF": {"elefant_foot_compensation": 0.3},
}

# How much more a High Flow nozzle melts than the standard 0.4 mm one, by E3D's own numbers for both (mm3/s, 60 W HeaterCore:
# PLA 16, 22, 28 against 13; PETG 27, 31, 38 against 17; ASA 26, 29, 34 against 15). Our caps grow by as much: PLA 11 becomes 13.5,
# 18.6 and 23.7. TPU stays: it is the extruder that can't push it. Not tried yet (2027-01-01): a flow test after the first swap.
NOZZLE_FLOW = {
    "PLA": {"0.4HF": 16 / 13, "0.6HF": 22 / 13, "0.8HF": 28 / 13},
    "PETG": {"0.4HF": 27 / 17, "0.6HF": 31 / 17, "0.8HF": 38 / 17},
    "ASA": {"0.4HF": 26 / 15, "0.6HF": 29 / 15, "0.8HF": 34 / 15},
}
NOZZLE_FLOW["ABS"] = NOZZLE_FLOW["ASA"]


def derive(text: str, nozzle: str, material: str = "") -> str:
    values = dict(NOZZLES[nozzle])
    more = NOZZLE_FLOW.get(material.split("_")[0], {}).get(nozzle)
    if more:
        cap = float(re.search(r"^max_volumetric_speed = ([\d.]+)", text, re.M)[1])
        values["max_volumetric_speed"] = f"{round(cap * more, 1):g}"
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
