#!/usr/bin/env python3
"""Quick resonance drift check for a Klipper printer.

Run it right after two quick sweeps (TEST_RESONANCES AXIS=X / AXIS=Y with OUTPUT=raw_data).
It compares the result with a baseline recorded while the machine was known to be tight and
prints a plain-language warning when the main resonance has moved, got louder, or when a new
resonance appeared. Those are the usual signs of a loose screw or a slack belt.

It only reads accelerometer CSV files and writes small result files. It never talks to the
printer, never changes the input shaper and needs nothing but numpy.

Typical use (done for you by the RESONANCE_CHECK macro):
    resonance_check.py --save-baseline      # once, with everything tightened
    resonance_check.py                      # later, compare against the baseline
"""

import argparse
import datetime
import glob
import json
import os
import re
import sys

try:
    import numpy as np
except ImportError:  # pragma: no cover - depends on the host
    print("RESONANCE CHECK ERROR: numpy is not installed (sudo apt install python3-numpy)")
    sys.exit(1)

DEFAULT_RESULTS_DIR = os.path.expanduser("~/printer_data/config/adxl_results")
BASELINE_NAME = "baseline.json"
HISTORY_NAME = "history.csv"
AXES = ("x", "y")

# A peak counts as a resonance when it is at least this fraction of the main peak
PEAK_REL_THRESHOLD = 0.35
# Minimum distance between two peaks that are reported separately, in Hz
PEAK_MIN_SEPARATION_HZ = 4.0


def load_raw_csv(path):
    """Read a Klipper raw accelerometer CSV: #time,accel_x,accel_y,accel_z"""
    data = np.loadtxt(path, delimiter=",", comments="#", ndmin=2)
    if data.shape[1] < 4:
        raise ValueError("%s has %d columns, expected time + 3 axes" % (path, data.shape[1]))
    return data[:, 0], data[:, 1:4]


def welch_psd(x, fs, nperseg):
    """One-sided Welch PSD with a Hann window and 50% overlap (numpy only)."""
    n = len(x)
    if n < nperseg:
        nperseg = 1 << max(int(np.floor(np.log2(n))), 4)
    step = nperseg // 2
    window = np.hanning(nperseg)
    scale = 1.0 / (fs * np.sum(window ** 2))
    acc = None
    count = 0
    for start in range(0, n - nperseg + 1, step):
        seg = x[start:start + nperseg]
        seg = (seg - seg.mean()) * window
        p = np.abs(np.fft.rfft(seg)) ** 2 * scale
        p[1:-1] *= 2.0
        acc = p if acc is None else acc + p
        count += 1
    if count == 0:
        raise ValueError("not enough samples for a spectrum")
    return np.fft.rfftfreq(nperseg, 1.0 / fs), acc / count


def smooth(values, width=5):
    kernel = np.ones(width) / width
    return np.convolve(values, kernel, mode="same")


def find_peaks(freqs, psd, rel_threshold=PEAK_REL_THRESHOLD):
    """Local maxima above rel_threshold of the highest one, as [(freq, relative_amplitude)]."""
    top = float(np.max(psd))
    if top <= 0:
        return []
    candidates = []
    for i in range(1, len(psd) - 1):
        if psd[i] >= psd[i - 1] and psd[i] > psd[i + 1] and psd[i] >= rel_threshold ** 2 * top:
            candidates.append((float(freqs[i]), float(np.sqrt(psd[i] / top))))
    # Keep the strongest peak within every PEAK_MIN_SEPARATION_HZ window
    candidates.sort(key=lambda c: -c[1])
    kept = []
    for f, rel in candidates:
        if all(abs(f - kf) >= PEAK_MIN_SEPARATION_HZ for kf, _ in kept):
            kept.append((f, rel))
    kept.sort()
    return kept


def analyse(path, band):
    """Return the metrics that describe one axis sweep."""
    t, accel = load_raw_csv(path)
    if len(t) < 2000:
        raise ValueError("only %d samples in %s, is the accelerometer working?" % (len(t), path))
    duration = float(t[-1] - t[0])
    if duration <= 0:
        raise ValueError("timestamps in %s do not increase" % path)
    fs = (len(t) - 1) / duration
    if fs < 2.5 * band[1]:
        raise ValueError("sample rate %.0f Hz is too low for a sweep up to %.0f Hz" % (fs, band[1]))

    # about 1 Hz resolution, like Klipper's own calibration
    nperseg = 1 << int(round(np.log2(fs)))
    freqs, _ = welch_psd(accel[:, 0], fs, nperseg)
    psd = np.zeros_like(freqs)
    for col in range(3):
        _, p = welch_psd(accel[:, col], fs, nperseg)
        psd += p
    psd = smooth(psd)

    in_band = (freqs >= band[0]) & (freqs <= band[1])
    if not np.any(in_band):
        raise ValueError("no spectrum inside %.0f-%.0f Hz" % band)
    f_b = freqs[in_band]
    p_b = psd[in_band]
    peak_idx = int(np.argmax(p_b))
    df = float(f_b[1] - f_b[0])
    return {
        "peak_freq": round(float(f_b[peak_idx]), 2),
        "peak_amp": float(np.sqrt(p_b[peak_idx])),
        "energy": float(np.sqrt(np.sum(p_b) * df)),
        "peaks": [[round(f, 2), round(r, 3)] for f, r in find_peaks(f_b, p_b)],
    }


