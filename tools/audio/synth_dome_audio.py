"""Deterministic spatialized audio synthesizer for the automated lunar pad clamshell dome.

Generates 4 compact mono PCM16 48 kHz WAVs into assets/audio/dome/ (total < 500 KB) plus manifest.json:
  - dome_warning.wav     (1.05 s) Dual-tone aerospace airlock/pad warning chime + relay click
  - dome_drive_loop.wav  (1.60 s) Seamless looping hydraulic servo + geared trunnion rumble
  - dome_vent.wav        (1.20 s) Pressurized cabin depressurization valve burst + turbulent gas hiss
  - dome_seal.wav        (0.65 s) Heavy armored titanium latch clunk + pneumatic clamp lock

Pure numpy + stdlib wave; zero external downloads or runtime dependencies.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import wave
import numpy as np

RATE = 48000
REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "assets" / "audio" / "dome"


def fft_band(x: np.ndarray, lo_hz: float, hi_hz: float) -> np.ndarray:
    """Smooth-skirt zero-phase FFT bandpass filter."""
    n = len(x)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / RATE)
    gain = np.ones_like(freqs)
    if lo_hz > 0.0:
        gain *= 1.0 / np.sqrt(1.0 + (lo_hz / np.maximum(freqs, 1e-3)) ** 4)
    if hi_hz < RATE * 0.5:
        gain *= 1.0 / np.sqrt(1.0 + (freqs / max(hi_hz, 1.0)) ** 4)
    return np.fft.irfft(spec * gain, n=n)


def soft_limit(x: np.ndarray, drive: float = 1.15) -> np.ndarray:
    return np.tanh(x * drive) / math.tanh(drive)


def normalize_peak(x: np.ndarray, peak: float = 0.88) -> np.ndarray:
    m = float(np.max(np.abs(x)))
    if m < 1e-9:
        return x
    return x * (peak / m)


def edge_fade(x: np.ndarray, attack_ms: float = 4.0, release_ms: float = 12.0) -> np.ndarray:
    out = x.copy()
    na = min(len(out) // 4, int(round(RATE * attack_ms * 0.001)))
    nr = min(len(out) // 3, int(round(RATE * release_ms * 0.001)))
    if na > 1:
        out[:na] *= 0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, na))
    if nr > 1:
        out[-nr:] *= 0.5 + 0.5 * np.cos(np.linspace(0.0, math.pi, nr))
    return out


def synth_warning(rng: np.random.Generator) -> np.ndarray:
    """1.05 s crisp aerospace pad-dome warning klaxon/chime (dual clean pulses + casing resonance)."""
    dur = 1.05
    n = int(round(RATE * dur))
    t = np.arange(n, dtype=np.float64) / RATE
    out = np.zeros(n, dtype=np.float64)

    # Initial crisp solenoid contactor click at t = 0.015 s
    t_click = np.maximum(t - 0.015, 0.0)
    mask_c = t >= 0.015
    click_noise = fft_band(rng.standard_normal(n), 1400.0, 6200.0)
    out += mask_c * (
        0.24 * np.sin(2.0 * math.pi * 2450.0 * t_click) * np.exp(-t_click * 140.0)
        + 0.16 * click_noise * np.exp(-t_click * 190.0)
    )

    # Two distinct clean aerospace telemetry warning pulses (D5 -> A5 -> harmonic halo)
    pulses = [
        (0.04, 0.34, 784.0, 1174.66),
        (0.46, 0.48, 784.0, 1174.66),
    ]
    for t0, plen, f_lo, f_hi in pulses:
        u = (t - t0) / plen
        active = (t >= t0) & (t < t0 + plen)
        tau = np.maximum(t - t0, 0.0)
        # Smooth bell-chime attack & decay with subtle downward tail
        env = np.where(
            active,
            (1.0 - np.exp(-tau * 180.0)) * np.exp(-tau * 4.4) * np.clip((t0 + plen - t) / 0.04, 0.0, 1.0),
            0.0,
        )
        # Tone 1 (first half) -> Tone 2 (second half) crossfade inside each double-beep
        hi_mix = 1.0 / (1.0 + np.exp(-(tau - 0.14) * 90.0))
        tone_lo = (
            0.62 * np.sin(2.0 * math.pi * f_lo * tau)
            + 0.24 * np.sin(2.0 * math.pi * (f_lo * 2.0) * tau) * np.exp(-tau * 7.5)
            + 0.10 * np.sin(2.0 * math.pi * (f_lo * 3.01) * tau) * np.exp(-tau * 14.0)
        )
        tone_hi = (
            0.58 * np.sin(2.0 * math.pi * f_hi * tau)
            + 0.22 * np.sin(2.0 * math.pi * (f_hi * 2.0) * tau) * np.exp(-tau * 8.5)
            + 0.09 * np.sin(2.0 * math.pi * (f_hi * 2.99) * tau) * np.exp(-tau * 15.0)
        )
        # Subtle metallic PA horn body resonance around 392 Hz
        horn = 0.12 * np.sin(2.0 * math.pi * 392.0 * tau) * np.exp(-tau * 6.0)
        out += env * ((1.0 - hi_mix) * tone_lo + hi_mix * tone_hi + horn)

    # Short soft acoustic bay tail
    tail = fft_band(out, 280.0, 4200.0)
    delay = int(0.042 * RATE)
    out[delay:] += 0.18 * tail[:-delay]
    return normalize_peak(edge_fade(soft_limit(out, 1.1), 2.0, 25.0), 0.86)


def synth_drive_loop(rng: np.random.Generator) -> np.ndarray:
    """1.60 s seamless periodic hydraulic trunnion drive + geared roller-track loop."""
    dur = 1.60
    n = int(round(RATE * dur))
    t = np.arange(n, dtype=np.float64) / RATE
    f_fund = 1.0 / dur  # 0.625 Hz exact integer-cycle grid for 0-click looping

    def periodic_noise(lo_hz: float, hi_hz: float) -> np.ndarray:
        # Random-phase frequency-domain synthesis guarantees 100% exact circular wrap!
        freqs = np.fft.rfftfreq(n, 1.0 / RATE)
        mag = np.ones_like(freqs)
        if lo_hz > 0.0:
            mag *= 1.0 / np.sqrt(1.0 + (lo_hz / np.maximum(freqs, 1e-3)) ** 4)
        if hi_hz < RATE * 0.5:
            mag *= 1.0 / np.sqrt(1.0 + (freqs / max(hi_hz, 1.0)) ** 4)
        mag[0] = 0.0
        phases = rng.uniform(0.0, 2.0 * math.pi, len(freqs))
        phases[-1] = 0.0
        spec = mag * np.exp(1j * phases)
        sig = np.fft.irfft(spec, n=n)
        return sig / max(float(np.std(sig)), 1e-9)

    # Slow hydraulic load pulse (2 cycles per 1.6 s = 1.25 Hz) + roller-track rhythm (6 cycles = 3.75 Hz)
    load_mod = 0.82 + 0.18 * np.sin(2.0 * math.pi * (2.0 * f_fund) * t + 0.4)
    roller_mod = 0.86 + 0.14 * np.sin(2.0 * math.pi * (6.0 * f_fund) * t)

    # 1. Deep heavy structural motor & hydraulic pump rumble (35 - 110 Hz)
    rumble = periodic_noise(32.0, 125.0) * 0.42 * load_mod
    # Exact integer harmonics of f_fund = 0.625 Hz: 45 Hz (72), 90 Hz (144), 135 Hz (216), 225 Hz (360)
    hum = (
        0.24 * np.sin(2.0 * math.pi * (72 * f_fund) * t)
        + 0.16 * np.sin(2.0 * math.pi * (144 * f_fund) * t + 0.7)
        + 0.11 * np.sin(2.0 * math.pi * (216 * f_fund) * t + 1.3)
        + 0.06 * np.sin(2.0 * math.pi * (360 * f_fund) * t + 2.1)
    ) * load_mod

    # 2. Geared bearing-drum mesh whine & steel track bearing roll (260 - 1150 Hz)
    gear_bed = periodic_noise(220.0, 1150.0) * 0.16 * roller_mod
    gear_tone = (
        0.055 * np.sin(2.0 * math.pi * (460 * f_fund) * t)  # 287.5 Hz
        + 0.040 * np.sin(2.0 * math.pi * (920 * f_fund) * t + 0.9)  # 575.0 Hz
    ) * (0.75 + 0.25 * np.sin(2.0 * math.pi * (4.0 * f_fund) * t))

    # 3. Pressurized hydraulic fluid manifold hiss (1400 - 4600 Hz)
    fluid_hiss = periodic_noise(1350.0, 4800.0) * 0.055 * (0.85 + 0.15 * load_mod)

    out = rumble + hum + gear_bed + gear_tone + fluid_hiss
    out -= float(np.mean(out))
    return normalize_peak(soft_limit(out, 1.15), 0.82)


def synth_vent(rng: np.random.Generator) -> np.ndarray:
    """1.20 s pressurized dome depressurization valve burst & cooling gas jet into vacuum."""
    dur = 1.20
    n = int(round(RATE * dur))
    t = np.arange(n, dtype=np.float64) / RATE
    raw = rng.standard_normal(n)

    # 1. Sharp pneumatic dump-valve snap at t = 0.01 s
    tv = np.maximum(t - 0.01, 0.0)
    vmask = t >= 0.01
    valve_click = vmask * (
        0.48 * np.sin(2.0 * math.pi * 195.0 * tv) * np.exp(-tv * 52.0)
        + 0.34 * np.sin(2.0 * math.pi * 920.0 * tv) * np.exp(-tv * 115.0)
        + 0.26 * fft_band(raw, 1800.0, 7500.0) * np.exp(-tv * 95.0)
    )

    # 2. Multi-band decaying turbulent gas jet (high-pressure hiss -> lower-pressure woosh as air evacuates)
    attack = 1.0 - np.exp(-tv * 55.0)
    high_jet = fft_band(raw, 2200.0, 8800.0) * attack * np.exp(-tv * 2.9)
    mid_jet = fft_band(rng.standard_normal(n), 680.0, 2600.0) * attack * np.exp(-tv * 2.1)
    low_rush = fft_band(rng.standard_normal(n), 120.0, 620.0) * attack * np.exp(-tv * 1.65)

    # Subtle resonant nozzle whistle sweeping downward as pressure ratio falls (2800 -> 980 Hz)
    f_inst = 980.0 + 1820.0 * np.exp(-tv * 2.6)
    phase = 2.0 * math.pi * np.cumsum(f_inst) / RATE
    nozzle_whistle = 0.065 * np.sin(phase) * attack * np.exp(-tv * 3.4)

    # Soft flutter from high-velocity seam turbulence
    flutter = 0.88 + 0.12 * fft_band(rng.standard_normal(n), 6.0, 32.0)
    flutter = np.clip(flutter, 0.65, 1.15)

    out = valve_click + vmask * (0.48 * high_jet + 0.56 * mid_jet + 0.42 * low_rush + nozzle_whistle) * flutter
    return normalize_peak(edge_fade(soft_limit(out, 1.25), 2.0, 65.0), 0.88)


def synth_seal(rng: np.random.Generator) -> np.ndarray:
    """0.65 s heavy armored titanium clamshell seating thud + triple dog-clamp pneumatic lock."""
    dur = 0.65
    n = int(round(RATE * dur))
    t = np.arange(n, dtype=np.float64) / RATE
    raw = rng.standard_normal(n)

    # 1. Massive armored shell seating thud against foot-ring seal at t = 0.015 s
    t0 = np.maximum(t - 0.015, 0.0)
    m0 = t >= 0.015
    thud_f = 54.0 + 52.0 * np.exp(-t0 * 48.0)
    thud_ph = 2.0 * math.pi * np.cumsum(thud_f) / RATE
    frame_thud = m0 * (
        0.72 * np.sin(thud_ph) * np.exp(-t0 * 14.5)
        + 0.36 * np.sin(2.0 * math.pi * 142.0 * t0) * np.exp(-t0 * 24.0)
        + 0.22 * np.sin(2.0 * math.pi * 318.0 * t0) * np.exp(-t0 * 38.0)
        + 0.25 * fft_band(raw, 80.0, 480.0) * np.exp(-t0 * 28.0)
    )

    # 2. Sequential heavy titanium dog-clamp latches engaging (0.14 s, 0.22 s, 0.30 s)
    clamps = np.zeros(n, dtype=np.float64)
    for idx, tc in enumerate((0.14, 0.225, 0.305)):
        dt = np.maximum(t - tc, 0.0)
        mc = t >= tc
        scale = 0.52 + 0.14 * idx
        f_base = 620.0 + 135.0 * idx
        clamps += mc * scale * (
            0.42 * np.sin(2.0 * math.pi * f_base * dt) * np.exp(-dt * 75.0)
            + 0.30 * np.sin(2.0 * math.pi * (f_base * 2.17) * dt) * np.exp(-dt * 120.0)
            + 0.26 * np.sin(2.0 * math.pi * 128.0 * dt) * np.exp(-dt * 32.0)
            + 0.22 * fft_band(rng.standard_normal(n), 900.0, 4200.0) * np.exp(-dt * 105.0)
        )

    # 3. Brief clean pneumatic seal pressure equalize puff (0.36 .. 0.62 s)
    tp = np.maximum(t - 0.35, 0.0)
    mp = t >= 0.35
    puff = mp * fft_band(rng.standard_normal(n), 1100.0, 5200.0) * (1.0 - np.exp(-tp * 60.0)) * np.exp(-tp * 10.5) * 0.24

    out = frame_thud + clamps + puff
    return normalize_peak(edge_fade(soft_limit(out, 1.25), 2.0, 35.0), 0.90)


def write_wav(path: Path, samples: np.ndarray) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())
    raw = path.read_bytes()
    rms = float(np.sqrt(np.mean(samples * samples)))
    peak = float(np.max(np.abs(samples)))
    return {
        "file": path.name,
        "bytes": len(raw),
        "frames": int(len(samples)),
        "duration_s": round(len(samples) / RATE, 3),
        "rms": round(rms, 4),
        "peak": round(peak, 4),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    out_dir = args.out.resolve()
    rng = np.random.default_rng(2026121901)

    clips = [
        ("dome_warning.wav", synth_warning(rng)),
        ("dome_drive_loop.wav", synth_drive_loop(rng)),
        ("dome_vent.wav", synth_vent(rng)),
        ("dome_seal.wav", synth_seal(rng)),
    ]
    manifest = {"sample_rate": RATE, "channels": 1, "bits": 16, "clips": []}
    total_bytes = 0
    for name, samples in clips:
        info = write_wav(out_dir / name, samples)
        total_bytes += info["bytes"]
        manifest["clips"].append(info)
        print(f"Wrote {name}: {info['bytes']} B ({info['duration_s']} s, rms={info['rms']}, peak={info['peak']})")
    manifest["total_bytes"] = total_bytes
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    print(f"Total dome audio bank: {total_bytes} bytes ({total_bytes / 1024.0:.1f} KB)")
    if total_bytes >= 500 * 1024:
        raise SystemExit(f"ERROR: Dome WAV total ({total_bytes} B) exceeds 500 KB budget!")


if __name__ == "__main__":
    main()
