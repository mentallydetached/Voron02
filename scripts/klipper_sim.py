#!/usr/bin/env python3
"""Replays g-code through Klipper itself, offline, with this config: nothing goes to the printer, so it is safe during a
print. Run it before loading a macro change: it finds what a template check can't (a move out of range, a command that
fails halfway, where the head really goes).

    ~/klippy-env/bin/python scripts/klipper_sim.py FILE.gcode           print it, start to finish
    ~/klippy-env/bin/python scripts/klipper_sim.py --moves STEPS.txt     run commands one by one and show every move
In STEPS.txt a line is a command, or: @print FILE (waits until it ends or pauses), @run SECTION (a delayed_gcode's or
idle_timeout's commands now), @wait. Heaters are at their target at once and every wait passes at once. The first run
copies ~/klipper to ~/klipper-sim and builds the printer board's command list there (3 minutes); delete it freely.
"""
import os, re, shutil, subprocess, sys, logging, pathlib, traceback

HOME = pathlib.Path.home()
SIM, CONF = HOME / "klipper-sim", pathlib.Path(__file__).resolve().parents[1]
DICT, SCREEN = SIM / "rp2040.dict", HOME / "display-fw/latest.dict"

if not DICT.exists():
    shutil.copytree(HOME / "klipper", SIM / "klipper", ignore=shutil.ignore_patterns("out", ".git"), dirs_exist_ok=True)
    (SIM / "klipper/.config").write_text("CONFIG_LOW_LEVEL_OPTIONS=y\nCONFIG_MACH_RPXXXX=y\n")
    for target in ("olddefconfig", "all"):
        subprocess.run(["nice", "make", "-j3", target], cwd=SIM / "klipper", check=True, stdout=subprocess.DEVNULL)
    shutil.copy(SIM / "klipper/out/klipper.dict", DICT)

# A copy of the config, with its files and saved values in the copy too
shutil.rmtree(SIM / "config", ignore_errors=True)
shutil.copytree(CONF, SIM / "config", symlinks=True, ignore=shutil.ignore_patterns(".git"))
(SIM / "gcodes").mkdir(exist_ok=True)
shutil.copy(HOME / "printer_data/saved_variables.cfg", SIM / "saved_variables.cfg")
for f in (f for f in (SIM / "config").rglob("*.cfg") if f.is_file()):
    s = f.read_text()
    t = s.replace("~/printer_data/saved_variables.cfg", str(SIM / "saved_variables.cfg")).replace("~/printer_data/gcodes", str(SIM / "gcodes"))
    if t != s:
        f.write_text(t)

for name in ("out", "out-umb", "out-display"):  # what the boards would be sent
    if not (SIM / name).is_symlink():
        (SIM / name).symlink_to(os.devnull)

args = [a for a in sys.argv[1:] if a != "--moves"]
show = ["--moves" in sys.argv]
source = pathlib.Path(args[0]).resolve()
steps = source.read_text().splitlines() if show[0] else [f"@print {source}"]

sys.path.insert(0, str(SIM / "klipper/klippy"))
os.chdir(SIM / "klipper")
import klippy, reactor, toolhead  # noqa: E402
logging.basicConfig(filename=str(SIM / "klippy.log"), filemode="w", level=logging.INFO)
main = reactor.Reactor()
printer = klippy.Printer(main, None, {
    "config_file": str(SIM / "config/printer.cfg"), "apiserver": None, "start_reason": "startup", "gcode_fd": os.pipe()[0],
    "debuginput": None, "debugoutput": str(SIM / "out"), "log_file": None, "software_version": "sim", "cpu_info": "",
    "klipper_path": str(SIM / "klipper"), "dictionary": str(DICT), "dictionary_umb": str(DICT), "dictionary_display": str(SCREEN)})
from extras import heaters  # noqa: E402
heaters.Heater.get_status = lambda self, now: {"temperature": self.target_temp, "target": self.target_temp, "power": 0.0}
heaters.Heater.get_temp = lambda self, now: (self.target_temp, self.target_temp)
heaters.Heater.check_busy = lambda self, now: False

real_move, high, errors = toolhead.ToolHead.move, [0.0, 0.0, 0.0], []


def move(self, to, speed):
    if show[0]:
        print("   X%.2f Y%.2f Z%.2f E%+.2f  %d mm/s" % (to[0], to[1], to[2], to[3] - self.commanded_pos[3], speed))
    real_move(self, to, speed)
    high[:] = [max(a, b) for a, b in zip(high, to)]


toolhead.ToolHead.move = move


def heard(text):
    if text.startswith("!!"):
        errors.append(text)
    if show[0] or text.startswith("!!"):
        print("  >", text)


def go(_):
    try:
        gcode, card, stats, paused = (printer.lookup_object(n) for n in ("gcode", "virtual_sdcard", "print_stats", "pause_resume"))
        gcode.register_output_handler(heard)

        def state():
            now = main.monotonic()
            return "%s%s, nozzle %.0f, bed %.0f, homed %s, position %s" % (
                stats.get_status(now)["state"], " (paused)" if paused.is_paused else "",
                printer.lookup_object("extruder").get_status(now)["target"], printer.lookup_object("heater_bed").get_status(now)["target"],
                printer.lookup_object("toolhead").get_status(now)["homed_axes"] or "no",
                [round(x, 2) for x in printer.lookup_object("toolhead").get_position()[:3]])

        def settle():
            while card.is_active():
                main.pause(main.monotonic() + 0.01)
            main.pause(main.monotonic() + 0.3)

        for line in filter(None, (s.strip() for s in steps)):
            print("==", line)
            word, _, rest = line.partition(" ")
            try:
                if word == "@print":
                    shutil.copy(source.parent / rest, SIM / "gcodes/sim.gcode")
                    gcode.run_script("SAVE_VARIABLE VARIABLE=plate_clean VALUE=True\nSDCARD_PRINT_FILE FILENAME=sim.gcode")
                    settle()
                elif word == "@run":
                    o = printer.lookup_object(rest)
                    gcode.run_script((getattr(o, "timer_gcode", None) or o.idle_gcode).render())
                elif word == "@wait":
                    settle()
                else:
                    gcode.run_script(line)
            except Exception as e:
                print("  ERROR", e)
            print("  ", state())
        print("furthest X%.1f Y%.1f Z%.1f," % tuple(high), "%d errors" % len(errors))
    except Exception:
        traceback.print_exc()
    sys.stdout.flush()
    os._exit(1 if errors else 0)


def watch(now):
    text, state = printer.get_state_message()
    if state in ("error", "shutdown"):
        print("Klipper would not start:" if state == "error" else "Klipper shut down:", text)
        sys.stdout.flush()
        os._exit(2)
    return now + 1.0


main.register_timer(watch, main.monotonic() + 1.0)
printer.register_event_handler("klippy:ready", lambda: main.register_callback(go))
printer.run()
