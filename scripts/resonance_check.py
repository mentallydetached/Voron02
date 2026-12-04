#!/usr/bin/env python3
"""Resonance drift check for a Klipper printer (loose screws, slack belts).

Run it right after the RESONANCE_CHECK macro's two SHAPER_CALIBRATE sweeps. Klipper leaves a
spectrum for each axis in /tmp/calibration_data_<axis>_<name>.csv. This script compares those
spectra with a baseline that was recorded while the machine was known to be tight and prints a
plain-language warning when the main resonance has moved, got louder, or a new one appeared.

It only reads those CSV files and writes small result files. It never talks to the printer and
never changes the input shaper (the macro does that), and it needs nothing but Python 3.

The baseline never changes by itself. It is replaced only with --save-baseline (the
RESONANCE_BASELINE button), and the previous one is kept as baseline.prev.json.

    resonance_check.py --save-baseline      # once, with everything tightened
    resonance_check.py                      # every print, compare against the baseline
"""

import argparse
import csv
import datetime
import glob
import json
import math
import os
import re
import shutil
import sys

DEFAULT_RESULTS_DIR = os.path.expanduser("~/printer_data/config/adxl_results")
BASELINE_NAME = "baseline.json"
BASELINE_PREV_NAME = "baseline.prev.json"
HISTORY_NAME = "history.csv"
BASELINE_VERSION = 2
AXES = ("x", "y")

# A peak counts as a resonance when it is at least this fraction of the main peak
PEAK_REL_THRESHOLD = 0.35
# Minimum distance between two peaks that are reported separately, in Hz
PEAK_MIN_SEPARATION_HZ = 4.0
# The spectrum is smoothed over about this many Hz before looking for peaks
SMOOTHING_HZ = 5.0
# The main peak's frequency is the centre of mass of the part above this fraction of its power.
# Averaging over the whole top of the peak is much steadier than the single highest bin.
CENTROID_LEVEL = 0.5


def load_spectrum(path):
    """Read Klipper's calibration_data CSV and return (freqs, psd_xyz) as lists of floats."""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
        rows = list(csv.reader(handle))
    header = None
    for i, row in enumerate(rows):
        cells = [c.strip().lstrip("#").strip().lower() for c in row]
        if "freq" in cells and "psd_xyz" in cells:
            header = (i, cells.index("freq"), cells.index("psd_xyz"))
            break
    if header is None:
        raise ValueError("%s is not a Klipper calibration_data file (no freq / psd_xyz columns)" % path)
    start, col_f, col_p = header
    freqs, psd = [], []
    for row in rows[start + 1:]:
        try:
            freqs.append(float(row[col_f]))
            psd.append(float(row[col_p]))
        except (ValueError, IndexError):
            continue
    if len(freqs) < 10:
        raise ValueError("only %d spectrum rows in %s, did the sweep run?" % (len(freqs), path))
    return freqs, psd


