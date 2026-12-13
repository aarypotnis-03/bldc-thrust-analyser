#!/usr/bin/env python3
"""
prop_acoustic_thrust.py
=======================
Estimate BLDC propeller RPM, thrust and related numbers from SOUND.

How it works
------------
1. The loudest, most stable tone of a spinning prop is the Blade Pass
   Frequency:  BPF = (RPM / 60) * number_of_blades   (plus harmonics 2xBPF, 3xBPF...)
2. We find that tone with an FFT + harmonic-sum detector  ->  RPM.
3. Thrust follows  T = k * RPM^p  (p ~ 2 in theory: T = Ct * rho * n^2 * D^4).
   * CALIBRATED mode : you record a few (RPM, thrust) points on your stand
     once; the script fits k and p. Accuracy then is typically a few %.
   * THEORY mode     : no calibration; uses a typical Ct. Rough (+-30 %).
4. Also reports tip speed, tip Mach, ideal (momentum-theory) power,
   estimated shaft power, g/W, and loudness in dBFS.

Install
-------
    pip install numpy scipy sounddevice matplotlib

Typical use
-----------
    python prop_acoustic_thrust.py --list-devices
    python prop_acoustic_thrust.py --device 3 --blades 2 --diameter 10 --plot
    python prop_acoustic_thrust.py --device 3 --blades 2 --diameter 10 --calibrate
    python prop_acoustic_thrust.py --device 3 --blades 2 --diameter 10 --plot --log run.csv
    python prop_acoustic_thrust.py --file recording.wav --blades 2 --diameter 10

Phone mic (MicStream etc.)
--------------------------
The streaming app must show up on the PC as an audio INPUT device (virtual mic /
VB-Cable / the app's own driver). Run --list-devices and pick it with --device.
If your app only gives a network stream, record to a .wav and use --file.

Tips for good accuracy
----------------------
* Put the mic 20-50 cm from the prop, out of the prop wash, same spot every time.
* Disable phone noise-suppression / auto-gain / echo-cancel if the app allows it
  (they can kill steady tones).
* Use a sample rate of 44.1/48 kHz. Keep --fmax above your highest BPF.
* Calibrate with the SAME prop, mic position and battery range you will use.
"""

import argparse
import csv
import json
import math
import os
import sys
import threading
import time
from collections import deque

import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter

G = 9.80665
CALIB_FILE = "prop_calibration.json"
HARMONICS = 4


# ----------------------------------------------------------------------------
# Signal analysis
# ----------------------------------------------------------------------------
def analyze(x, fs, blades, fmin, fmax, min_conf):
    """Return dict with bpf, rpm, conf, dbfs and spectrum for plotting."""
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    rms = math.sqrt(float(np.mean(x ** 2)) + 1e-30)
    dbfs = 20 * math.log10(rms + 1e-12)
    out = dict(bpf=None, rpm=None, conf=0.0, dbfs=dbfs, freqs=None, db=None)

    n = len(x)
    nfft = 1 << int(math.ceil(math.log2(max(n, fs * 2))))
    spec = np.abs(np.fft.rfft(x * np.hanning(n), nfft))
    bin_hz = fs / nfft
    kmax = min(len(spec), int(fmax * (HARMONICS + 1) / bin_hz))
    spec = spec[:kmax]
    freqs = np.arange(kmax) * bin_hz
    db = 20 * np.log10(spec + 1e-12)
    out["freqs"], out["db"] = freqs, db

    if dbfs < -70:  # silence
        return out

    # Remove broadband floor so only tonal peaks count.
    win = max(int(150 / bin_hz) | 1, 5)
    floor = median_filter(db, size=win, mode="nearest")
    excess = np.clip(db - floor, 0, 30)
    ex = maximum_filter1d(excess, size=5)

    k0, k1 = int(fmin / bin_hz), int(fmax / bin_hz)
    cand = np.arange(k0, k1)
    score = np.zeros(len(cand))
    for h in range(1, HARMONICS + 1):
        idx = cand * h
        valid = idx < len(ex)
        score += np.where(valid, ex[np.minimum(idx, len(ex) - 1)], 0) / math.sqrt(h)
    best = int(np.argmax(score))
    conf = float(score[best] / (30 * sum(1 / math.sqrt(h) for h in range(1, HARMONICS + 1))))
    out["conf"] = conf
    if conf < min_conf:
        return out

    # Refine: parabolic peak of every strong harmonic, divided by its order.
    f_ests = []
    for h in range(1, HARMONICS + 1):
        kc = int(round(cand[best] * h))
        lo, hi = max(kc - 3, 1), min(kc + 4, len(db) - 1)
        if hi <= lo + 2:
            continue
        kp = lo + int(np.argmax(db[lo:hi]))
        if excess[kp] < 6 and h > 1:
            continue
        a, b, c = db[kp - 1], db[kp], db[kp + 1]
        den = a - 2 * b + c
        delta = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
        f_ests.append((kp + delta) * bin_hz / h)
    if not f_ests:
        return out
    bpf = float(np.median(f_ests))
    out["bpf"] = bpf
    out["rpm"] = bpf * 60.0 / blades
    return out


