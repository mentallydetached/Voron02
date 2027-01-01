# Voron 0.2 printer config

LDO V0S1 kit converted to a 0.2. Klipper on a Raspberry Pi, branch `modern-2026`.

Hardware: SKR Pico, LDO Picobilical, LDO Revo hotend (ATC Semitec 104NT-4-R025H42G), motors LDO-36STH20-1004AHG (extruder),
LDO-35STH52-1504AH (XY), LDO-42STH25-1004CL200ET (Z).

Software, all from KIAUH: Klipper, Moonraker, Fluidd, Crowsnest, G-Code Shell Command, plus
[klipper-led_effect](https://github.com/julianschill/klipper-led_effect). numpy in `~/klippy-env` only for input shaper calibration.

## Rules

- **Material settings belong to the printer**, in `config/materials.cfg`, not in the slicer. One line per material.
- Never write `#` inside a macro, not even in quotes: Klipper cuts the line there and stops at the next start.
- Try a macro change first with `scripts/klipper_sim.py`: it replays g-code through Klipper with this config, offline.
- A change needs a Klipper `RESTART`: only while idle, then check it comes back ready.
- `slicer_profiles/` is read for every job by the home server, so a change there works at once, without a restart.
- `~/printer_data/saved_variables.cfg` is Klipper's own memory (nozzle, filament, tuning). Don't edit it by hand.

## Printing

The easy way is **Voron Print** in Home Assistant (`/voron-print/`): share a model, tap the filament, tap Print. It slices on the home
server with the profiles in this repo (`tools/autoslicer` in the Home Assistant repo).

Any other slicer only needs this start G-code, and `PRINT_END` as end G-code:

```
M104 S0
M140 S0
SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]
PRINT_START BED={first_layer_bed_temperature[initial_extruder]} EXTRUDER={first_layer_temperature[initial_extruder]} MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[initial_extruder]}
SET_PRINT_STATS_INFO CURRENT_LAYER=1
```

(PrusaSlicer names. In OrcaSlicer the temperatures are `[bed_temperature_initial_layer_single]` and `[nozzle_temperature_initial_layer]`.)
For layer progress also set `SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}` as the before-layer-change G-code.

### What PRINT_START does

It homes, heats, soaks, waits for the chamber when the material wants one, sets the Z offset, pressure advance, retraction, filter and
light, and primes. Every parameter is optional:

| Slicer sends | Used |
|---|---|
| a known `MATERIAL` (aliases like PLA+ or PETG-CF too) | that line of `config/materials.cfg`; remembered as the loaded filament |
| no `MATERIAL` | the loaded filament |
| neither is known, but there are temperatures | a guess from them, with a red warning (TPU looks like PLA, nylon and PC like ABS) |
| nothing | `variable_default_material`, with a red warning |

- The slicer's temperatures win over the table.
- The table's retraction only counts with firmware retraction, which our profiles don't use.
- `HEATSOAK_CHAMBER` ends at the target, or once the chamber has settled above `chamber_min`, or after 30 minutes. With a 105 °C bed
  this printer levels off near 42 °C, so ABS and ASA normally start on "settled".
- The carbon filter runs for ABS and ASA, and 10 minutes after them.
- Homing: X and Y stop where StallGuard feels the end of the axis, so each first moves 10 mm away and stands still for 2 s, and both
  are homed twice, the second time from the far corner. Without that, prints landed 2 to 7 mm apart (measured on camera pictures).
  How long the second one takes tells whether the head got to the end: if it was held back on the way, it homes again, and after
  three times the print stops before anything is printed (2026-12-30: a print came out 28 mm off).
- PLA soaks 3 minutes: the bed still rises about 0.03 mm in the minute after its sensor says 60 °C. One minute when the bed is still
  warm from the last print.
- The nozzle heats over the prime line's corner, and the prime line never stands still, so less plastic burns on to the nozzle. With
  TPU it pushes slower. There is no brush: a nozzle with plastic on it has to be wiped by hand (hot), or it drags the first layer off.
- `macros/helpers/slicer_guard.cfg` caps `M204` at the printer's limit, which Klipper itself doesn't.

### Chamber light

100 % while printing (`PRINT_START`), 50 % after it (`PRINT_END`, `CANCEL_PRINT`), off once the plate is cleared (`PLATE_CLEAN`).
Only two things clear the plate: Home Assistant's "Plate cleared" button and one press of the knob (it does nothing during a
print). `PRINT_START` refuses before homing or heating while the plate isn't cleared (`_PLATE_GATE`), whoever starts the print.
Until then nothing homes either (`_HOME_GATE` in `[homing_override]`), and the motors are off after every print (`PRINT_END`,
`CANCEL_PRINT`, a print error), so nothing moves: Fluidd, Home Assistant's Home / Jog / Go to buttons and the screen all refuse.
The plate's state is the saved variable `plate_clean` (False from `PRINT_START` until `PLATE_CLEAN`); after a restart the light comes
back at 50 % while it's False, and Voron Print won't start a print until it's True. Levels are `light_intensity_*` in
`config/variables.cfg`. The idle timeout leaves the light alone. There is no fade on purpose: Klipper updates the pin too rarely
for a smooth one.

