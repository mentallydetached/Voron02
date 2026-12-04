# Voron 0.2 Hardware
Voron 0.2 configs 
LDO Kit V0S1, converted to 0.2

Might differ for other kits or sourced parts.

#### Hardware:
 - SKR Pico
 - LDO Picobilical
 - LDO Revo Hotend (ATC Semitec 104NT-4-R025H42G Thermistor)
 - (Extruder) LDO-36STH20-1004AHG(VRN) RevB
 - (XY) LDO-35STH52-1504AH(VRN) RevB
 - (Z) LDO-42STH25-1004CL200ET(VRN) RevD

## Installation
Requires the following to be installed (Path to install from KIAUH specified):
| Software | Where to find |
| - | - |
| Klipper | KIAUH: 1 -> 1 |
| Moonraker | KIAUH: 1 -> 2 |
| Fluidd | KIAUH: 1 -> 4 |
| Crowsnest | KIAUH: 1 -> 10 |
| G-Code Shell Command | KIAUH: 4 -> 8 |
| julianschill/klipper-led_effect | https://github.com/julianschill/klipper-led_effect |
| numpy (only for the optional loose-screw check) | `sudo apt install python3-numpy` |

## One-click printing from a phone

The goal: slice in a cloud slicer, press print, and never edit firmware or open a desktop slicer.
That works because the printer config, not the slicer profile, decides everything material specific.

### 1. One-time slicer setup
Put this in the machine **start G-code** of the Voron 0.2 profile in whichever cloud slicer you use.
Everything on the `PRINT_START` line is optional, see "What PRINT_START does" below.

SuperSlicer (this exact line is from the Voron docs):
```
M104 S0
M140 S0
PRINT_START BED=[first_layer_bed_temperature] EXTRUDER={first_layer_temperature[initial_extruder]+extruder_temperature_offset[initial_extruder]} MATERIAL={filament_type}
```
OrcaSlicer (the two temperature placeholders are from its documentation):
```
M104 S0
M140 S0
PRINT_START BED=[bed_temperature_initial_layer_single] EXTRUDER=[nozzle_temperature_initial_layer]
```
Leave `MATERIAL=` out of the Orca line unless you have checked that your slicer fills it in; without it,
`PRINT_START` infers the material from the temperatures. Add `MATERIAL=<your slicer's filament type placeholder>`
for exact results.

End G-code: `PRINT_END`

Where to put it:
- **SimplyPrint**: the machine start G-code in your printer profile, or its reusable start G-code macros.
  The SimplyPrint cloud slicer runs in a phone browser. Use its Variables menu for the exact placeholder names.
- **Printables EasyPrint**: it can send jobs to Klipper (Moonraker) printers, but press coverage describes it as
  experimental and limited to printers on your local network, and I could not find how it picks a profile for a
  non-Prusa machine. For printing from anywhere, use SimplyPrint.

The one-time pairing steps (SimplyPrint account, Mobileraker companion install) are not something the config can do
for you. `moonraker.conf` already has the `[simplyprint]` and `[update_manager mobileraker]` sections.

### 2. What PRINT_START does
`PRINT_START BED=<temp> EXTRUDER=<temp> MATERIAL=<name>`

| Slicer sends | Result |
| - | - |
| MATERIAL known (or an alias such as PET, PLA+, PETG-CF) | that profile from `config/materials.cfg` |
| MATERIAL missing or unknown, temperatures sent | material guessed from the bed temperature (or nozzle temperature if no bed temperature), with a red warning in the console |
| nothing at all | PLA settings and a red warning. It never defaults to ABS temperatures |

The slicer's temperatures always win over the table. The table only supplies pressure advance, retraction,
soak, chamber wait, filter speed and a per-material Z offset, plus temperatures when the slicer sent none.

It always re-homes (`force_homing_in_start_print`), starts the bed heating immediately, soaks, waits for the chamber if the
material wants one, then sets the Z offset (absolute, so it cannot build up between prints), the material settings,
and does the prime line. The older `BED_TEMP` / `EXTRUDER_TEMP` names and `START_PRINT` / `END_PRINT` still work.

### 3. Adding or tuning a material
Edit one line in `config/materials.cfg`. Nothing else changes. PLA and ABS are your tuned values, PETG uses your old
commented-out PET numbers, ASA copies ABS, and TPU is a generic starting point that has not been tuned on this machine.
Run the pressure advance calibration once per new material and write the result into its line.

Known limits of guessing the material from temperatures: TPU looks like PLA, and polycarbonate or nylon look like ABS.
If you print those, send `MATERIAL=` from the slicer and add a profile.

## Loose-screw warning (optional)
A Voron's screws work loose. `RESONANCE_CHECK` runs two quick accelerometer sweeps (about 40 s per axis) and compares them with a
baseline recorded while the machine was tight. It warns in the console when the main resonance moves, gets louder, or a
new one appears. It only warns. It deliberately does not retune the input shaper, because retuning a loose machine would
hide the problem instead of fixing it. Your tuned shaper values in `config/software/input_shaper.cfg` stay as they are.

To turn it on:
1. Wire up the accelerometer and uncomment `[include config/hardware/adxl.cfg]` in `printer.cfg`. It is off by default
   because enabling it without the hardware attached stops Klipper from starting.
2. Tighten everything, then run `RESONANCE_BASELINE` once. Run it again after any deliberate change (new toolhead parts, belt swap).
3. Run `RESONANCE_CHECK` whenever you like, or set `variable_resonance_check_every_n_prints` in `config/variables.cfg`
   (1 = every print). The sweep runs while the bed heats up, so it costs little extra time.

If the accelerometer is ever unplugged, set that variable back to 0 or `PRINT_START` will stop with an error.
Tolerances are in `config/variables.cfg`. The defaults (3 Hz shift, +50% amplitude) were tested on simulated data only,
so expect to adjust them after a few real runs. Results are kept in `adxl_results/baseline.json` and `adxl_results/history.csv`.

## Camera
`spyglass.conf` streams the Pi camera on port 8080 (`/?action=stream`, `/?action=snapshot`). Add it once in the
Mainsail or Fluidd webcam settings. Moonraker's SimplyPrint module tries to detect a webcam automatically, and
`webcam_name` in `[simplyprint]` selects one explicitly. It is not wired into `moonraker.conf` because the web UI keeps
its own webcam list and I could not confirm the config-file webcam syntax in the Moonraker docs.

## Optional hardware
- **Bed probe**: with a probe and `[bed_mesh]` configured, `PRINT_START` automatically runs
  `BED_MESH_CALIBRATE ADAPTIVE=1 ADAPTIVE_MARGIN=5`. Put the probe config in `config/hardware/probe.cfg` and enable its include in
  `printer.cfg`. Sensorless homing cannot do this job: it only detects that an axis stalled, it does not measure height.
- **Filament runout sensor**: template in `config/hardware/runout_sensor.cfg` for the FS port of the Picobilical frame board.
  Fit a switch, enable the include, and test the polarity as described in that file.