# ----------------------------------------------------------------------------
# Physics / models
# ----------------------------------------------------------------------------
class Physics:
    def __init__(self, a):
        self.D = a.diameter * 0.0254  # inches -> m
        self.A = math.pi * self.D ** 2 / 4
        self.rho = a.pressure / (287.05 * (a.temp + 273.15))
        self.a_sound = 331.3 + 0.606 * a.temp
        self.ct = a.ct
        self.fm = a.fm

    def thrust_theory_g(self, rpm):
        n = rpm / 60.0
        return self.ct * self.rho * n ** 2 * self.D ** 4 / G * 1000.0

    def tip_speed(self, rpm):
        return math.pi * self.D * rpm / 60.0

    def ideal_power_w(self, thrust_g):
        t = thrust_g / 1000.0 * G
        return t ** 1.5 / math.sqrt(2 * self.rho * self.A) if t > 0 else 0.0


class ThrustModel:
    """T[g] = k * rpm^p, fitted from calibration points."""

    def __init__(self, k=None, p=2.0, pts=None):
        self.k, self.p, self.pts = k, p, pts or []

    @property
    def ready(self):
        return self.k is not None

    def predict(self, rpm):
        return self.k * rpm ** self.p

    def fit(self):
        r = np.array([q[0] for q in self.pts], float)
        t = np.array([q[1] for q in self.pts], float)
        ok = (r > 0) & (t > 0)
        r, t = r[ok], t[ok]
        if len(r) == 0:
            raise ValueError("no valid calibration points")
        if len(r) >= 3 and (r.max() / r.min()) > 1.2:
            p, lk = np.polyfit(np.log(r), np.log(t), 1)
            self.p = float(np.clip(p, 1.5, 3.0))
            self.k = float(np.exp(np.mean(np.log(t) - self.p * np.log(r))))
        else:
            self.p = 2.0
            self.k = float(np.exp(np.mean(np.log(t) - 2.0 * np.log(r))))
        pred = self.k * r ** self.p
        err = np.abs(pred - t) / t * 100
        return float(err.mean()), float(err.max())

    def save(self, path):
        with open(path, "w") as f:
            json.dump(dict(k=self.k, p=self.p, points=self.pts), f, indent=2)

    @staticmethod
    def load(path):
        if not os.path.exists(path):
            return ThrustModel()
        with open(path) as f:
            d = json.load(f)
        return ThrustModel(d["k"], d["p"], d.get("points", []))


# ----------------------------------------------------------------------------
# Audio sources
# ----------------------------------------------------------------------------
class LiveAudio:
    def __init__(self, device, fs, window_s):
        import sounddevice as sd
        self.sd = sd
        self.fs = fs
        self.n = int(window_s * fs)
        self.buf = np.zeros(self.n, dtype=np.float32)
        self.lock = threading.Lock()
        self.filled = 0
        self.stream = sd.InputStream(device=device, channels=1, samplerate=fs,
                                     dtype="float32", callback=self._cb,
                                     blocksize=2048)

    def _cb(self, indata, frames, t, status):
        d = indata[:, 0]
        with self.lock:
            if len(d) >= self.n:
                self.buf[:] = d[-self.n:]
            else:
                self.buf = np.roll(self.buf, -len(d))
                self.buf[-len(d):] = d
            self.filled = min(self.n, self.filled + len(d))

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()
        self.stream.close()

    def get(self):
        with self.lock:
            if self.filled < self.n:
                return None
            return self.buf.copy()


def read_wav(path):
    from scipy.io import wavfile
    fs, x = wavfile.read(path)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if np.issubdtype(x.dtype, np.integer):
        x = x / float(np.iinfo(x.dtype).max)
    return fs, x.astype(np.float64)


# ----------------------------------------------------------------------------
# Result computation + formatting
# ----------------------------------------------------------------------------
class Tracker:
    """Median-smooths RPM and turns it into a full set of readings."""

    def __init__(self, phys, model, blades, smooth=5):
        self.phys, self.model, self.blades = phys, model, blades
        self.hist = deque(maxlen=smooth)

    def update(self, res):
        if res["rpm"] is not None:
            self.hist.append(res["rpm"])
        elif self.hist and res["conf"] < 0.05:
            self.hist.clear()
        if not self.hist:
            return None
        rpm = float(np.median(self.hist))
        p = self.phys
        if self.model.ready:
            thrust, src = self.model.predict(rpm), "calib"
        else:
            thrust, src = p.thrust_theory_g(rpm), "theory"
        pid = p.ideal_power_w(thrust)
        pshaft = pid / p.fm
        return dict(rpm=rpm, bpf=rpm * self.blades / 60.0, thrust_g=thrust, src=src,
                    tip=p.tip_speed(rpm), mach=p.tip_speed(rpm) / p.a_sound,
                    p_ideal=pid, p_shaft=pshaft,
                    g_per_w=(thrust / pshaft) if pshaft > 0 else 0.0,
                    dbfs=res["dbfs"], conf=res["conf"])