def smooth(values, width):
    """Moving average with an odd window; the edges use the part of the window that exists."""
    half = width // 2
    out = []
    for i in range(len(values)):
        lo, hi = max(0, i - half), min(len(values), i + half + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def find_peaks(freqs, psd, rel_threshold=PEAK_REL_THRESHOLD):
    """Local maxima above rel_threshold of the highest one, as [(freq, relative_amplitude)]."""
    top = max(psd)
    if top <= 0:
        return []
    candidates = []
    for i in range(1, len(psd) - 1):
        if psd[i] >= psd[i - 1] and psd[i] > psd[i + 1] and psd[i] >= rel_threshold ** 2 * top:
            candidates.append((freqs[i], math.sqrt(psd[i] / top)))
    candidates.sort(key=lambda c: -c[1])
    kept = []
    for f, rel in candidates:
        if all(abs(f - kf) >= PEAK_MIN_SEPARATION_HZ for kf, _ in kept):
            kept.append((f, rel))
    kept.sort()
    return kept


def main_peak_freq(freqs, psd, idx):
    """Centre of mass of the contiguous region around psd[idx] that stays above CENTROID_LEVEL."""
    floor = psd[idx] * CENTROID_LEVEL
    lo = idx
    while lo > 0 and psd[lo - 1] >= floor:
        lo -= 1
    hi = idx
    while hi < len(psd) - 1 and psd[hi + 1] >= floor:
        hi += 1
    weight = sum(psd[lo:hi + 1])
    if weight <= 0:
        return freqs[idx]
    return sum(f * p for f, p in zip(freqs[lo:hi + 1], psd[lo:hi + 1])) / weight


def analyse(path, band):
    """Return the metrics that describe one axis sweep."""
    freqs, raw = load_spectrum(path)
    step = (freqs[-1] - freqs[0]) / (len(freqs) - 1)
    if step <= 0:
        raise ValueError("frequencies in %s do not increase" % path)
    width = max(1, int(round(SMOOTHING_HZ / step)))
    width += 1 - width % 2
    psd = smooth(raw, width)

    picked = [(f, p) for f, p in zip(freqs, psd) if band[0] <= f <= band[1]]
    if len(picked) < 5:
        raise ValueError("%s has no spectrum inside %.0f-%.0f Hz" % (path, band[0], band[1]))
    f_b = [f for f, _ in picked]
    p_b = [p for _, p in picked]
    idx = max(range(len(p_b)), key=lambda i: p_b[i])
    if p_b[idx] <= 0:
        raise ValueError("%s contains no signal, is the accelerometer working?" % path)
    return {
        "peak_freq": round(main_peak_freq(f_b, p_b, idx), 2),
        "peak_amp": math.sqrt(p_b[idx]),
        "energy": math.sqrt(sum(p_b) * step),
        "peaks": [[round(f, 2), round(r, 3)] for f, r in find_peaks(f_b, p_b)],
    }


def find_data_files(data_dir, name):
    """Newest calibration_data CSV per axis for this sweep name."""
    found = {}
    for path in glob.glob(os.path.join(data_dir, "calibration_data_*%s*.csv" % name)):
        m = re.search(r"calibration_data_(x|y)_", os.path.basename(path))
        if not m:
            continue
        axis = m.group(1)
        if axis not in found or os.path.getmtime(path) > os.path.getmtime(found[axis]):
            found[axis] = path
    return found


def compare(axis, cur, base, freq_tol, amp_tol):
    """Return (status_line, warnings) for one axis."""
    warnings = []
    d_f = cur["peak_freq"] - base["peak_freq"]
    amp_ratio = cur["peak_amp"] / base["peak_amp"] if base["peak_amp"] > 0 else 1.0
    energy_ratio = cur["energy"] / base["energy"] if base["energy"] > 0 else 1.0
    name = axis.upper()

    line = "RESONANCE %s: peak %.1f Hz (baseline %.1f, %+.1f Hz), peak x%.2f, total x%.2f" % (
        name, cur["peak_freq"], base["peak_freq"], d_f, amp_ratio, energy_ratio)

    if abs(d_f) > freq_tol:
        direction = ("It dropped, which usually means something got looser or a belt went slack."
                     if d_f < 0 else
                     "It rose, which can mean a belt got tighter or a part was re-seated.")
        warnings.append("%s axis main resonance moved from %.1f to %.1f Hz. %s"
                        % (name, base["peak_freq"], cur["peak_freq"], direction))
    if amp_ratio > 1.0 + amp_tol:
        warnings.append("%s axis resonance is %.0f%% stronger than the baseline. Check the frame, "
                        "gantry and toolhead screws." % (name, (amp_ratio - 1) * 100))
    if energy_ratio > 1.0 + amp_tol:
        warnings.append("%s axis has %.0f%% more vibration overall than the baseline. Something may "
                        "be rattling." % (name, (energy_ratio - 1) * 100))

    tol_hz = max(freq_tol, 0.04 * base["peak_freq"])
    base_freqs = [p[0] for p in base.get("peaks", [])]
    for f, rel in cur["peaks"]:
        if rel >= 0.5 and all(abs(f - bf) > tol_hz for bf in base_freqs):
            warnings.append("%s axis has a new resonance near %.0f Hz (%.0f%% of the main peak) that "
                            "was not in the baseline. Look for a loose part." % (name, f, rel * 100))
    return line, warnings


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def append_history(results_dir, band, results, status):
    path = os.path.join(results_dir, HISTORY_NAME)
    new_file = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as handle:
        if new_file:
            handle.write("time,status,band_lo,band_hi,x_peak_hz,x_peak_amp,x_energy,"
                         "y_peak_hz,y_peak_amp,y_energy\n")
        row = [datetime.datetime.now().isoformat(timespec="seconds"), status,
               "%g" % band[0], "%g" % band[1]]
        for axis in AXES:
            r = results[axis]
            row += ["%.2f" % r["peak_freq"], "%.6g" % r["peak_amp"], "%.6g" % r["energy"]]
        handle.write(",".join(row) + "\n")


def run(args):
    band = (args.freq_start, args.freq_end)
    os.makedirs(args.results_dir, exist_ok=True)
    files = find_data_files(args.data_dir, args.name)
    missing = [a for a in AXES if a not in files]
    if missing:
        print("RESONANCE CHECK ERROR: no sweep data for axis %s in %s (name '%s')"
              % (", ".join(m.upper() for m in missing), args.data_dir, args.name))
        return 1

    results = {}
    try:
        for axis in AXES:
            results[axis] = analyse(files[axis], band)
    except ValueError as err:
        print("RESONANCE CHECK ERROR: %s" % err)
        return 1

    baseline_path = os.path.join(args.results_dir, BASELINE_NAME)
    prev_path = os.path.join(args.results_dir, BASELINE_PREV_NAME)
    if args.save_baseline:
        had_old = os.path.exists(baseline_path)
        if had_old:
            shutil.copyfile(baseline_path, prev_path)
        save_json(baseline_path, {
            "version": BASELINE_VERSION,
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "band": [band[0], band[1]],
            "axes": results,
        })
        for axis in AXES:
            print("RESONANCE %s: peak %.1f Hz recorded as the baseline" % (axis.upper(), results[axis]["peak_freq"]))
        message = "RESONANCE BASELINE SAVED to %s." % baseline_path
        if had_old:
            message += " The previous baseline is kept as %s." % prev_path
        message += " Until you press RESONANCE_BASELINE again, every print is compared with this one."
        print(message)
        append_history(args.results_dir, band, results, "baseline")
    elif not os.path.exists(baseline_path):
        for axis in AXES:
            print("RESONANCE %s: peak %.1f Hz" % (axis.upper(), results[axis]["peak_freq"]))
        print("RESONANCE CHECK: no baseline yet. Tighten everything, then press RESONANCE_BASELINE once.")
        append_history(args.results_dir, band, results, "no_baseline")
    else:
        base = load_json(baseline_path)
        if base.get("version") != BASELINE_VERSION:
            print("RESONANCE CHECK: the baseline file is from an older version of this tool. "
                  "Press RESONANCE_BASELINE to record a new one.")
            append_history(args.results_dir, band, results, "old_baseline")
        elif [float(b) for b in base.get("band", [])] != [float(b) for b in band]:
            print("RESONANCE CHECK: the baseline used a different sweep range %s, not %s. "
                  "Press RESONANCE_BASELINE again." % (base.get("band"), list(band)))
            append_history(args.results_dir, band, results, "band_mismatch")
        else:
            warnings = []
            for axis in AXES:
                line, warn = compare(axis, results[axis], base["axes"][axis], args.freq_tol, args.amp_tol)
                print(line)
                warnings += warn
            if warnings:
                for w in warnings:
                    print("RESONANCE WARNING: " + w)
                print("RESONANCE CHECK: ATTENTION. This print still uses the fresh input shaper retune, but "
                      "tighten the frame, gantry and toolhead screws and check belt tension. Then press "
                      "RESONANCE_BASELINE to record the fixed machine.")
                append_history(args.results_dir, band, results, "attention")
            else:
                print("RESONANCE CHECK: OK, the machine matches its baseline (recorded %s)."
                      % base.get("created", "earlier"))
                append_history(args.results_dir, band, results, "ok")

    if not args.keep_data:
        for path in files.values():
            try:
                os.remove(path)
            except OSError:
                pass
    return 0


def parse_args(argv):
    p = argparse.ArgumentParser(description="Compare quick resonance sweeps with a saved baseline")
    p.add_argument("--save-baseline", action="store_true", help="store this measurement as the new baseline")
    p.add_argument("--name", default="rcheck", help="NAME= used for SHAPER_CALIBRATE (default: rcheck)")
    p.add_argument("--freq-start", type=float, default=40.0, help="sweep start in Hz")
    p.add_argument("--freq-end", type=float, default=120.0, help="sweep end in Hz")
    p.add_argument("--freq-tol", type=float, default=3.0, help="allowed main peak shift in Hz")
    p.add_argument("--amp-tol", type=float, default=0.5, help="allowed amplitude increase (0.5 = +50%%)")
    p.add_argument("--results-dir", default=DEFAULT_RESULTS_DIR)
    p.add_argument("--data-dir", default="/tmp", help="folder holding calibration_data_*.csv")
    p.add_argument("--keep-data", action="store_true", help="do not delete the calibration CSV files afterwards")
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_args(sys.argv[1:])))
