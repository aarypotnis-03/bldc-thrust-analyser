"""
BLDC Motor Acoustic RPM & Thrust Prediction System
Main Application Entry Point.
"""

import sys
import argparse
import time
from core.audio_stream import AudioStreamManager
from core.rpm_estimator import AcousticRpmEstimator
from core.thrust_predictor import ThrustPredictor
from core.prop_database import PROPELLER_PRESETS


def run_cli_diagnostic(args):
    """Run command-line diagnostic mode without GUI."""
    print("=" * 65)
    print("BLDC Motor Acoustic RPM & Thrust Predictor - CLI Mode")
    print("=" * 65)

    devices = AudioStreamManager.get_input_devices()
    print(f"\n[1] Discovered {len(devices)} Audio Input Devices:")
    micstream_idx = None
    for dev in devices:
        star = "⭐ [MICSTREAM FOUND]" if dev["is_micstream"] else ""
        print(f"    [{dev['index']:2d}] {dev['name']} ({dev['channels']} ch, {int(dev['default_samplerate'])} Hz) {star}")
        if dev["is_micstream"] and micstream_idx is None:
            micstream_idx = dev["index"]

    selected_dev = args.device if args.device is not None else micstream_idx
    print(f"\n[2] Selecting Audio Device Index: {selected_dev}")

    audio_manager = AudioStreamManager(sample_rate=48000)
    rpm_estimator = AcousticRpmEstimator(sample_rate=48000, blades=args.blades)
    prop = PROPELLER_PRESETS.get(args.prop, list(PROPELLER_PRESETS.values())[0])
    thrust_predictor = ThrustPredictor(prop_spec=prop)

    voltage = args.voltage
    current = args.current

    print(f"[3] Configuration:")
    print(f"    Propeller: {prop.name}")
    print(f"    Voltage:   {voltage:.1f} V")
    print(f"    Current:   {current:.1f} A")
    print(f"    Blades:    {args.blades}")

    started = audio_manager.start_stream(selected_dev)
    if not started:
        print("[ERROR] Failed to start audio stream.")
        return

    print("\n[4] Streaming live audio. Press Ctrl+C to stop...\n")
    print(f"{'Time':>6} | {'Audio dB':>9} | {'Freq (Hz)':>10} | {'RPM':>8} | {'Thrust (g)':>11} | {'Power (W)':>10} | {'Eff (g/W)':>10}")
    print("-" * 75)

    start_t = time.time()
    try:
        while True:
            time.sleep(0.1)
            audio = audio_manager.get_audio_buffer(8192)
            est = rpm_estimator.estimate(audio, return_spectrum=False)
            pred = thrust_predictor.predict(est.rpm, voltage, current)

            elapsed = time.time() - start_t
            lvl = audio_manager.get_current_level_db()

            print(
                f"{elapsed:6.1f}s | {lvl:8.1f} | {est.fundamental_freq:10.1f} | {int(est.rpm):8d} | {pred.thrust_grams:11.1f} | {pred.electrical_power_w:10.1f} | {pred.efficiency_gpw:10.2f}",
                end="\r",
                flush=True
            )
    except KeyboardInterrupt:
        print("\n\nStopping audio capture...")
    finally:
        audio_manager.stop_stream()
        print("Done.")


def main():
    parser = argparse.ArgumentParser(description="BLDC Motor Acoustic RPM & Thrust Predictor")
    parser.add_argument("--cli", action="store_true", help="Run in command-line mode without GUI")
    parser.add_argument("--device", type=int, default=None, help="Audio input device index")
    parser.add_argument("--blades", type=int, default=2, help="Number of propeller blades (default: 2)")
    parser.add_argument("--voltage", type=float, default=11.1, help="Motor voltage in Volts (default: 11.1)")
    parser.add_argument("--current", type=float, default=5.0, help="Motor current in Amps (default: 5.0)")
    parser.add_argument("--prop", type=str, default="1045 (10x4.5 2-Blade)", help="Propeller preset name")

    args, unknown = parser.parse_known_args()

    if args.cli:
        run_cli_diagnostic(args)
    else:
        from PyQt5 import QtWidgets
        from ui.main_window import MainWindow

        # High-DPI display scaling
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

        app = QtWidgets.QApplication(sys.argv)
        app.setApplicationName("BLDC Acoustic Predictor")

        window = MainWindow()
        window.show()
        sys.exit(app.exec_())


if __name__ == "__main__":
    main()
