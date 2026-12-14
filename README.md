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
| numpy in Klipper's own virtualenv (only for the optional input shaper retune, same requirement as `SHAPER_CALIBRATE`) | `~/klippy-env/bin/pip install -v numpy` |

## One-click printing from a phone

The goal: slice in a cloud slicer, press print, and never edit firmware or open a desktop slicer.
That works because the printer config, not the slicer profile, decides everything material specific.

### Share-to-print (the easiest way)
The home server slices for the printer. On the phone, share a model file (STL, 3MF incl. MakerWorld /
Printables projects, OBJ, STEP, AMF, PLY or ZIP) to the **Voron Print** app (Home Assistant, `/voron-print/`,
installed once from Chrome with "Add to Home screen"), check the filament (preselected: the one the
printer says is loaded) and tap **Print**. The server's auto-slicer then:

- keeps the designer's orientation (STEP files: largest flat face down) and turns the model for the
  smallest footprint;
- if it is too big for the usable 118 x 112 x 118 mm: places it diagonally, else splits separate bodies,
  else **cuts** it into the fewest even pieces with 2.1 mm holes for 1.75 mm filament pegs;
- packs the parts onto plates, decides supports (organic) unless you pick On/Off, and uses 0.12 mm
  layers for small uncut models (all parts within 60 mm), else 0.20 mm;
- slices with PrusaSlicer and **this repo's**
  `slicer_profiles/Voron02_Ellis_Decorative_11mm3_0.4mm_<MATERIAL>.ini` (fetched from the printer, so a
  profile fix here applies to the next print);
- uploads to `gcodes/autoslice/<date>-<model>/`, starts plate 1 if the printer is idle, and sends a
  phone notification when a plate is done, with a button that starts the next one.

Its `PRINT_START` carries `MATERIAL=`, so everything below (temperatures, filter, loaded filament)
applies. The service lives in the Home Assistant config repo (`tools/autoslicer`,
`custom_components/voron_print`). Limits: single colour (Bambu painting and modifiers are ignored);
cuts are geometric, not artistic; the bed must be clear when you tap Print.

### 1. One-time slicer setup
Put this in the machine **start G-code** of the Voron 0.2 profile in whichever cloud slicer you use.
Everything on the `PRINT_START` line is optional, see "What PRINT_START does" below.

SuperSlicer (this exact line is from the Voron docs):
```
M104 S0
M140 S0
PRINT_START BED=[first_layer_bed_temperature] EXTRUDER={first_layer_temperature[initial_extruder]+extruder_temperature_offset[initial_extruder]} MATERIAL={filament_type}
```
The ready-made profile in `slicer_profiles/` uses the indexed form `MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[initial_extruder]}`,
which is the safe spelling for these slicers. `NOZZLE=` is optional, see "Swapping nozzles" below.
OrcaSlicer (the temperature placeholders are from its documentation):
```
M104 S0
M140 S0
PRINT_START BED=[bed_temperature_initial_layer_single] EXTRUDER=[nozzle_temperature_initial_layer]
```
(With `NOZZLE={nozzle_diameter[initial_extruder]}` added if you want the slicer to report the nozzle, same caveat as `MATERIAL`.)
To pass the filament type as well, Orca's documentation says `filament_type` is a per-filament list that needs an index,
so append `MATERIAL={filament_type[initial_extruder]}` to that line. I have not run that line in a real slicer. If the
slicer complains about it, delete the `MATERIAL=` part: without it `PRINT_START` infers the material from the temperatures.
The material only reaches the printer if the filament profile in the slicer has the right filament type set (a "Generic PETG" profile
has to say PETG). If the type is wrong or empty, `PRINT_START` falls back to the temperatures and says so in the console.

For layer progress in Fluidd and Home Assistant, PrusaSlicer-based slicers can also report layers: add `SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]` before `PRINT_START` and `SET_PRINT_STATS_INFO CURRENT_LAYER=1` after it, and `SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}` as the before-layer-change G-code (the profiles in `slicer_profiles/` do).

End G-code: `PRINT_END`

Where to put it:
- **SimplyPrint**: the machine start G-code in your printer profile, or its reusable start G-code macros.
  Its cloud slicer runs in a phone browser and, according to its help pages, runs real PrusaSlicer, OrcaSlicer and
  BambuStudio engines. Its start/end macros accept slicer placeholders from your profile, and the Variables menu in
  the macro editor lists the names. The pages I could read do not say whether the filament type is one of them, so
  look for it in that menu. If it is missing, leave `MATERIAL=` out and the temperature guess does the job.