def fmt(r):
    if r is None:
        return "no prop tone detected"
    return (f"RPM {r['rpm']:7.0f} | BPF {r['bpf']:6.1f} Hz | "
            f"Thrust {r['thrust_g']:7.1f} g ({r['src']}) | "
            f"Tip {r['tip']:5.1f} m/s M{r['mach']:.2f} | "
            f"Pshaft~{r['p_shaft']:6.1f} W | {r['g_per_w']:4.1f} g/W | "
            f"{r['dbfs']:6.1f} dBFS | conf {r['conf']:.2f}")


CSV_COLS = ["time_s", "rpm", "bpf_hz", "thrust_g", "source", "tip_mps", "mach",
            "p_ideal_w", "p_shaft_w", "g_per_w", "dbfs", "conf"]


def csv_row(t, r):
    return [f"{t:.2f}", f"{r['rpm']:.1f}", f"{r['bpf']:.2f}", f"{r['thrust_g']:.2f}",
            r["src"], f"{r['tip']:.2f}", f"{r['mach']:.3f}", f"{r['p_ideal']:.2f}",
            f"{r['p_shaft']:.2f}", f"{r['g_per_w']:.2f}", f"{r['dbfs']:.1f}",
            f"{r['conf']:.3f}"]


# ----------------------------------------------------------------------------
# Modes
# ----------------------------------------------------------------------------
def run_live(a, phys, model):
    audio = LiveAudio(a.device, a.fs, a.window)
    audio.start()
    trk = Tracker(phys, model, a.blades)
    writer = fh = None
    if a.log:
        fh = open(a.log, "w", newline="")
        writer = csv.writer(fh)
        writer.writerow(CSV_COLS)
    t0 = time.time()

    def step():
        x = audio.get()
        if x is None:
            return None, None
        res = analyze(x, a.fs, a.blades, a.fmin, a.fmax, a.min_conf)
        r = trk.update(res)
        if r and writer:
            writer.writerow(csv_row(time.time() - t0, r))
            fh.flush()
        return res, r

    try:
        if a.plot:
            import matplotlib.pyplot as plt
            from matplotlib.animation import FuncAnimation
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7))
            (ln_s,) = ax1.plot([], [], lw=0.8)
            mark = ax1.axvline(0, color="r", alpha=0.0)
            ax1.set_xlabel("Hz"); ax1.set_ylabel("dB"); ax1.set_title("Spectrum")
            ax2.set_xlabel("time (s)"); ax2.set_ylabel("RPM")
            ax3 = ax2.twinx(); ax3.set_ylabel("Thrust (g)")
            (ln_r,) = ax2.plot([], [], "b-", label="RPM")
            (ln_t,) = ax3.plot([], [], "g-", label="Thrust")
            ts, rs, th = [], [], []
            txt = fig.text(0.01, 0.01, "", family="monospace", fontsize=9)

            def upd(_):
                res, r = step()
                if res is None or res["freqs"] is None:
                    return
                ax1.set_xlim(0, a.fmax * 3)
                ln_s.set_data(res["freqs"], res["db"])
                ax1.set_ylim(np.percentile(res["db"], 1), res["db"].max() + 5)
                if r:
                    mark.set_xdata([r["bpf"], r["bpf"]]); mark.set_alpha(0.6)
                    ts.append(time.time() - t0); rs.append(r["rpm"]); th.append(r["thrust_g"])
                    ln_r.set_data(ts, rs); ln_t.set_data(ts, th)
                    ax2.relim(); ax2.autoscale_view()
                    ax3.relim(); ax3.autoscale_view()
                else:
                    mark.set_alpha(0.0)
                txt.set_text(fmt(r))

            _ani = FuncAnimation(fig, upd, interval=int(a.hop * 1000), cache_frame_data=False)
            plt.tight_layout(rect=(0, 0.04, 1, 1))
            plt.show()
        else:
            print("Listening... Ctrl+C to stop.")
            while True:
                _, r = step()
                if r is not None or audio.get() is not None:
                    print("\r" + fmt(r).ljust(150), end="", flush=True)
                time.sleep(a.hop)
    except KeyboardInterrupt:
        pass
    finally:
        audio.stop()
        if fh:
            fh.close()
        print()


