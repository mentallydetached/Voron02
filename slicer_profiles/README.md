# Slicer profile for the cloud slicer

Five files, one per material: `Voron02_Ellis_Decorative_11mm3_0.4mm_PLA.ini`, `..._PETG.ini`, `..._ABS.ini`, `..._ASA.ini`
and `..._TPU.ini`. Print and printer settings are identical in all of them; only the filament part differs. The home server's
auto-slicer (share-to-print) reads these same files from the printer, so a change here is used by the next print. In SimplyPrint, import
each one with the PrusaSlicer engine and tag it with its own material only.

They are the Ellis "Decorative Standard (11 mm3/s)" print profile, taken from
a SuperSlicer 2.4 export of your own (generated 2022-11-10), adjusted only so it fits this printer. The export is a **0.4 mm**
profile (`nozzle_diameter = 0.4`, printer name "Ellis - Voron (0.4mm)"), for a 350 mm Voron 2.

## What was changed (everything else is byte for byte the original)
| Setting | Was | Now | Why |
| - | - | - | - |
| `bed_shape` | 350 x 350 | 120 x 120 | Voron 0.2 |
| `max_print_height` | 320 | 120 | Voron 0.2 (`position_max: 120`) |
| `start_gcode` | `PRINT_START` | `M104 S0`, `M140 S0`, then `PRINT_START` with `BED`, `EXTRUDER`, `MATERIAL`, `NOZZLE` | one-click: the printer picks its material and nozzle settings itself |
| `start_gcode` | `EXTRUDER=` added `extruder_temperature_offset` | removed | SuperSlicer-only placeholder (it was 0); PrusaSlicer-based slicers stop with an unknown variable error |
| `extrusion_width`, `first_layer_`, `solid_infill_`, `top_infill_extrusion_width` | 115% / 125% / 140% / 100% | 0.46 / 0.5 / 0.56 / 0.4 mm | same widths: SuperSlicer takes % of the nozzle, PrusaSlicer % of the layer height (100% became 0.2 mm). Values in mm are read the same by both. They are for the 0.4 mm nozzle |
| `start_gcode`, `before_layer_gcode` | - | `SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]` before `PRINT_START`, `CURRENT_LAYER=1` after it, `CURRENT_LAYER={layer_num + 1}` at every layer change | layer progress ("layer 212/480") in Fluidd and Home Assistant. PrusaSlicer runs `before_layer_gcode` from the second layer on, hence the extra layer 1 line |
| `wipe_tower_x/y` | 180 / 140 | 10 / 10 | the wipe tower is off, but the old position was outside a 120 mm bed |
| `fill_pattern` | monotonic | gyroid | PrusaSlicer has no monotonic sparse infill and refused the whole profile ("Invalid value for --fill-pattern"); gyroid is its own default, density stays 10% |
| `top_fill_pattern`, `bottom_fill_pattern` | monotonicgapfill | monotonic | SuperSlicer-only; PrusaSlicer substituted monotonic anyway |
| `seam_position` | cost | aligned | SuperSlicer-only; PrusaSlicer substituted aligned anyway |
| `bridge_flow_ratio` | 85% | 0.85 | PrusaSlicer takes a ratio and rejected 85% as out of range |
| `max_layer_height` | 75% | 0.3 | PrusaSlicer takes mm (75% of the 0.4 nozzle); as a percentage it broke support generation ("negative spacing") |
| `fuzzy_skin_point_dist`, `fuzzy_skin_thickness` | 200% / 150% | 0.8 / 0.3 | PrusaSlicer takes mm (fuzzy skin itself is off) |
| `printer_settings_id`, `print_settings_id` | Ellis names | names that say Voron 0.2 | so the presets are recognisable |
| `bed_custom_model`, `bed_custom_texture`, `host_type`, `print_host`, `printhost_*`, `physical_printer_settings_id`, `threads` | set | removed | paths and settings of the original PC |

Speeds (perimeters 150, external perimeters 80, infill 300, bridges 140), accelerations (750 to 3500), line widths (115%,
first layer 125%, infill 160%), layer height 0.2, first layer 0.25 and the volumetric limit of 11 mm3/s are untouched.
`11 mm3/s` is the conservative Ellis variant; if your hotend melts more, raise `max_volumetric_speed` after a flow test.

## Before you use it
- **Filament parts.** ABS is the original tuned "ABS - KVP" (250 C, bed 110, flow 0.924, fan 50 to 100%).
  PLA (210 C, bed 60, fan 100%) and PETG (235 C, bed 80, chamber 35, fan 30 to 50%) use the temperatures from
  `config/materials.cfg`, with a neutral flow of 1.0 that is **not tuned**: run a flow test and set the extrusion
  multiplier before trusting them. `filament_type` is set correctly in each, which is what `MATERIAL=` sends.
  ASA is the ABS file with ASA temperatures (255 C, bed 105; flow 0.924 from ABS, not tuned for ASA). TPU is the PLA file
  with the filament part of the `Voron02_TPU_95A.ini` preset (230/235 C, bed 50/55, 3 mm3/s, 0.8 mm retraction, fan 50%).
- **Retraction stays in the slicer** (0.5 mm at 30 mm/s, 0.2 mm z-hop), as in the Ellis profile. The retraction numbers in
  `config/materials.cfg` only apply if you switch on "use firmware retraction".
- Pressure advance: the profile's filament start G-code has its `SET_PRESSURE_ADVANCE` lines commented out. Leave them that way and
  the printer's per-material and per-nozzle values are used.
