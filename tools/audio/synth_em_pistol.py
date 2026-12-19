"""Deterministic grounded electromagnetic (EM) coilgun pistol audio synthesizer.

Generates 21 mono PCM16 48 kHz WAVs into assets/audio/weapon/ plus manifest.json:
  - em_shot_air_0..3.wav   (exterior coil-discharge snap + supersonic crack + chest punch)
  - em_shot_mech_0..3.wav  (structure-borne grip thud + CNC titanium slide clack + subtle capacitor recharge)
  - em_equip.wav, em_stow.wav, em_dryfire.wav, em_reload.wav, em_ads.wav
  - em_hit_metal_0..1.wav, em_hit_stone_0..1.wav, em_hit_dirt.wav, em_hit_wood.wav,
    em_hit_water.wav, em_ricochet.wav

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
OUT_DIR = REPO / "assets" / "audio" / "weapon"


def _biquad(x: np.ndarray, b0: float, b1: float, b2: float, a1: float, a2: float) -> np.ndarray:
    """Direct-form II transposed biquad filter via vectorized FFT/FIR or exact recurrence."""
    # Exact IIR recurrence in Python float64 is ~3 ms for 20k samples; use scipy-free exact C-speed
    # frequency-domain response for zero-phase-free causal minimum-phase? No: exact recursive loop on
    # short 0.14-1.25 s clips is fast enough? 60k samples in pure Python loop takes ~35 ms each (~0.5 s total).
    y = np.empty_like(x, dtype=np.float64)
    z1 = 0.0
    z2 = 0.0
    for i in range(len(x)):
        xi = float(x[i])
        yi = b0 * xi + z1
        z1 = b1 * xi - a1 * yi + z2
        z2 = b2 * xi - a2 * yi
        y[i] = yi
    return y


def _biquad_coeffs(kind: str, fc: float, q: float = 0.7071):
    fc = max(10.0, min(fc, RATE * 0.48))
    w0 = 2.0 * math.pi * fc / RATE
    c = math.cos(w0)
    s = math.sin(w0)
    alpha = s / (2.0 * max(q, 0.05))
    if kind == "lp":
        b0 = (1.0 - c) * 0.5
        b1 = 1.0 - c
        b2 = (1.0 - c) * 0.5
    elif kind == "hp":
        b0 = (1.0 + c) * 0.5
        b1 = -(1.0 + c)
        b2 = (1.0 + c) * 0.5
    elif kind == "bp":
        b0 = s * 0.5
        b1 = 0.0
        b2 = -s * 0.5
    else:
        raise ValueError(kind)
    a0 = 1.0 + alpha
    return b0 / a0, b1 / a0, b2 / a0, (-2.0 * c) / a0, (1.0 - alpha) / a0


def lp(x: np.ndarray, fc: float, q: float = 0.7071) -> np.ndarray:
    return _biquad(x, *_biquad_coeffs("lp", fc, q))


def hp(x: np.ndarray, fc: float, q: float = 0.7071) -> np.ndarray:
    return _biquad(x, *_biquad_coeffs("hp", fc, q))


def bp(x: np.ndarray, fc: float, q: float = 1.2) -> np.ndarray:
    return _biquad(x, *_biquad_coeffs("bp", fc, q))


def fft_band(x: np.ndarray, lo_hz: float, hi_hz: float) -> np.ndarray:
    """Fast smooth-skirt FFT bandpass for noise beds and tails."""
    n = len(x)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / RATE)
    gain = np.ones_like(freqs)
    if lo_hz > 0.0:
        gain *= 1.0 / np.sqrt(1.0 + (lo_hz / np.maximum(freqs, 1e-3)) ** 4)
    if hi_hz < RATE * 0.5:
        gain *= 1.0 / np.sqrt(1.0 + (freqs / max(hi_hz, 1.0)) ** 4)
    return np.fft.irfft(spec * gain, n=n)


def sweep_sine(t: np.ndarray, f_start: float, f_end: float, tau: float, phase0: float = 0.0) -> np.ndarray:
    """Exponential frequency sweep f(t) = f_end + (f_start - f_end) * exp(-t / tau)."""
    integral = f_end * t + (f_start - f_end) * tau * (1.0 - np.exp(-t / max(tau, 1e-5)))
    return np.sin(2.0 * math.pi * integral + phase0)


def linear_sweep(t: np.ndarray, f0: float, f1: float, dur: float, phase0: float = 0.0) -> np.ndarray:
    u = np.clip(t / max(dur, 1e-5), 0.0, 1.0)
    integral = f0 * t + 0.5 * (f1 - f0) * dur * (u * u)
    return np.sin(2.0 * math.pi * integral + phase0)


def metal_modes(t: np.ndarray, modes, rng: np.random.Generator) -> np.ndarray:
    out = np.zeros_like(t)
    for hz, decay_ms, amp in modes:
        ph = rng.uniform(0.0, 2.0 * math.pi)
        out += amp * np.sin(2.0 * math.pi * hz * t + ph) * np.exp(-t / (decay_ms * 0.001))
    return out


def add_at(dst: np.ndarray, t0_s: float, src: np.ndarray, gain: float = 1.0) -> None:
    i0 = int(round(t0_s * RATE))
    if i0 >= len(dst):
        return
    src_start = 0
    if i0 < 0:
        src_start = -i0
        i0 = 0
    n = min(len(dst) - i0, len(src) - src_start)
    if n > 0:
        dst[i0:i0 + n] += src[src_start:src_start + n] * gain


def polish(x: np.ndarray, target_peak: float = 0.86, fade_in_ms: float = 0.4, fade_out_ms: float = 18.0) -> np.ndarray:
    x = x - np.mean(x)
    x = hp(x, 38.0, 0.7071)
    n = len(x)
    fi = max(1, int(round(fade_in_ms * 0.001 * RATE)))
    fo = max(1, int(round(fade_out_ms * 0.001 * RATE)))
    if fi < n:
        x[:fi] *= np.linspace(0.0, 1.0, fi)
    if fo < n:
        x[-fo:] *= np.linspace(1.0, 0.0, fo) ** 1.5
    pk = float(np.max(np.abs(x)))
    if pk > 1e-9:
        x = x * (target_peak / pk)
    return np.clip(x, -1.0, 1.0)


def synth_shot_air(variant: int) -> np.ndarray:
    """Exterior electromagnetic coil-discharge snap + Mach 2.8 supersonic crack + punchy chest thump."""
    rng = np.random.default_rng(0xE10100 + variant * 7919)
    dur = 0.46
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float64) / RATE
    det = 1.0 + (variant - 1.5) * 0.032

    # 1. Razor-sharp coil-discharge electric arc snap (0..9 ms, zero descending laser pew!).
    raw_arc = rng.standard_normal(n)
    arc_env = np.exp(-t / 0.0028) + 0.35 * np.exp(-t / 0.0085)
    arc_burst = (
        fft_band(raw_arc, 2400 * det, 11500) * 0.95
        + fft_band(rng.standard_normal(n), 4600 * det, 14500) * 0.65
    ) * arc_env
    # Tiny micro-filament crackle spikes in first 12 ms
    crackle = np.zeros(n)
    for k in range(5):
        tk = 0.0006 + k * 0.0016 + rng.uniform(0.0, 0.0010)
        idx = int(tk * RATE)
        if idx < n - 8:
            crackle[idx:idx + 4] += rng.choice([-1.0, 1.0]) * np.array([1.0, -0.7, 0.35, -0.15]) * (0.42 * (0.78 ** k))
    arc_layer = arc_burst * 0.95 + fft_band(crackle, 1800, 14000) * 0.70

    # 2. Supersonic ballistic N-wave pressure shock (0.6..32 ms)
    t_s = np.maximum(t - 0.0005, 0.0)
    active_s = (t >= 0.0005).astype(np.float64)
    # Friedlander-like asymmetric shock: violent compression then crisp rarefaction
    nwave = active_s * (1.0 - t_s / 0.0019) * np.exp(-t_s / 0.0024)
    whip_noise = fft_band(rng.standard_normal(n), 850 * det, 10500) * np.exp(-t_s / 0.0155) * active_s
    crack_layer = nwave * 0.75 + whip_noise * 0.85

    # 3. Punchy mid-low electromagnetic/kinetic chest thump (58-175 Hz, tight & physical)
    thump = (
        0.92 * sweep_sine(t, 165.0 * det, 56.0 * det, 0.017, rng.uniform(0.0, 0.4)) * np.exp(-t / 0.044)
        + 0.42 * sweep_sine(t, 340.0 * det, 118.0 * det, 0.011, rng.uniform(0.0, 0.6)) * np.exp(-t / 0.022)
        + 0.32 * fft_band(rng.standard_normal(n), 70, 320) * np.exp(-t / 0.036)
    )

    # 4. Crisp dry exterior atmospheric tail (frequency-darkening air decay, clean for indoor room reverb)
    tail_raw = rng.standard_normal(n)
    tail_hi = fft_band(tail_raw, 900, 4600) * np.exp(-np.maximum(t - 0.008, 0.0) / 0.052)
    tail_mid = fft_band(tail_raw, 260, 1450) * np.exp(-np.maximum(t - 0.012, 0.0) / 0.115)
    tail_lo = fft_band(tail_raw, 85, 420) * np.exp(-np.maximum(t - 0.016, 0.0) / 0.165)
    tail_gate = np.clip((t - 0.004) / 0.012, 0.0, 1.0)
    tail_layer = (0.30 * tail_hi + 0.24 * tail_mid + 0.16 * tail_lo) * tail_gate

    mix = 1.05 * arc_layer + 1.10 * crack_layer + 1.15 * thump + 0.65 * tail_layer
    # Analog-style gentle transient saturation glues the snap and punch
    mix = np.tanh(mix * 1.45) / np.tanh(1.45)
    return polish(mix, target_peak=0.88, fade_in_ms=0.25, fade_out_ms=32.0)


def synth_shot_mech(variant: int) -> np.ndarray:
    """Structure-borne rail kick + CNC titanium slide clack + subtle capacitor recharge whine."""
    rng = np.random.default_rng(0xE10200 + variant * 6151)
    dur = 0.34
    n = int(RATE * dur)
    t = np.arange(n, dtype=np.float64) / RATE
    det = 1.0 + (variant - 1.5) * 0.026

    out = np.zeros(n, dtype=np.float64)

    # 1. Structure-borne grip thud (0..18 ms): feels tactile even in lunar vacuum!
    grip = (
        0.85 * sweep_sine(t, 210.0 * det, 88.0 * det, 0.012, 0.0) * np.exp(-t / 0.024)
        + 0.45 * metal_modes(t, [(390 * det, 11.0, 0.7), (780 * det, 7.5, 0.45)], rng)
        + 0.35 * fft_band(rng.standard_normal(n), 180, 950) * np.exp(-t / 0.010)
    )
    out += grip * 0.95

    # 2. Rearward titanium slide stop impact at t = 15..20 ms
    t_back = 0.016 + rng.uniform(-0.0015, 0.0015)
    nb = int(RATE * 0.045)
    tb = np.arange(nb, dtype=np.float64) / RATE
    slide_back = (
        metal_modes(tb, [
            (1360 * det, 6.5, 0.55),
            (2920 * det, 5.2, 0.48),
            (5480 * det, 3.6, 0.36),
            (7900 * det, 2.4, 0.20),
        ], rng)
        + fft_band(rng.standard_normal(nb), 1600, 9500) * np.exp(-tb / 0.0038) * 0.55
    )
    add_at(out, t_back, slide_back, 0.78)

    # 3. Forward slide return-to-battery lock clack at t = 52..58 ms
    t_fwd = 0.054 + rng.uniform(-0.0025, 0.0025)
    nf = int(RATE * 0.055)
    tf = np.arange(nf, dtype=np.float64) / RATE
    slide_fwd = (
        metal_modes(tf, [
            (1140 * det, 7.5, 0.60),
            (2420 * det, 5.5, 0.50),
            (4680 * det, 3.8, 0.34),
            (6950 * det, 2.5, 0.18),
        ], rng)
        + 0.38 * np.sin(2.0 * math.pi * 260 * det * tf) * np.exp(-tf / 0.008)
        + fft_band(rng.standard_normal(nf), 1200, 8200) * np.exp(-tf / 0.0042) * 0.48
    )
    add_at(out, t_fwd, slide_fwd, 0.64)

    # 4. Grounded high-voltage capacitor recharge whine (58..240 ms, subtle -19..-21 dB!)
    t_chg0 = 0.058
    chg_dur = 0.185
    nc = int(RATE * chg_dur)
    tc = np.arange(nc, dtype=np.float64) / RATE
    u = tc / chg_dur
    # Smooth rise + gentle asymptotic pitch curve (like a real photoflash/industrial capacitor bank)
    f_inst = (1620.0 + 2180.0 * (1.0 - np.exp(-2.8 * u))) * det
    phase = 2.0 * math.pi * np.cumsum(f_inst) / RATE
    ripple = 0.90 + 0.10 * np.sin(2.0 * math.pi * 195.0 * tc)
    env_c = np.sin(math.pi * np.clip(u / 0.14, 0.0, 0.5)) * (1.0 - np.clip((u - 0.84) / 0.16, 0.0, 1.0)) ** 1.4
    whine = (np.sin(phase) * 0.78 + np.sin(2.0 * phase) * 0.18 + np.sin(3.0 * phase) * 0.05) * ripple * env_c
    # Soft micro-relay latch tick when capacitor finishes charging
    add_at(out, t_chg0, whine, 0.095)
    ntk = int(RATE * 0.012)
    ttk = np.arange(ntk, dtype=np.float64) / RATE
    tick = metal_modes(ttk, [(4100 * det, 2.2, 0.5), (6800 * det, 1.5, 0.3)], rng)
    add_at(out, t_chg0 + chg_dur - 0.006, tick, 0.085)

    out = np.tanh(out * 1.15) / np.tanh(1.15)
    return polish(out, target_peak=0.80, fade_in_ms=0.25, fade_out_ms=22.0)


def synth_equip() -> np.ndarray:
    """Holster latch click + matte polymer/Ti draw + crisp coil arming lock."""
    rng = np.random.default_rng(0xE10301)
    dur = 0.42
    n = int(RATE * dur)
    out = np.zeros(n, dtype=np.float64)

    # Retention latch click (0.00 s)
    n1 = int(RATE * 0.035)
    t1 = np.arange(n1) / RATE
    latch = (
        metal_modes(t1, [(1820, 4.5, 0.55), (4180, 3.2, 0.45), (6900, 2.0, 0.25)], rng)
        + fft_band(rng.standard_normal(n1), 1500, 7500) * np.exp(-t1 / 0.0035) * 0.45
    )
    add_at(out, 0.004, latch, 0.72)

    # Dry holster slide brush (0.03..0.17 s)
    n2 = int(RATE * 0.15)
    t2 = np.arange(n2) / RATE
    brush = fft_band(rng.standard_normal(n2), 750, 3400) * np.sin(math.pi * t2 / 0.15) ** 1.3
    add_at(out, 0.025, brush, 0.28)

    # Mechanical ready-seat click (0.19 s) + short understated coil arming hum (0.20..0.37 s)
    n3 = int(RATE * 0.045)
    t3 = np.arange(n3) / RATE
    seat = (
        0.50 * np.sin(2.0 * math.pi * 225 * t3) * np.exp(-t3 / 0.011)
        + metal_modes(t3, [(1320, 6.5, 0.65), (2760, 4.5, 0.48), (5200, 3.0, 0.30)], rng)
    )
    add_at(out, 0.185, seat, 0.78)

    n4 = int(RATE * 0.17)
    t4 = np.arange(n4) / RATE
    u = t4 / 0.17
    f_arm = 980.0 + 1420.0 * (1.0 - np.exp(-3.1 * u))
    ph = 2.0 * math.pi * np.cumsum(f_arm) / RATE
    env4 = np.sin(math.pi * u) ** 0.8
    hum = (np.sin(ph) * 0.8 + np.sin(2.0 * ph) * 0.18) * env4
    add_at(out, 0.205, hum, 0.085)

    return polish(out, target_peak=0.72, fade_in_ms=0.5, fade_out_ms=20.0)


def synth_stow() -> np.ndarray:
    """Capacitor bleed-down + dry holster slide + positive magnetic holster lock clack."""
    rng = np.random.default_rng(0xE10302)
    dur = 0.34
    n = int(RATE * dur)
    out = np.zeros(n, dtype=np.float64)

    # Soft capacitor power-down (0.01..0.15 s)
    n1 = int(RATE * 0.14)
    t1 = np.arange(n1) / RATE
    u = t1 / 0.14
    f_dn = 2150.0 * np.exp(-1.1 * u)
    ph = 2.0 * math.pi * np.cumsum(f_dn) / RATE
    add_at(out, 0.01, np.sin(ph) * np.sin(math.pi * u), 0.075)

    # Dry slide into holster (0.04..0.20 s)
    n2 = int(RATE * 0.16)
    t2 = np.arange(n2) / RATE
    brush = fft_band(rng.standard_normal(n2), 620, 2800) * np.sin(math.pi * t2 / 0.16) ** 1.4
    add_at(out, 0.04, brush, 0.26)

    # Positive holster retention lock clack (0.205 s)
    n3 = int(RATE * 0.06)
    t3 = np.arange(n3) / RATE
    clack = (
        0.62 * np.sin(2.0 * math.pi * 215 * t3) * np.exp(-t3 / 0.014)
        + metal_modes(t3, [(1540, 6.0, 0.62), (3480, 4.0, 0.42), (6100, 2.5, 0.22)], rng)
        + fft_band(rng.standard_normal(n3), 900, 5200) * np.exp(-t3 / 0.005) * 0.40
    )
    add_at(out, 0.205, clack, 0.85)

    return polish(out, target_peak=0.70, fade_in_ms=0.5, fade_out_ms=20.0)


def synth_dryfire() -> np.ndarray:
    """Crisp mechanical trigger sear snap + uncharged solenoid tick."""
    rng = np.random.default_rng(0xE10303)
    dur = 0.14
    n = int(RATE * dur)
    out = np.zeros(n, dtype=np.float64)

    n1 = int(RATE * 0.03)
    t1 = np.arange(n1) / RATE
    sear = (
        metal_modes(t1, [(2240, 3.4, 0.65), (5120, 2.2, 0.55), (8400, 1.5, 0.28)], rng)
        + fft_band(rng.standard_normal(n1), 2200, 11000) * np.exp(-t1 / 0.0022) * 0.55
    )
    add_at(out, 0.002, sear, 0.90)

    n2 = int(RATE * 0.035)
    t2 = np.arange(n2) / RATE
    solenoid = (
        0.48 * np.sin(2.0 * math.pi * 640 * t2) * np.exp(-t2 / 0.0055)
        + metal_modes(t2, [(1480, 4.2, 0.40), (3150, 2.8, 0.25)], rng)
    )
    add_at(out, 0.013, solenoid, 0.52)

    return polish(out, target_peak=0.66, fade_in_ms=0.2, fade_out_ms=15.0)


def synth_reload() -> np.ndarray:
    """1.25 s reload sequence synced to EmPistolState milestones:
    0.00s latch -> 0.15s eject -> 0.58s magnetic cell seat -> 0.85s slide rack + capacitor charge."""
    rng = np.random.default_rng(0xE10304)
    dur = 1.25
    n = int(RATE * dur)
    out = np.zeros(n, dtype=np.float64)

    # 0.00s: Mag-release latch click
    n0 = int(RATE * 0.04)
    t0 = np.arange(n0) / RATE
    latch = (
        metal_modes(t0, [(2380, 4.2, 0.62), (5240, 2.8, 0.45)], rng)
        + fft_band(rng.standard_normal(n0), 1800, 8800) * np.exp(-t0 / 0.003) * 0.42
    )
    add_at(out, 0.005, latch, 0.72)

    # 0.14..0.34s: Spent cell sliding out of machined magwell
    n1 = int(RATE * 0.20)
    t1 = np.arange(n1) / RATE
    eject = (
        fft_band(rng.standard_normal(n1), 950, 4200) * np.sin(math.pi * t1 / 0.20) ** 1.1 * 0.34
        + metal_modes(t1, [(1680, 12.0, 0.18), (3320, 7.0, 0.12)], rng) * 0.5
    )
    add_at(out, 0.14, eject, 0.68)

    # 0.52..0.60s: Fresh EM cell guided into magwell
    n2 = int(RATE * 0.09)
    t2 = np.arange(n2) / RATE
    guide = fft_band(rng.standard_normal(n2), 800, 3200) * np.sin(math.pi * t2 / 0.09)
    add_at(out, 0.50, guide, 0.22)

    # 0.58s: Positive magnetic EM cell seat CLUNK + catch lock
    n3 = int(RATE * 0.08)
    t3 = np.arange(n3) / RATE
    seat = (
        0.82 * sweep_sine(t3, 195.0, 110.0, 0.014) * np.exp(-t3 / 0.022)
        + metal_modes(t3, [(1280, 7.5, 0.58), (2640, 5.2, 0.46), (4920, 3.2, 0.30)], rng)
        + fft_band(rng.standard_normal(n3), 850, 5800) * np.exp(-t3 / 0.0055) * 0.48
    )
    add_at(out, 0.58, seat, 0.92)

    # 0.85s: Crisp CNC titanium slide-release rack forward
    n4 = int(RATE * 0.085)
    t4 = np.arange(n4) / RATE
    rack = (
        0.65 * sweep_sine(t4, 290.0, 135.0, 0.011) * np.exp(-t4 / 0.016)
        + metal_modes(t4, [(1180, 8.5, 0.68), (2510, 6.2, 0.58), (4840, 4.0, 0.42), (7400, 2.5, 0.24)], rng)
        + fft_band(rng.standard_normal(n4), 1400, 9500) * np.exp(-t4 / 0.0045) * 0.55
    )
    add_at(out, 0.85, rack, 0.96)
    # Tight secondary lock-up detent 26 ms later
    add_at(out, 0.876, rack[:int(RATE * 0.04)], 0.36)

    # 0.87..1.18s: Full-bank capacitor arming sweep + delicate ready tick
    nc = int(RATE * 0.31)
    tc = np.arange(nc) / RATE
    uc = tc / 0.31
    f_chg = 1220.0 + 2350.0 * (1.0 - np.exp(-2.6 * uc))
    ph = 2.0 * math.pi * np.cumsum(f_chg) / RATE
    envc = np.sin(math.pi * np.clip(uc / 0.12, 0.0, 0.5)) * (1.0 - np.clip((uc - 0.88) / 0.12, 0.0, 1.0)) ** 1.4
    chg = (0.78 * np.sin(ph) + 0.18 * np.sin(2.0 * ph) + 0.05 * np.sin(3.0 * ph)) * envc
    add_at(out, 0.87, chg, 0.11)
    ntk = int(RATE * 0.018)
    ttk = np.arange(ntk) / RATE
    add_at(out, 1.165, metal_modes(ttk, [(3600, 3.0, 0.55), (5400, 2.0, 0.35)], rng), 0.12)

    return polish(out, target_peak=0.82, fade_in_ms=0.5, fade_out_ms=25.0)


def synth_ads() -> np.ndarray:
    """Ultra-subtle soft tactical grip/cloth settle when raising to iron sights."""
    rng = np.random.default_rng(0xE10305)
    dur = 0.16
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    cloth = fft_band(rng.standard_normal(n), 380, 1950) * (np.sin(math.pi * t / dur) ** 1.4)
    tick = np.zeros(n)
    nt = int(RATE * 0.025)
    tt = np.arange(nt) / RATE
    add_at(tick, 0.055, metal_modes(tt, [(1650, 3.5, 0.3), (3200, 2.2, 0.2)], rng), 0.25)
    return polish(cloth * 0.6 + tick, target_peak=0.30, fade_in_ms=4.0, fade_out_ms=20.0)


def synth_hit_metal(variant: int) -> np.ndarray:
    """High-velocity tungsten slug impacting metal hull/frame: sharp ping + hull ring."""
    rng = np.random.default_rng(0xE10400 + variant * 4093)
    dur = 0.36
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    det = 1.0 + (variant - 0.5) * 0.14

    snap = fft_band(rng.standard_normal(n), 1800, 13000) * np.exp(-t / 0.0045) * 0.90
    thump = sweep_sine(t, 240.0 * det, 115.0 * det, 0.018) * np.exp(-t / 0.028) * 0.65
    ring = metal_modes(t, [
        (1640 * det, 52.0, 0.52),
        (2490 * det, 44.0, 0.46),
        (3780 * det, 34.0, 0.38),
        (5820 * det, 22.0, 0.26),
        (8140 * det, 12.0, 0.16),
    ], rng)
    mix = np.tanh((snap + thump + ring * 0.95) * 1.25) / np.tanh(1.25)
    return polish(mix, target_peak=0.84, fade_in_ms=0.2, fade_out_ms=30.0)


def synth_hit_stone(variant: int) -> np.ndarray:
    """High-velocity kinetic concrete/rock crack + falling grit scatter."""
    rng = np.random.default_rng(0xE10500 + variant * 5113)
    dur = 0.30
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    det = 1.0 + (variant - 0.5) * 0.11

    crack = (
        fft_band(rng.standard_normal(n), 1100 * det, 11500) * np.exp(-t / 0.0075) * 1.0
        + fft_band(rng.standard_normal(n), 320 * det, 1750) * np.exp(-t / 0.024) * 0.80
        + sweep_sine(t, 280 * det, 95 * det, 0.015) * np.exp(-t / 0.022) * 0.55
    )
    out = crack.copy()
    # Scattered tiny stone chips/pebbles clicking down over 30..250 ms
    for k in range(10):
        tk = 0.028 + k * 0.020 + rng.uniform(0.0, 0.016)
        nk = int(RATE * 0.015)
        ttk = np.arange(nk) / RATE
        chip = fft_band(rng.standard_normal(nk), 2200, 9200) * np.exp(-ttk / 0.0022)
        add_at(out, tk, chip, rng.uniform(0.07, 0.20) * (0.86 ** k))
    out = np.tanh(out * 1.20) / np.tanh(1.20)
    return polish(out, target_peak=0.82, fade_in_ms=0.2, fade_out_ms=25.0)


def synth_hit_dirt() -> np.ndarray:
    """Punchy damped earth/grass/sand/snow thud + loose spray."""
    rng = np.random.default_rng(0xE10601)
    dur = 0.24
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    thud = (
        sweep_sine(t, 155.0, 52.0, 0.018) * np.exp(-t / 0.036) * 1.05
        + fft_band(rng.standard_normal(n), 90, 620) * np.exp(-t / 0.032) * 0.85
    )
    spray = fft_band(rng.standard_normal(n), 1300, 6400) * np.exp(-np.maximum(t - 0.004, 0.0) / 0.055) * 0.42
    mix = np.tanh((thud + spray) * 1.15) / np.tanh(1.15)
    return polish(mix, target_peak=0.78, fade_in_ms=0.3, fade_out_ms=25.0)


def synth_hit_wood() -> np.ndarray:
    """Sharp dry timber crack + hollow wood knock + brief splinter snap."""
    rng = np.random.default_rng(0xE10701)
    dur = 0.25
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    knock = metal_modes(t, [(285, 22.0, 0.72), (615, 15.0, 0.56), (1390, 9.5, 0.42)], rng)
    crack = fft_band(rng.standard_normal(n), 1200, 8200) * np.exp(-t / 0.009) * 0.85
    out = knock + crack
    for k in range(4):
        tk = 0.012 + k * 0.015 + rng.uniform(0.0, 0.008)
        nk = int(RATE * 0.014)
        ttk = np.arange(nk) / RATE
        splinter = fft_band(rng.standard_normal(nk), 1800, 7600) * np.exp(-ttk / 0.0026)
        add_at(out, tk, splinter, 0.28 * (0.75 ** k))
    out = np.tanh(out * 1.15) / np.tanh(1.15)
    return polish(out, target_peak=0.80, fade_in_ms=0.2, fade_out_ms=24.0)


def synth_hit_water() -> np.ndarray:
    """Supersonic water slap + resonant cavity plunge + falling droplet spray."""
    rng = np.random.default_rng(0xE10801)
    dur = 0.42
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    slap = fft_band(rng.standard_normal(n), 900, 9800) * np.exp(-t / 0.011) * 0.95
    plunge = (
        sweep_sine(t, 140.0, 390.0, 0.045) * np.exp(-t / 0.048) * 0.48
        + fft_band(rng.standard_normal(n), 220, 1200) * np.exp(-t / 0.075) * 0.68
    )
    spray_env = np.clip((t - 0.010) / 0.025, 0.0, 1.0) * np.exp(-np.maximum(t - 0.030, 0.0) / 0.120)
    spray = fft_band(rng.standard_normal(n), 2200, 11500) * spray_env * 0.52
    out = slap + plunge + spray
    # Scattered secondary water drops falling back (0.12..0.36 s)
    for k in range(7):
        tk = 0.11 + k * 0.035 + rng.uniform(0.0, 0.022)
        nk = int(RATE * 0.022)
        ttk = np.arange(nk) / RATE
        f0 = rng.uniform(480.0, 950.0)
        drop = sweep_sine(ttk, f0, f0 * 1.75, 0.012) * np.exp(-ttk / 0.005)
        add_at(out, tk, drop, rng.uniform(0.06, 0.14))
    out = np.tanh(out * 1.15) / np.tanh(1.15)
    return polish(out, target_peak=0.82, fade_in_ms=0.25, fade_out_ms=35.0)


def synth_ricochet() -> np.ndarray:
    """Grounded deflected high-velocity metal slug zing (grazing <17 deg impact)."""
    rng = np.random.default_rng(0xE10901)
    dur = 0.32
    n = int(RATE * dur)
    t = np.arange(n) / RATE

    # Initial grazing spark-ping
    ping = (
        metal_modes(t, [(2950, 12.0, 0.65), (4850, 8.0, 0.45), (7600, 4.5, 0.30)], rng)
        + fft_band(rng.standard_normal(n), 2400, 12500) * np.exp(-t / 0.004) * 0.65
    )
    # Tumbling Doppler-shifted deflected slug whine (4.3 kHz -> 1.15 kHz with 52 Hz spin AM)
    f_zing = 1120.0 + 3250.0 * np.exp(-t / 0.088)
    ph = 2.0 * math.pi * np.cumsum(f_zing) / RATE
    spin_am = 0.58 + 0.42 * np.sin(2.0 * math.pi * (46.0 + 18.0 * np.exp(-t / 0.10)) * t)
    zing_env = np.clip(t / 0.004, 0.0, 1.0) * np.exp(-t / 0.095)
    zing = (0.76 * np.sin(ph) + 0.24 * np.sin(2.01 * ph + 0.7)) * spin_am * zing_env
    mix = np.tanh((ping * 0.85 + zing * 0.78) * 1.18) / np.tanh(1.18)
    return polish(mix, target_peak=0.80, fade_in_ms=0.2, fade_out_ms=30.0)


def write_wav(path: Path, samples: np.ndarray) -> dict:
    pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    raw = pcm.tobytes()
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wf.writeframes(raw)
    data = path.read_bytes()
    rms = float(np.sqrt(np.mean(samples ** 2)))
    peak = float(np.max(np.abs(samples)))
    return {
        "file": path.name,
        "frames": int(len(samples)),
        "seconds": round(len(samples) / RATE, 4),
        "bytes": len(data),
        "peak": round(peak, 4),
        "rms": round(rms, 4),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def build_all(out_dir: Path, check_only: bool = False) -> int:
    clips = [
        ("em_shot_air_0.wav", synth_shot_air(0)),
        ("em_shot_air_1.wav", synth_shot_air(1)),
        ("em_shot_air_2.wav", synth_shot_air(2)),
        ("em_shot_air_3.wav", synth_shot_air(3)),
        ("em_shot_mech_0.wav", synth_shot_mech(0)),
        ("em_shot_mech_1.wav", synth_shot_mech(1)),
        ("em_shot_mech_2.wav", synth_shot_mech(2)),
        ("em_shot_mech_3.wav", synth_shot_mech(3)),
        ("em_equip.wav", synth_equip()),
        ("em_stow.wav", synth_stow()),
        ("em_dryfire.wav", synth_dryfire()),
        ("em_reload.wav", synth_reload()),
        ("em_ads.wav", synth_ads()),
        ("em_hit_metal_0.wav", synth_hit_metal(0)),
        ("em_hit_metal_1.wav", synth_hit_metal(1)),
        ("em_hit_stone_0.wav", synth_hit_stone(0)),
        ("em_hit_stone_1.wav", synth_hit_stone(1)),
        ("em_hit_dirt.wav", synth_hit_dirt()),
        ("em_hit_wood.wav", synth_hit_wood()),
        ("em_hit_water.wav", synth_hit_water()),
        ("em_ricochet.wav", synth_ricochet()),
    ]
    if check_only:
        manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
        for entry in manifest["clips"]:
            p = out_dir / entry["file"]
            if not p.exists():
                raise FileNotFoundError(p)
            got = hashlib.sha256(p.read_bytes()).hexdigest()
            if got != entry["sha256"]:
                raise ValueError(f"Hash mismatch for {entry['file']}: {got} != {entry['sha256']}")
        print(f"OK: verified {len(manifest['clips'])} weapon WAVs in {out_dir}")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    total_bytes = 0
    for name, samples in clips:
        assert np.all(np.isfinite(samples)), f"Non-finite samples in {name}"
        info = write_wav(out_dir / name, samples)
        entries.append(info)
        total_bytes += info["bytes"]
    manifest = {
        "format": 1,
        "sample_rate": RATE,
        "channels": 1,
        "bits_per_sample": 16,
        "generator": "tools/audio/synth_em_pistol.py",
        "total_bytes": total_bytes,
        "clips": entries,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(entries)} WAVs ({total_bytes / 1024.0:.1f} KB) in {out_dir}")
    for e in entries:
        print(f"  {e['file']:20s}  {e['seconds']:.3f}s  peak={e['peak']:.3f}  rms={e['rms']:.4f}  {e['bytes']/1024:.1f} KB")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    return build_all(args.out, check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