- **Printables EasyPrint**: it can send jobs to Klipper (Moonraker) printers, but press coverage describes it as
  experimental and limited to printers on your local network, and I could not find how it picks a profile for a
  non-Prusa machine. For printing from anywhere, use SimplyPrint.

The one-time pairing steps (SimplyPrint account, Mobileraker companion install) are not something the config can do
for you. `moonraker.conf` already has the `[simplyprint]` and `[update_manager mobileraker]` sections.

### 2. What PRINT_START does
`PRINT_START BED=<temp> EXTRUDER=<temp> MATERIAL=<name>`

| Slicer sends | Result |
| - | - |
| MATERIAL known (or an alias such as PET, PLA+, PETG-CF) | that profile from `config/materials.cfg`, and the printer remembers it as the loaded filament |
| MATERIAL missing, a loaded filament is known | the loaded filament's profile (see "The loaded filament" below) |
| MATERIAL unknown, or missing with no loaded filament, temperatures sent | material guessed from the bed temperature (or nozzle temperature if no bed temperature), with a red warning in the console |
| nothing at all | your default material (PETG, set by `variable_default_material` in `config/materials.cfg`) and a red warning |

The slicer's temperatures always win over the table. The table only supplies pressure advance, retraction,
soak, chamber wait, filter speed and a per-material Z offset, plus temperatures when the slicer sent none.

Retraction has one catch. The table's retraction values configure Klipper's **firmware retraction** (`G10`/`G11`), so they
only matter if the slicer profile has "use firmware retraction" switched on. The Ellis profile does its own retraction in
the slicer (`use_firmware_retraction = 0`, 0.5 mm at 30 mm/s), and then the table's retraction numbers do nothing and the
slicer's filament preset decides. Pressure advance is different: the printer sets it, and the Ellis profile leaves its
`SET_PRESSURE_ADVANCE` lines commented out, so there is no conflict. If you ever uncomment those lines in a filament preset,
the slicer's value wins over the table, because it runs after `PRINT_START`.

It always re-homes (`force_homing_in_start_print`), starts the bed heating immediately, soaks, waits for the chamber if the
material wants one (see below), then sets the Z offset (absolute, so it cannot build up between prints), the material settings,
and does the prime line. The older `BED_TEMP` / `EXTRUDER_TEMP` names and `START_PRINT` / `END_PRINT` still work.

**Chamber wait.** `HEATSOAK_CHAMBER` samples the chamber sensor every 30 s and ends at the first of: the chamber reached its
target (`chamber` in `materials.cfg`); it is at least `chamber_min`, has been waiting 6 minutes, and is rising by less than
0.1 C/min over the last 10 minutes ("settled"); or `print_default_chamber_max_heating_time` (30 min) ran out. The console says
which one ended it. With a 105 C bed this machine plateaus around 42 C, so ABS/ASA (target 45, floor 38) normally start on
"settled". Tune `chamber_min` per material; `HEATSOAK_CHAMBER TEMP= MIN= MINTIME= SETTLE= MAXTIME=` can also be run by hand.

**The loaded filament.** The printer remembers which filament is in it (`loaded_material` in
`~/printer_data/saved_variables.cfg`). `LOAD_FILAMENT MATERIAL=PETG` heats to that material's temperature from the table,
loads, and remembers it; `SET_LOADED_MATERIAL MATERIAL=PETG` only remembers it (the filament is already in); and every
print whose `PRINT_START` names a material updates it. Home Assistant's filament picker reads and sets the same value.

**The carbon filter decides itself.** `variable_filter_enabled: True` in `config/variables.cfg` (it was False, so every
filter command did nothing). `PRINT_START` runs the filter at the material's `filter` speed (0.8 for ABS and ASA) and switches
it off for the others (the soak may have used it to spread heat). `PRINT_END` keeps it at full speed for 10 minutes only after
a print that used it (`PRINT_END FILTER_TIME=20` changes the minutes), and a new print cancels that countdown so it cannot
switch the filter off mid-print. Before this, the countdown was 10 seconds: `UPDATE_DELAYED_GCODE` counts seconds.