- **Tested with PrusaSlicer 2.9.2** (command line, Debian trixie, Dec 2026): all five profiles load with no substitutions and
  slice; the output starts `PRINT_START BED=.. EXTRUDER=.. MATERIAL=.. NOZZLE=0.4` (TPU sends `FLEX`, which the printer
  reads as TPU). The rows above are what it took. Background: the file comes from SuperSlicer. SimplyPrint's cloud slicer runs PrusaSlicer, OrcaSlicer
  and others, not SuperSlicer, so options that exist only in SuperSlicer (for example the `monotonicgapfill` fill patterns, bridge type,
  thin wall merging and overhang speed by width) can be ignored or replaced by defaults on import, and then the print will not
  be identical to what SuperSlicer produces. Check the import messages, the start G-code and the bed shape, and print a calibration
  cube before trusting it.

## Fast variants (ABS, ASA, PETG, PLA): untested

**PLA_FAST (2026-12-12):** the PLA file with ASA_FAST's motion settings (the accelerations, top speeds, start G-code and retraction 0.4 / Z-hop 0.08 below); it keeps PLA's temperatures, full cooling, 15 s minimum layer time and its 11 mm3/s flow cap (ASA_FAST uses 9). Sliced estimates for the runout sensor foot at 0.12 mm: 87 -> 69 min (Decorative), 108 -> 76 min (Functional strength: 4 walls, 40 %). Voron Print offers it as Fast for PLA.


**2026-12-10 retune** (supersedes the numbers below): flow cap 9 mm3/s with all speeds above it, accelerations outer 6000 / inner 8000 / infill and solid 10000 / top 4000 / travel 12000, and the start G-code sets Klipper's square_corner_velocity 10 and minimum_cruise_ratio 0.25 for the print (PRINT_START resets both to printer.cfg first). A Klipper planner simulation of the tea light puts it at 4.8 h, from 6.3 h; Z-hop is the next biggest cost (about 1 h with max_z_accel 45).
`..._ABS_FAST.ini`, `..._ASA_FAST.ini` and `..._PETG_FAST.ini` are the same profiles retuned for speed: flow cap 14 mm3/s (the Revo does
about 16; the standard files use 11), walls 120 / 200 mm/s, small perimeters 100 mm/s (PrusaSlicer treats loops under ~41 mm around as small,
SuperSlicer only under 20 mm), accelerations outer 2000 / inner 4000 / infill 6000 / travel 8000 mm/s2, retraction 0.4 mm, Z-hop 0.1 mm.
Sliced estimate for a detailed 83 mm model: 10 h 07 min with the standard file, about 7 h 48 min with the fast one.

**They have not been run on the printer.** The share-to-print app and SimplyPrint use only the standard files. Do not make a fast file the
default until it has passed a motion dry run and a short real print (no layer shifts, no stringing or blobs). To promote one:
`git mv X_FAST.ini X.ini` after saving the old file under another name. PrusaSlicer has no acceleration setting for supports, overhangs,
thin walls or gap fill, so those lines in the profiles do nothing.

## Standard ABS/ASA/PETG speeds and supports, 2026-12-10
A 200% speed run of the old ASA file showed no quality loss and flow peaks of 9-10 mm3/s, so the standard ABS/ASA/PETG files now use a
14 mm3/s cap, walls 150 (outer) / 250 (inner) mm/s and small perimeters 60 mm/s, with only a small acceleration bump (outer wall 1000,
inner 1500, infill/travel/default 4000; was 750/1000/3500). Retraction is unchanged. Bigger accelerations stay in the *_FAST files until
they pass a watched test. Supports (all four materials): 0.25 mm gap under the part (was 0.1) and 0.8 mm beside it (was 75% of a line,
~0.34 mm); the old values fused ASA organic supports to the part. Untested on the printer: if they now sag or come off too easily,
go to 0.2 / 0.6.

## 0.6 mm nozzle (2026-12-14)
`..._0.6mm_<MATERIAL>.ini` (all nine, Fast ones included) are made from the 0.4 mm files by `make_nozzle_profiles.py`:
only the nozzle-dependent settings change. **Edit the 0.4 mm files, then run `python3 make_nozzle_profiles.py`** and commit
both (`--check` tells whether the generated files are out of date).

| Setting | 0.4 mm | 0.6 mm |
| - | - | - |
| `nozzle_diameter` (sent as `NOZZLE=` to `PRINT_START`) | 0.4 | 0.6 |
| `extrusion_width` / `first_layer_` / `solid_infill_` / `top_infill_extrusion_width` | 0.46 / 0.5 / 0.56 / 0.4 | 0.69 / 0.75 / 0.84 / 0.6 (same ratios to the nozzle) |
| `layer_height` / `first_layer_height` | 0.2 / 0.25 | 0.3 / 0.3 (Bambu Lab's 0.6 mm standard) |
| `min_layer_height` / `max_layer_height` | 0.08 / 0.3 | 0.12 / 0.45 |
| `ironing_spacing` | 0.1 | 0.15 |

Unchanged on purpose: speeds, accelerations, retraction, supports and the flow caps (11 / 14 / 9 mm3/s). The cap is what the
hotend melts, not what the nozzle passes, so a 0.6 mm nozzle saves time where the toolhead is not at the cap (fewer layers,
fewer lines, small parts) rather than on long straight lines. Raising the cap needs a flow test with the 0.6 mm nozzle first.

The auto-slicer (Voron Print) slices with the files for the nozzle the printer was told about: `SET_NOZZLE SIZE=0.6` or the
`NOZZLE_0_4` / `NOZZLE_0_6` macro buttons (stored as `nozzle_size`; never set = `variable_default_nozzle`, 0.4). `PRINT_START`
then takes that nozzle's pressure advance and retraction (`variable_nozzle_overrides`, then `SAVE_TUNING`) and its own Z offset
(`tune_0p6_z`: baby-step the first layer after the swap and keep it with `SAVE_TUNING Z_ADJUST=...`). Untested on the printer:
print a first layer and a small part before trusting it.