def find_raw_files(raw_dir, name):
    """Newest raw CSV per axis for this sweep name: /tmp/raw_data_<axis>_<name>.csv"""
    found = {}
    for path in glob.glob(os.path.join(raw_dir, "raw_data_*%s*.csv" % name)):
        m = re.search(r"raw_data_(x|y)_", os.path.basename(path))
        if not m:
            continue
        axis = m.group(1)
        if axis not in found or os.path.getmtime(path) > os.path.getmtime(found[axis]):
            found[axis] = path
    return found


def compare(axis, cur, base, freq_tol, amp_tol):
    """Return (status_lines, warnings) for one axis."""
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
    files = find_raw_files(args.raw_dir, args.name)
    missing = [a for a in AXES if a not in files]
    if missing:
        print("RESONANCE CHECK ERROR: no sweep data for axis %s in %s (name '%s')"
              % (", ".join(m.upper() for m in missing), args.raw_dir, args.name))
        return 1

    results = {}
    try:
        for axis in AXES:
            results[axis] = analyse(files[axis], band)
    except ValueError as err:
        print("RESONANCE CHECK ERROR: %s" % err)
        return 1

    baseline_path = os.path.join(args.results_dir, BASELINE_NAME)
    code = 0
    if args.save_baseline:
        save_json(baseline_path, {
            "version": 1,
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "band": [band[0], band[1]],
            "axes": results,
        })
        for axis in AXES:
            r = results[axis]
            print("RESONANCE %s: peak %.1f Hz recorded as the baseline" % (axis.upper(), r["peak_freq"]))
        print("RESONANCE BASELINE SAVED to %s. Re-run it after every deliberate change "
              "(new toolhead parts, belt swap, re-tension)." % baseline_path)
    elif not os.path.exists(baseline_path):
        for axis in AXES:
            print("RESONANCE %s: peak %.1f Hz" % (axis.upper(), results[axis]["peak_freq"]))
        print("RESONANCE CHECK: no baseline yet. Tighten everything, then run RESONANCE_BASELINE once.")
        append_history(args.results_dir, band, results, "no_baseline")
    else:
        base = load_json(baseline_path)
        if [float(b) for b in base.get("band", [])] != [float(b) for b in band]:
            print("RESONANCE CHECK: the baseline used a different sweep range %s, not %s. "
                  "Run RESONANCE_BASELINE again." % (base.get("band"), list(band)))
            append_history(args.results_dir, band, results, "band_mismatch")
        else:
            warnings = []
            for axis in AXES:
                line, warn = compare(axis, results[axis], base["axes"][axis],
                                     args.freq_tol, args.amp_tol)
                print(line)
                warnings += warn
            if warnings:
                for w in warnings:
                    print("RESONANCE WARNING: " + w)
                print("RESONANCE CHECK: ATTENTION. Tighten the frame, gantry and toolhead screws "
                      "and check belt tension, then run RESONANCE_CHECK again.")
                append_history(args.results_dir, band, results, "attention")
            else:
                print("RESONANCE CHECK: OK, the machine matches its baseline (recorded %s)."
                      % base.get("created", "earlier"))
                append_history(args.results_dir, band, results, "ok")

    if not args.keep_raw:
        for path in files.values():
            try:
                os.remove(path)
            except OSError:
                pass
    return code


def parse_args(argv):
    p = argparse.ArgumentParser(description="Compare quick resonance sweeps with a saved baseline")
    p.add_argument("--save-baseline", action="store_true", help="store this measurement as the new baseline")
    p.add_argument("--name", default="rcheck", help="NAME= used for TEST_RESONANCES (default: rcheck)")
    p.add_argument("--freq-start", type=float, default=40.0, help="sweep start in Hz")
    p.add_argument("--freq-end", type=float, default=120.0, help="sweep end in Hz")
    p.add_argument("--freq-tol", type=float, default=3.0, help="allowed main peak shift in Hz")
    p.add_argument("--amp-tol", type=float, default=0.5, help="allowed amplitude increase (0.5 = +50%%)")
    p.add_argument("--results-dir", default=DEFAULT_RESULTS_DIR)
    p.add_argument("--raw-dir", default="/tmp", help="folder holding raw_data_*.csv")
    p.add_argument("--keep-raw", action="store_true", help="do not delete the raw CSV files afterwards")
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_args(sys.argv[1:])))