### Where it parks

`PRINT_END` and `CANCEL_PRINT` park with `_PARK_VIEW`: the toolhead front right (`park_view_xy`) and the bed 10 mm below the top of the
print (`park_view_lift_z`, rounded up to a whole mm, never closer than where the print ended). The camera is at the back at about
nozzle height: parked at the back the toolhead covers the plate, at the front it is behind anything on the plate. The idle timeout
doesn't move a toolhead parked there. `PARK` (back middle) is still used by filament changes.

### Pause and resume

`PAUSE` parks there too, so a hot nozzle never waits on the part. The nozzle drops to 150 °C after 10 minutes and goes off after an
hour; bed and motors stay on, so the part holds and nothing is lost, until the bed goes off after 8 hours. `RESUME` heats back up to
the print's own temperatures, pulls the filament back a little more so that less drips on the part, returns above the spot, goes down
and carries on.

## Filament and nozzle

- `LOAD_FILAMENT MATERIAL=PETG` heats, loads and remembers; `SET_LOADED_MATERIAL MATERIAL=PETG` only remembers. Home Assistant shows
  and sets the same value.
- The extruder doesn't turn below 170 °C (`min_extrude_temp`). TPU is loaded and pushed slowly: it buckles otherwise.
- After a nozzle swap press `NOZZLE_04` or `NOZZLE_06`, for a Revo High Flow one `NOZZLE_HF06` (or `SET_NOZZLE SIZE=0.5`, `FLOW=HF`). The next print from Voron Print measures the first layer
  height with the camera and keeps it; with another slicer, check the first layer.
- `SAVE_TUNING MATERIAL=PLA PA=0.034` keeps a pressure advance for this nozzle and material (`RETRACT_LENGTH=` too); Voron Print's
  Corner test does the same with one tap.
  `SAVE_TUNING Z_ADJUST=-0.05`, or `Z_TUNE_SAVE` after baby-stepping, keeps a first-layer correction for the nozzle.
- Bed screws: `BED_LEVEL_START` goes from screw to screw for a Post-it under the cold nozzle. It keeps the saved height.
- What wins: `SAVE_TUNING`, then `nozzle_overrides`, then the base line in `config/materials.cfg` (for 0.4 mm).
- Not tuned on this printer yet: TPU, ASA (copied from ABS), and PLA and ABS on the 0.6 mm nozzle (same numbers as 0.4).

## Optional

- **Input shaper retune and loose-screw warning** (off): needs the accelerometer wired and `config/hardware/adxl.cfg` included in
  `printer.cfg`; enabling it without the hardware stops Klipper. Tighten everything, press `RESONANCE_BASELINE` once, and set
  `variable_resonance_check_every_n_prints` to 1: every print then retunes and warns when the resonance moved over 8 %. Back to 0 before
  removing the sensor.
- **Bed probe**: with `[bed_mesh]` configured, `PRINT_START` meshes the printed area by itself.
- **Filament runout sensor**: template in `config/hardware/runout_sensor.cfg`.

## On the Pi, not in this repo

- `/etc/systemd/system/wifi-powersave-off.service` runs `iwconfig wlan0 power off` at boot. Without it Home Assistant keeps losing the
  printer. Re-create it after reinstalling the OS.
- The camera stream is Spyglass (`spyglass.conf`, port 8080); the web interface keeps its own webcam list.
  `scripts/spyglass-exposure.patch` (applied in `~/spyglass` with `git apply`, then `sudo systemctl restart spyglass`) adds `?action=snapshot&exposure=0.25`:
  one picture with that much of the usual exposure, to measure first layer lines in white plastic. It comes straight from the sensor (six
  frames averaged, 0.8 MB): the stream's own pictures are 80 kB each and have lost all fine detail.