### 3. Adding or tuning a material
Edit one line in `config/materials.cfg`. Nothing else changes. PLA and ABS use the pressure advance and retraction values
from your old `print_start.cfg`. They date from when the repo had a 0.6 mm nozzle, so check them for the 0.4 mm nozzle you have now.
PETG matches what the Pi did before: pressure advance 0.025 from `extruder.cfg` and the `[firmware_retraction]` defaults.
ASA copies ABS, and TPU is a generic starting point that has not been tuned on this machine.
Run the pressure advance calibration once per new material and write the result into its line.

Known limits of guessing the material from temperatures: TPU looks like PLA, and polycarbonate or nylon look like ABS.
If you print those, send `MATERIAL=` from the slicer and add a profile.

### 4. Swapping nozzles
Pressure advance and retraction depend on the nozzle, so the printer has to know which one is fitted. Nothing needs editing:

- **Tell it from your phone**: press **NOZZLE_0_4**, **NOZZLE_0_6** or **NOZZLE_0_8** in the macro list, or run
  `SET_NOZZLE SIZE=0.5` for any other size. It is remembered across restarts.
- **Or let the slicer say**: a `NOZZLE=0.6` in the `PRINT_START` line wins for that print. If it disagrees with the nozzle you
  told the printer, you get a red message and the slicer's value is used (the file was sliced for that nozzle).
- **Keep what you tune**: after a pressure advance test on the new nozzle run `SAVE_TUNING MATERIAL=PLA PA=0.034`
  (`RETRACT_LENGTH=` works too). It is stored with the nozzle and the material, so swapping nozzles swaps the tuning by itself.
  `SAVE_TUNING Z_ADJUST=-0.05` keeps a first layer correction for the nozzle (nozzles are rarely exactly the same length).
- **Or write starting values** for a size in `variable_nozzle_overrides` in `config/materials.cfg` (partial profiles are fine).

Precedence, highest first: `SAVE_TUNING` values, `nozzle_overrides`, the base profile in `config/materials.cfg`.
The base profiles are for `variable_default_nozzle` (0.4). A nozzle with no pressure advance of its own gets a red message
and the base numbers, so a swap can never print with nothing. PLA and ABS were tuned about three years ago on a nozzle
nobody remembers, so `nozzle_overrides` gives the 0.6 the same numbers as the 0.4 for those two until you retune; PETG, ASA
and TPU on a 0.6 still show the red notice. After a swap, check the first layer; the Z offset is
the one thing a nozzle swap changes that software cannot know.
Everything is stored in `~/printer_data/saved_variables.cfg`, which Klipper writes itself, so do not edit it by hand.

## Slicer-agnostic printing: what the printer guarantees, and what the profile has to provide
Most of what makes a print good and fast is decided in the slicer profile, not in the printer config: layer height, line
widths, the volumetric flow limit (11 mm3/s in the Ellis profile, which is what really caps speed), speeds per feature and
the acceleration per feature that the slicer sends with `M204`. Nothing in `PRINT_START` can recreate that, because by then
the G-code is already written. So the quality comes from one good profile, set up once in the cloud slicer, and the printer
config makes sure no profile can do harm and that the per-material details never need the slicer:

| The printer config handles | Where |
| - | - |
| Pressure advance, per material and per nozzle | `config/materials.cfg`, `SAVE_TUNING` |
| Temperatures, soak, chamber wait, filter, Z offset | `config/materials.cfg`, `PRINT_START` |
| Acceleration when the slicer sends none | `variable_default_print_accel` (3500, the Ellis default) |
| A slicer asking for more acceleration than `max_accel` | `macros/helpers/slicer_guard.cfg`: Klipper's own `M204` does not enforce `max_accel`, this does |
| Feedrate above `max_velocity` | Klipper already clamps it for moves of the toolhead (not for extrusion-only moves such as retractions) |
| Input shaper drift from loose screws | the retune section below |

What stays in the slicer profile: layer height, widths, speeds, accelerations, volumetric flow, fan, seam, supports, and
retraction (unless you switch on firmware retraction). A ready-made profile for the Voron 0.2 with a 0.4 mm nozzle
(Ellis "Decorative Standard 11 mm3/s", start G-code already sending the parameters) is in `slicer_profiles/`.

## Input shaper retune on every print, with a loose-screw warning (optional)
A Voron's screws work loose, and every bit of slack moves the resonance a little. With an accelerometer fitted,
`PRINT_START` can run two quick `SHAPER_CALIBRATE` sweeps (about 40 s per axis, done while the bed heats) and print with the
freshly tuned input shaper. The drift is hidden from the print, but not from you:

- Every sweep is also compared with a **baseline** recorded while the machine was tight. The baseline never changes by
  itself, no matter how many prints run. It changes only when you press **RESONANCE_BASELINE** in the Mainsail macro
  list (after tightening the screws, or after a deliberate change such as new toolhead parts or a belt swap). The previous
  baseline is kept as `baseline.prev.json`.
- If the shaper frequency moved more than `variable_resonance_warn_shift_pct` (default 8%) since the baseline, you get
  a red message in the console and an `M117` notice. The script adds more detail in the console: peak moved, louder,
  or a new resonance. Those extra lines are console only.
- Safety net: a retune more than `variable_resonance_retune_window_pct` (default 20%) away from the baseline shaper
  is treated as a bad measurement and the baseline shaper is used for that print.
- Your tuned values in `config/software/input_shaper.cfg` are the reference until the first baseline exists, and stay the
  shaper whenever Klipper has just restarted.

To turn it on:
1. Wire up the accelerometer and uncomment `[include config/hardware/adxl.cfg]` in `printer.cfg`. It is off by default
   because enabling it without the hardware attached stops Klipper from starting. Make sure numpy is installed in
   Klipper's virtualenv (see the table above), as for any `SHAPER_CALIBRATE`.
2. Tighten everything, then press **RESONANCE_BASELINE** once. Press it again whenever you have tightened or changed something.
3. That is all. `variable_resonance_check_every_n_prints` in `config/variables.cfg` is already 1 (every print) and does
   nothing while no accelerometer is configured. `RESONANCE_CHECK` runs the same thing by hand when the printer is idle.
   Set `variable_resonance_apply_retune: False` to only measure and warn.

Things to know:
- If the accelerometer is ever unplugged, set the every-N variable to 0, otherwise `PRINT_START` stops with an error.
- `SHAPER_CALIBRATE` always leaves the new values "pending SAVE_CONFIG". Nothing is written to your files unless you run
  `SAVE_CONFIG` yourself. Because the shaper values live in an included file, Klipper then refuses any `SAVE_CONFIG`
  with "conflicts with included value" until it is restarted. If that happens, run `RESTART` and repeat the save.
  A restart also puts the shaper back to the values in `input_shaper.cfg`.
- The reference shaper (baseline) is stored in `~/printer_data/saved_variables.cfg`, and the spectrum baseline in
  `~/printer_data/config/adxl_results/baseline.json`. Results of every run are appended to `adxl_results/history.csv`.
- The analysis script needs only Python 3. The thresholds above and in `config/variables.cfg` were tested on simulated
  data only, so expect to adjust them after a few real runs.

## Camera
The Pi camera is already set up and nothing in these configs depends on how it is streamed. `spyglass.conf` holds the
stream settings (port 8080, `/?action=stream` and `/?action=snapshot`). The service that runs them (Spyglass, directly or
through Crowsnest) is installed on the Pi, not in this repo. Moonraker's SimplyPrint module tries to detect the webcam from the web UI's webcam list; if it picks
the wrong one, set `webcam_name` in `[simplyprint]`. The webcam is not defined in `moonraker.conf` because the web UI keeps
its own list.

## Wi-Fi power saving (set up on the Pi, not in this repo)
The Pi's Wi-Fi radio power saving dropped the connection now and then: Home Assistant's Moonraker
integration reconnected over and over and `voron.local` stopped resolving (2026-12-14; prints were not
affected, Klipper prints from the Pi's own storage). Power saving is now off at every boot by
`/etc/systemd/system/wifi-powersave-off.service` (a oneshot running `/sbin/iwconfig wlan0 power off`, after
`wlan0` appears). Check with `iwconfig wlan0` (`Power Management:off`). After the change, 356 of 360 checks
every 5 s answered over 30 minutes. To undo: `sudo systemctl disable --now wifi-powersave-off.service`, delete
the unit file, `sudo iwconfig wlan0 power on`. Re-create it after reinstalling the Pi's OS.

## Optional hardware
- **Bed probe**: with a probe and `[bed_mesh]` configured, `PRINT_START` automatically runs
  `BED_MESH_CALIBRATE ADAPTIVE=1 ADAPTIVE_MARGIN=5`. Put the probe config in `config/hardware/probe.cfg` and enable its include in
  `printer.cfg`. Sensorless homing cannot do this job: it only detects that an axis stalled, it does not measure height.
- **Filament runout sensor**: template in `config/hardware/runout_sensor.cfg` for the FS port of the Picobilical frame board.
  Fit a switch, enable the include, and test the polarity as described in that file.