def run_file(a, phys, model):
    fs, x = read_wav(a.file)
    trk = Tracker(phys, model, a.blades)
    n, hop = int(a.window * fs), int(a.hop * fs)
    rows = []
    for s in range(0, len(x) - n + 1, hop):
        res = analyze(x[s:s + n], fs, a.blades, a.fmin, a.fmax, a.min_conf)
        r = trk.update(res)
        t = (s + n / 2) / fs
        print(f"t={t:6.2f}s  {fmt(r)}")
        if r:
            rows.append(csv_row(t, r))
    if a.log:
        with open(a.log, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(CSV_COLS)
            w.writerows(rows)
        print("Saved", a.log)


def run_calibrate(a, phys):
    print("\n=== CALIBRATION ===")
    print("For each point: set a steady throttle, wait ~3 s, read thrust from your stand,")
    print("type it in (grams). Leave blank and press Enter to finish.\n")
    audio = LiveAudio(a.device, a.fs, a.window)
    audio.start()
    model = ThrustModel()
    time.sleep(a.window + 0.3)
    try:
        while True:
            s = input("Thrust on stand in grams (blank = done): ").strip()
            if not s:
                break
            try:
                thrust = float(s)
            except ValueError:
                print("  not a number"); continue
            print(f"  measuring for {a.calib_time:.0f} s ...")
            vals, t_end = [], time.time() + a.calib_time
            while time.time() < t_end:
                x = audio.get()
                if x is not None:
                    res = analyze(x, a.fs, a.blades, a.fmin, a.fmax, a.min_conf)
                    if res["rpm"]:
                        vals.append(res["rpm"])
                time.sleep(a.hop)
            if len(vals) < 3:
                print("  could not detect the prop tone - check mic/device/--fmin/--fmax"); continue
            rpm = float(np.median(vals))
            spread = float(np.std(vals) / rpm * 100)
            model.pts.append((rpm, thrust))
            print(f"  -> RPM {rpm:.0f} (spread {spread:.2f} %)  thrust {thrust:.1f} g")
    finally:
        audio.stop()
    if not model.pts:
        print("No points recorded."); return model
    mean_e, max_e = model.fit()
    model.save(a.calib)
    print(f"\nFit: Thrust[g] = {model.k:.4e} * RPM^{model.p:.3f}")
    print(f"Fit error on your points: mean {mean_e:.1f} %, max {max_e:.1f} %")
    if len(model.pts) < 4:
        print("Tip: use 5+ points spread over the whole throttle range for a better fit.")
    print(f"Saved to {a.calib}\n")
    return model


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Prop sound -> RPM / thrust estimator")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--device", default=None, help="input device index or name substring")
    ap.add_argument("--file", help="analyse a .wav file instead of live audio")
    ap.add_argument("--fs", type=int, default=48000, help="sample rate for live input")
    ap.add_argument("--blades", type=int, default=2, help="number of propeller blades")
    ap.add_argument("--diameter", type=float, default=10.0, help="prop diameter, inches")
    ap.add_argument("--fmin", type=float, default=30.0, help="lowest BPF to search (Hz)")
    ap.add_argument("--fmax", type=float, default=1200.0, help="highest BPF to search (Hz)")
    ap.add_argument("--window", type=float, default=1.0, help="analysis window (s)")
    ap.add_argument("--hop", type=float, default=0.3, help="update interval (s)")
    ap.add_argument("--min-conf", type=float, default=0.12, help="tone detection threshold")
    ap.add_argument("--ct", type=float, default=0.10, help="thrust coeff for THEORY mode")
    ap.add_argument("--fm", type=float, default=0.6, help="figure of merit (ideal/shaft power)")
    ap.add_argument("--temp", type=float, default=25.0, help="air temperature, C")
    ap.add_argument("--pressure", type=float, default=101325.0, help="air pressure, Pa")
    ap.add_argument("--calibrate", action="store_true", help="record RPM-vs-thrust points")
    ap.add_argument("--calib-time", type=float, default=5.0)
    ap.add_argument("--calib", default=CALIB_FILE, help="calibration json path")
    ap.add_argument("--plot", action="store_true", help="live matplotlib view")
    ap.add_argument("--log", help="write results to CSV")
    a = ap.parse_args()

    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if a.device is not None and a.device.isdigit():
        a.device = int(a.device)

    phys = Physics(a)
    model = ThrustModel.load(a.calib)
    print(f"Air density {phys.rho:.3f} kg/m3 | disc area {phys.A*1e4:.1f} cm2 | "
          f"{'CALIBRATED' if model.ready else 'THEORY (uncalibrated)'} thrust model")

    if a.file:
        run_file(a, phys, model)
        return
    if a.calibrate:
        model = run_calibrate(a, phys)
        if input("Start live view now? [y/N] ").strip().lower() != "y":
            return
    run_live(a, phys, model)


if __name__ == "__main__":
    main()