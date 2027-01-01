# Slicer profiles

PrusaSlicer 2.9 profiles, one per nozzle and material, based on the Ellis "Decorative Standard" profile. Voron Print (the home
server) fetches them from the printer for every job, so a change here works for the next print. They also load in PrusaSlicer and
SimplyPrint's PrusaSlicer engine.

**Edit the 0.4 mm files, then run `python3 make_nozzle_profiles.py` on the Pi and commit both.** The 0.6 mm and High Flow (0.4HF, 0.6HF, 0.8HF) files are generated;
`--check` says whether they are out of date. Only nozzle-dependent settings differ: widths, layer heights, ironing spacing, the number of walls, and the High Flow
ones' flow caps (`NOZZLE_FLOW`): PLA 13.5, 18.6 and 23.7 mm³/s. TPU keeps its 3: there the extruder is the limit.

| 0.4 mm files | PLA | ABS, ASA, PETG | TPU | Fast (PLA, ABS, ASA, PETG) |
|---|---|---|---|---|
| Flow cap, mm³/s | 11 | 14 | 3 | 9 (PLA 11) |
| Outer / inner wall, mm/s | 80 / 150 | 150 / 250 | 80 / 150 | 200 / 300 |
| Outer / inner wall acceleration | 750 / 1000 | 1000 / 1500 | 750 / 1000 | 6000 / 8000 |
| Bridges, mm/s | 50 | 50 | 50 | 80 |
| Overhangs, worst to mildest, mm/s | 10 / 30 / 50 | 10 / 30 / 50 | 10 / 30 / 50 | 20 / 40 / 60 |
| Support gap beside the part, mm | 0.35 | 0.8 | 75 % of a line | as the material |

- **Voron Print prints faster than the table where nobody sees it** (inner walls, infill, travel, small loops inside a wall) and draws the
  bottom edge in a little where that is safe, without changing these files.
- **Overhang and bridge speeds are Bambu Studio's.** They cost almost no time, because few lines are overhangs.
- **The gap below a part is decided by the auto-slicer**: one layer for PLA, at least 0.2 mm for the others. The number in these files only
  counts in other slicers. Tree supports always leave whole layers, so 0.25 mm with 0.12 mm layers really became 0.36 mm or more.
- ABS, ASA and PETG keep 0.8 mm beside the part: at 0.34 mm ASA supports fused.
- Pressure advance comes from the printer. Leave the `SET_PRESSURE_ADVANCE` lines commented out.
- Retraction is the slicer's: 0.5 mm, 0.2 mm Z-hop (Fast: 0.4 and 0.08).
- The flow cap is what the hotend melts, so a bigger nozzle doesn't raise it without a flow test.
- Percentages and SuperSlicer-only values (`monotonicgapfill`, `cost` seams) break PrusaSlicer: use mm and its own names.
- Not tuned on this printer: the flow of PLA, PETG, ASA and TPU, and all Fast, 0.6 mm and High Flow files except as starting points.
- `0.4HF`, `0.6HF`, `0.8HF`: E3D's Revo High Flow nozzles. Flow limits by E3D's own numbers, not tried on this printer yet.
