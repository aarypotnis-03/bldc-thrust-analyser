# BLDC Motor Acoustic RPM & Thrust Predictor

A real-time acoustic tachometry and aerodynamic thrust prediction software for brushless DC (BLDC) motors and propellers. It listens to motor audio streamed wirelessly via **Micstream** (or any PC microphone), tracks the Blade Passing Frequency (BPF) and harmonics using FFT, and fuses it with motor electrical ratings (Voltage and Current) to predict propeller thrust and efficiency in real time.

---

## 🌟 Key Features

- **Acoustic RPM Estimation**:
  - Automatically isolates the acoustic Blade Passing Frequency ($f_{\text{BPF}} = \frac{\text{RPM} \times N_{\text{blades}}}{60}$).
  - Sub-bin parabolic FFT interpolation for sub-Hertz frequency accuracy ($\pm 15$ RPM precision).
  - Harmonic Product Spectrum (HPS) and SNR noise-floor rejection to prevent false ambient noise triggers.
- **Aerodynamic & Electrical Thrust Fusion**:
  - Blade Element Momentum (BEM) model predicting thrust ($T = C_T \cdot \rho \cdot n^2 \cdot D^4$) in **Grams ($g$)** and **Newtons ($N$)**.
  - Electrical power cross-check ($P = V \times I$) and Actuator Disk Theory bounds.
  - Computes motor shaft torque ($N\cdot m$) and specific thrust efficiency ($g/W$).
- **Micstream Auto-Detection**:
  - Automatically discovers and connects to the `Microphone (Micstream Virtual Audio Device)` created by the Micstream Windows client.
- **Rich PyQt5 Graphical Dashboard**:
  - Real-time dark-themed interface with high-contrast telemetry cards.
  - Live interactive FFT spectrum with detected peak and harmonic flags.
  - Scrolling strip chart for RPM and Thrust history over time.
  - Interactive Voltage ($V$) and Current ($A$) sliders and numeric inputs.
  - Built-in **Synthetic Motor Audio Generator** for immediate testing without spinning a physical motor.
  - One-click CSV session logger for test bench recording.

---

## 📋 Requirements

The project uses Python 3.10+ (tested on Python 3.12).
Dependencies can be installed via:

```bash
pip install -r requirements.txt
```

Required packages:
- `sounddevice`
- `numpy`
- `scipy`
- `matplotlib`
- `PyQt5`

---

## 🚀 How to Run

### 1. Launch Desktop GUI (Recommended)

```bash
python app.py
```

### 2. Command-Line Diagnostic Mode

If you want to run quick terminal diagnostics or headless test bench monitoring:

```bash
python app.py --cli --voltage 11.1 --current 6.0 --blades 2
```

---

## 📱 Connecting Micstream

1. **Install Micstream**:
   - Install the **Micstream** app on your Android or iOS smartphone.
   - Install the **Micstream Windows Client** from [micstream.io](https://micstream.io).
2. **Stream Phone Mic to PC**:
   - Connect both your phone and PC to the same Wi-Fi network (or via USB cable).
   - Open Micstream on your phone and tap **Connect**.
   - Your PC now receives high-definition phone microphone audio through the virtual driver `Microphone (Micstream Virtual Audio Device)`.
3. **In the Software**:
   - Open `python app.py`.
   - The app will automatically highlight and select `Microphone (Micstream Virtual Audio Device)`.
   - Click **▶ Start Audio Capture**.
   - Place your phone microphone roughly 15 to 30 cm safely to the side of your motor/propeller test bench.

---

## ⚙️ Propeller Presets & Custom Configuration

Presets are available for common drone propellers:
- **1045**: 10x4.5 2-blade ($C_T = 0.112$, $C_P = 0.048$)
- **9045**: 9x4.5 2-blade ($C_T = 0.108$, $C_P = 0.046$)
- **8045**: 8x4.5 2-blade ($C_T = 0.105$, $C_P = 0.044$)
- **5045**: 5x4.5 2-blade ($C_T = 0.115$, $C_P = 0.052$)
- **5045x3**: 5x4.5 3-blade ($C_T = 0.138$, $C_P = 0.068$)
- **6040, 7040, 1147, 1245...**

Selecting **"Custom Propeller..."** allows you to configure any custom diameter, pitch, and blade count, with aerodynamic coefficients auto-calculated via classical propeller regression.

---

## 📊 Data Logging & Bench Calibration

- Click **⏺ Start CSV Logging** during bench testing.
- Telemetry samples are recorded at 25 Hz to `logs/bldc_telemetry_YYYYMMDD_HHMMSS.csv` with:
  - Timestamp, Elapsed Seconds, Voltage ($V$), Current ($A$), Power ($W$), Acoustic RPM, Thrust ($g$, $N$), Specific Thrust ($g/W$), Audio SNR ($dB$), and Propeller type.
- The `core.calibration.ThrustCalibrator` utility allows least-squares fitting of custom $C_T$ curves against physical digital scale / load cell measurements.

---

## 🧪 Running Automated Tests

Run the test suite:

```bash
python -m unittest discover tests
```
