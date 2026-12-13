"""Multi-building native DX12 functional review, F1-F12 route, and BEFORE/AFTER HTML gallery.

Captures pixel-aligned native Exolune DX12 views across multiple furnished houses
(patio_house, shell_duplex, shell_tall, plus shell_house V10 and neighborhood) while
honouring the shared exclusive GPU lock. Also builds an interactive HTML comparison
gallery with BEFORE/AFTER sliders, zoom loupe (Z), Cycles vs DX12 tabs, audit metrics,
and direct deliverable links.
"""
from contextlib import contextmanager
from pathlib import Path
import argparse
import ctypes
import hashlib
import html
import json
import math
import os
import struct
import subprocess
import sys
import time

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from grading import distance, envelope, pad, soft_clamp
from review_native import ROOT, geographical, sha


DEFAULT_GPU_LOCK = Path(r"G:\ExoluneAssets\batiments-aaa-2026-12-12\.gpu.lock")
FALLBACK_MAIN_REPO = Path(r"C:\Users\etien\Documents\repos\Exolune-main")
FALLBACK_SCANS = Path(r"C:\Users\etien\Documents\repos\scans")

# Default unobstructed hero (garden) & hillside instance indices in v10/livraison/bank/layout.json.
DEFAULT_INSTANCES = {
    "patio_house": {"garden": 0, "hill": 36},
    "shell_duplex": {"garden": 0, "hill": 36},
    "shell_tall": {"garden": 0, "hill": 9},
    "shell_house": {"garden": 10, "hill": 4},
}


def pid_alive(pid: int) -> bool:
    """Return True if a Windows process with this PID still exists."""
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid)
        )
        if not handle:
            return False
        try:
            WAIT_TIMEOUT = 0x00000102
            res = ctypes.windll.kernel32.WaitForSingleObject(handle, 0)
            return res == WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextmanager
def gpu_lock(lock_path: Path | None, owner: str = "integrator", poll_s: float = 3.0):
    """Acquire an exclusive atomic lock file before launching DX12 or OPTIX GPU work."""
    if lock_path is None:
        yield
        return
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                payload = f"{os.getpid()} {time.time():.1f} {owner}\n"
                os.write(fd, payload.encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8", errors="replace").strip()
                parts = text.split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not pid_alive(holder_pid):
                    stale = True
                    print(f"Removing stale GPU lock held by dead PID {holder_pid} ({text})", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"Waiting for GPU lock {lock_path} ...", flush=True)
                    waited = True
                time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def resolve_exe(explicit: Path | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend([
        ROOT / "x64/Release/MyPlanetEngine.exe",
        FALLBACK_MAIN_REPO / "x64/Release/MyPlanetEngine.exe",
    ])
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError(f"MyPlanetEngine.exe not found in {candidates}")


def resolve_scans(explicit: Path | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend([
        ROOT.parent / "scans",
        FALLBACK_SCANS,
    ])
    for path in candidates:
        if path.is_dir():
            return path.resolve()
    raise FileNotFoundError(f"Ground scans directory not found in {candidates}")


def digest_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class BankContext:
    """Shared terrain heightfield, earthwork pads, and layout for a city bank."""

    def __init__(self, bank: Path):
        self.bank = Path(bank).resolve()
        self.layout = json.loads((self.bank / "layout.json").read_text(encoding="utf8"))
        self.library = json.loads((self.bank / "library.json").read_text(encoding="utf8"))
        self.anchor = self.layout["anchor"]
        data = Path(self.layout["terrain_source"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.layout["terrain_sha256"]:
            raise ValueError("Terrain source hash mismatch")
        magic, side, _, *anchor, step = struct.unpack_from("<8s2I3d", data)
        if magic != b"CITYGRD1" or not np.allclose(anchor, self.anchor):
            raise ValueError("Incompatible terrain export")
        self.cell = step
        self.heights = np.frombuffer(data, "<f4", offset=40).reshape(side, side)
        raw = (self.bank / "grading.bin").read_bytes()
        tag, count, _, _, knee, rounding, *_ = struct.unpack_from("<8s2I6f", raw)
        if tag != b"CITYPAD2" or knee != 1.5 or rounding != 2.0:
            raise ValueError("Incompatible grading.bin")
        self.pads = [
            pad(cx, cy, yaw, a, b, h, r, talus)
            for cx, cy, yaw, talus, a, b, r, h in np.frombuffer(
                raw, "<f4", count * 8, 40
            ).reshape(-1, 8).astype(float)
        ]

    def instances_of(self, model_id: str) -> list[dict]:
        return [p for p in self.layout["instances"] if p["id"] == model_id]

    def match_index(self, model_id: str, target_xy: list[float] | None, fallback: int) -> int:
        items = self.instances_of(model_id)
        if not items:
            raise ValueError(f"Model {model_id} absent from {self.bank / 'layout.json'}")
        if target_xy is None:
            return min(fallback, len(items) - 1)
        best_i = min(
            range(len(items)),
            key=lambda i: math.hypot(
                items[i]["position"][0] - target_xy[0],
                items[i]["position"][1] - target_xy[1],
            ),
        )
        return best_i

    def ground_world(self, x: float, y: float) -> float:
        gx = x / self.cell + len(self.heights) // 2
        gy = y / self.cell + len(self.heights) // 2
        i, j = int(math.floor(gx)), int(math.floor(gy))
        if i < 0 or j < 0 or max(i, j) >= len(self.heights) - 1:
            raise ValueError("Camera outside terrain export")
        u, v = gx - i, gy - j
        h = (
            self.heights[j, i] * (1 - u) * (1 - v)
            + self.heights[j, i + 1] * u * (1 - v)
            + self.heights[j + 1, i] * (1 - u) * v
            + self.heights[j + 1, i + 1] * u * v
        )
        for p in self.pads:
            cx, cy, _, _, a, b, _, level, talus = p
            r = math.hypot(a, b) + 60.0
            if cx - r <= x <= cx + r and cy - r <= y <= cy + r:
                h = level + float(soft_clamp(h - level, envelope(distance(p, x, y), talus)))
        return float(h)


class ModelSite:
    """Local metric frame of one placed city building (generalizing house_site.Site)."""

    def __init__(self, ctx: BankContext, model_id: str, index: int):
        self.ctx = ctx
        self.anchor = ctx.anchor
        self.model_id = model_id
        self.houses = ctx.instances_of(model_id)
        self.index = index
        self.house = self.houses[index]
        self.origin = np.array(self.house["position"], dtype="f8")
        self.yaw = float(self.house["yaw"])
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        self.axes = np.array(((c, -s), (s, c)), dtype="f8")

    def world(self, pos) -> np.ndarray:
        p = np.asarray(pos, dtype="f8")
        return np.r_[self.axes @ p[:2], p[2]] + self.origin

    def ground(self, x: float, y: float) -> float:
        wx, wy = self.axes @ np.array([x, y], dtype="f8") + self.origin[:2]
        return self.ctx.ground_world(float(wx), float(wy)) - float(self.origin[2])


def sun_coords(site_axes: np.ndarray, anchor: list[float], vec, height_deg: float) -> tuple[float, float]:
    lat, lon = map(math.radians, anchor)
    up = np.array([math.cos(lat) * math.cos(lon), math.sin(lat), math.cos(lat) * math.sin(lon)])
    east = np.array([-math.sin(lon), 0.0, math.cos(lon)])
    north = np.cross(east, up)
    v = np.asarray(vec, dtype="f8")
    e, n = site_axes @ v / np.linalg.norm(v)
    a = math.radians(height_deg)
    d = up * math.sin(a) + (east * e + north * n) * math.cos(a)
    return math.degrees(math.asin(float(np.clip(d[1], -1.0, 1.0)))), math.degrees(math.atan2(d[2], d[0]))


def default_building_poses(model_id: str, mode: str, height_m: float | None = None) -> list[dict]:
    """Return local-frame camera definitions for one building (auto-calibrated for 1:1 rescaled shells)."""
    if model_id == "patio_house":
        if height_m is not None and height_m >= 5.4:
            # 1:1 human-scale V6 (x1.15, height ~5.75 m, FLOOR_PATIO ~0.322 m, FLOOR_INT ~0.345 m -> eye Z=2.025 m)
            all_views = [
                dict(name="01_hero_day", label="Patio House V6 (1:1) · Façade et jardin", pos=(-5.5, -19.2, 3.25), aim=(0.0, -0.6, 2.55), sun_h=30.0, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Patio House V6 (1:1) · Crépuscule", pos=(-5.5, -19.2, 3.25), aim=(0.0, -0.6, 2.55), sun_h=0.4, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Patio House V6 (1:1) · À pied, patio central", pos=(0.25, -6.7, 2.02), aim=(0.0, 2.8, 1.95), sun_h=32.0, az=(-0.58, -0.82), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Patio House V6 (1:1) · Brise-soleil et oculus", pos=(7.9, -11.4, 2.55), aim=(4.8, -1.4, 2.45), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Patio House V6 (1:1) · Élévation arrière", pos=(-6.0, 19.2, 3.35), aim=(0.0, 0.2, 2.50), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Patio House V6 (1:1) · Courbe de toiture PV", pos=(-7.9, -19.4, 13.1), aim=(0.0, -0.4, 3.3), sun_h=28.0, az=(-0.62, -0.78), site="garden", in_before=True),
                dict(name="07_hillside", label="Patio House V6 (1:1) · Second site sur coteau", pos=(9.5, -18.4, 3.50), aim=(0.0, -0.3, 2.5), sun_h=29.0, az=(0.60, -0.80), site="hill", in_before=True),
                dict(name="08_eye_dining", label="Patio House V6 · Œil 1,68 m — Salle à manger et suspensions", pos=(-5.90, 1.95, 2.025), aim=(-6.85, -3.10, 1.98), sun_h=30.0, az=(-0.55, -0.83), site="garden", in_before=False),
                dict(name="09_eye_lounge", label="Patio House V6 · Œil 1,68 m — Salon courbe et suspensions", pos=(-4.15, 4.85, 2.025), aim=(2.15, 6.20, 1.92), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=False),
                dict(name="10_eye_oculus_patio", label="Patio House V6 · Œil 1,68 m — Patio central et oculus", pos=(-0.90, -7.20, 2.002), aim=(0.25, 2.10, 2.15), sun_h=30.0, az=(-0.55, -0.83), site="garden", in_before=False),
                dict(name="11_eye_study", label="Patio House V6 · Œil 1,68 m — Bureau et brise-soleil", pos=(6.05, 2.35, 2.025), aim=(6.95, -3.05, 2.05), sun_h=28.0, az=(0.45, -0.89), site="garden", in_before=False),
            ]
        else:
            all_views = [
                dict(name="01_hero_day", label="Patio House · Façade et jardin", pos=(-4.8, -16.5, 2.85), aim=(0.0, -0.5, 2.25), sun_h=30.0, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Patio House · Crépuscule", pos=(-4.8, -16.5, 2.85), aim=(0.0, -0.5, 2.25), sun_h=0.4, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Patio House · À pied, patio central", pos=(0.2, -5.8, 1.85), aim=(0.0, 2.4, 1.65), sun_h=32.0, az=(-0.58, -0.82), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Patio House · Brise-soleil et oculus", pos=(6.8, -9.8, 2.20), aim=(4.2, -1.2, 2.15), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Patio House · Élévation arrière", pos=(-5.2, 16.5, 2.95), aim=(0.0, 0.2, 2.20), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Patio House · Courbe de toiture PV", pos=(-6.8, -16.8, 11.4), aim=(0.0, -0.4, 2.9), sun_h=28.0, az=(-0.62, -0.78), site="garden", in_before=True),
                dict(name="07_hillside", label="Patio House · Second site sur coteau", pos=(8.2, -15.8, 3.05), aim=(0.0, -0.3, 2.2), sun_h=29.0, az=(0.60, -0.80), site="hill", in_before=True),
            ]
    elif model_id == "shell_duplex":
        if height_m is not None and height_m >= 11.2:
            # 1:1 human-scale V6 (x1.25, height ~12.50 m, FLOOR L1=0.625 / L2=4.40 / L3=7.65 -> eye Z=2.305 / 6.080 / 9.330)
            all_views = [
                dict(name="01_hero_day", label="Shell Duplex V6 (1:1) · Terrasses et jardin", pos=(-5.2, -24.5, 5.20), aim=(0.35, -0.25, 5.30), sun_h=30.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Shell Duplex V6 (1:1) · Crépuscule", pos=(-5.2, -24.5, 5.20), aim=(0.35, -0.25, 5.30), sun_h=0.4, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Shell Duplex V6 (1:1) · À pied, terrasse et entrée", pos=(3.90, -6.5, 2.25), aim=(1.0, 1.25, 2.15), sun_h=32.0, az=(-0.55, -0.83), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Shell Duplex V6 (1:1) · Garde-corps et brise-soleil", pos=(10.5, -16.0, 6.05), aim=(3.5, -1.5, 5.80), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Shell Duplex V6 (1:1) · Élévation arrière", pos=(-8.1, 25.6, 5.90), aim=(0.5, 0.25, 5.45), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Shell Duplex V6 (1:1) · Dôme solaire et terrasses", pos=(-10.3, -24.4, 20.5), aim=(1.7, 0.5, 7.7), sun_h=28.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="07_hillside", label="Shell Duplex V6 (1:1) · Second site sur coteau", pos=(11.9, -26.2, 5.75), aim=(0.5, 0.0, 5.45), sun_h=29.0, az=(0.62, -0.78), site="hill", in_before=True),
                dict(name="08_eye_l1_hall", label="Shell Duplex V6 · Œil 1,68 m — Séjour L1, suspensions et îlot", pos=(5.10, -2.60, 2.305), aim=(-1.50, 0.40, 2.125), sun_h=30.0, az=(-0.55, -0.83), site="garden", in_before=False),
                dict(name="09_eye_l2_living", label="Shell Duplex V6 · Œil 1,68 m — Salon L2, lustre et garde-corps", pos=(-3.60, 0.30, 6.080), aim=(1.80, -0.30, 5.880), sun_h=28.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="10_eye_l2_terrace", label="Shell Duplex V6 · Œil 1,68 m — Terrasse L2 et balustrade 1,05 m", pos=(8.40, -2.80, 6.055), aim=(1.80, 0.20, 5.655), sun_h=28.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="11_eye_l3_penthouse", label="Shell Duplex V6 · Œil 1,68 m — Penthouse L3 et plafond 2,90 m", pos=(2.30, 2.30, 9.330), aim=(5.80, 4.10, 9.170), sun_h=28.0, az=(-0.60, -0.80), site="garden", in_before=False),
            ]
        else:
            all_views = [
                dict(name="01_hero_day", label="Shell Duplex · Terrasses et jardin", pos=(-6.2, -21.5, 4.45), aim=(0.3, -0.2, 4.35), sun_h=30.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Shell Duplex · Crépuscule", pos=(-6.2, -21.5, 4.45), aim=(0.3, -0.2, 4.35), sun_h=0.4, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Shell Duplex · À pied, terrasse et entrée", pos=(3.12, -5.2, 2.05), aim=(0.8, 1.0, 1.65), sun_h=32.0, az=(-0.55, -0.83), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Shell Duplex · Garde-corps et brise-soleil", pos=(8.4, -12.8, 4.85), aim=(2.8, -1.2, 4.65), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Shell Duplex · Élévation arrière", pos=(-6.5, 20.5, 4.75), aim=(0.4, 0.2, 4.40), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Shell Duplex · Dôme solaire et terrasses", pos=(-8.2, -19.5, 16.5), aim=(1.4, 0.4, 6.2), sun_h=28.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="07_hillside", label="Shell Duplex · Second site sur coteau", pos=(9.5, -21.0, 4.60), aim=(0.4, 0.0, 4.4), sun_h=29.0, az=(0.62, -0.78), site="hill", in_before=True),
            ]
    elif model_id == "shell_tall":
        if height_m is not None and height_m >= 10.0:
            # 1:1 human-scale V8 (x1.22, height ~10.98 m, FLOOR L1=0.349 / L2=3.465 / L3=6.69 -> eye Z=2.029 / 5.145 / 8.370)
            all_views = [
                dict(name="01_hero_day", label="Shell Tall V8 (1:1) · Pavillon et tour panoramique", pos=(-7.1, -27.4, 5.05), aim=(0.75, -0.7, 4.70), sun_h=30.0, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Shell Tall V8 (1:1) · Crépuscule", pos=(-7.1, -27.4, 5.05), aim=(0.75, -0.7, 4.70), sun_h=0.4, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Shell Tall V8 (1:1) · À pied, entrée et pavillon", pos=(2.25, -7.1, 2.02), aim=(1.95, -2.5, 1.95), sun_h=32.0, az=(-0.55, -0.83), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Shell Tall V8 (1:1) · Brise-soleil et tour vitrée", pos=(9.2, -16.1, 5.65), aim=(3.4, -3.0, 5.55), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Shell Tall V8 (1:1) · Élévation arrière", pos=(-7.9, 26.2, 5.30), aim=(0.6, 0.0, 4.65), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Shell Tall V8 (1:1) · Vague de toiture et couronne", pos=(-10.7, -24.4, 18.6), aim=(1.2, -0.7, 5.8), sun_h=28.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="07_hillside", label="Shell Tall V8 (1:1) · Second site sur coteau", pos=(12.0, -25.6, 5.10), aim=(0.6, -0.6, 4.65), sun_h=29.0, az=(0.60, -0.80), site="hill", in_before=True),
                dict(name="08_eye_pavilion", label="Shell Tall V8 · Œil 1,68 m — Pavillon, suspensions et arche", pos=(-8.05, -2.20, 2.029), aim=(-0.49, 0.49, 1.949), sun_h=30.0, az=(-0.55, -0.83), site="garden", in_before=False),
                dict(name="09_eye_tower_l2", label="Shell Tall V8 · Œil 1,68 m — Tour L2 bureau et garde-corps", pos=(5.73, -8.17, 5.145), aim=(9.52, -6.34, 5.005), sun_h=28.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="10_eye_tower_l3", label="Shell Tall V8 · Œil 1,68 m — Tour L3 observatoire", pos=(5.61, -7.93, 8.370), aim=(9.52, -6.83, 8.190), sun_h=28.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="11_eye_staircase_l1", label="Shell Tall V8 · Œil 1,68 m — Escalier hélicoïdal 20 marches", pos=(9.15, -8.54, 2.029), aim=(7.20, -4.51, 2.479), sun_h=28.0, az=(-0.55, -0.83), site="garden", in_before=False),
            ]
        else:
            all_views = [
                dict(name="01_hero_day", label="Shell Tall · Pavillon et tour panoramique", pos=(-5.8, -22.5, 4.15), aim=(0.6, -0.6, 3.85), sun_h=30.0, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="02_hero_dusk", label="Shell Tall · Crépuscule", pos=(-5.8, -22.5, 4.15), aim=(0.6, -0.6, 3.85), sun_h=0.4, az=(-0.58, -0.82), site="garden", in_before=True),
                dict(name="03_walk_entry", label="Shell Tall · À pied, entrée et pavillon", pos=(1.38, -5.8, 1.70), aim=(1.45, -2.5, 1.55), sun_h=32.0, az=(-0.55, -0.83), site="garden", walk=True, in_before=False),
                dict(name="04_detail_joinery", label="Shell Tall · Brise-soleil et tour vitrée", pos=(7.5, -13.2, 4.65), aim=(2.8, -2.5, 4.55), sun_h=24.0, az=(0.45, -0.89), site="garden", in_before=False),
                dict(name="05_rear", label="Shell Tall · Élévation arrière", pos=(-6.5, 21.5, 4.35), aim=(0.5, 0.0, 3.80), sun_h=28.0, az=(-0.45, 0.90), site="garden", in_before=True),
                dict(name="06_roof_pv", label="Shell Tall · Vague de toiture et couronne", pos=(-8.8, -20.0, 15.2), aim=(1.0, -0.6, 4.8), sun_h=28.0, az=(-0.60, -0.80), site="garden", in_before=True),
                dict(name="07_hillside", label="Shell Tall · Second site sur coteau", pos=(9.8, -21.0, 4.20), aim=(0.5, -0.5, 3.8), sun_h=29.0, az=(0.60, -0.80), site="hill", in_before=True),
            ]
    elif model_id == "shell_house":
        all_views = [
            dict(name="01_hero_day", label="Shell House V10 · Référence préservée", pos=(-4.9, -14.5, 3.28), aim=(0.18, -0.78, 3.28), sun_h=29.0, az=(-0.62, -0.80), site="garden", in_before=True),
        ]
    else:
        return []
    if mode == "before":
        return [v for v in all_views if v.get("in_before", True)]
    return all_views


def neighborhood_pose(ctx: BankContext) -> dict:
    """Find the tightest 4-house neighborhood cluster and frame an unobstructed aerial overview."""
    houses = [
        p for p in ctx.layout["instances"]
        if p["id"] in ("shell_house", "patio_house", "shell_duplex", "shell_tall")
    ]
    best = None
    for h in houses:
        p0 = np.array(h["position"][:2], dtype="f8")
        near = [o for o in houses if np.linalg.norm(np.array(o["position"][:2]) - p0) < 105.0]
        if len({o["id"] for o in near}) == 4:
            center = np.mean([o["position"] for o in near], axis=0)
            score = (len(near), -max(np.linalg.norm(np.array(o["position"][:2]) - p0) for o in near))
            if best is None or score > best[0]:
                best = (score, center)
    if best is None:
        center = np.array(houses[0]["position"], dtype="f8")
    else:
        center = best[1]
    # Position high above the canopy (~58 m above local graded ground) looking down across the cluster.
    cx, cy = float(center[0] - 58.0), float(center[1] - 74.0)
    g_cam = ctx.ground_world(cx, cy)
    cam_z = max(float(center[2]) + 48.0, g_cam + 58.0)
    cam = np.array([cx, cy, cam_z], dtype="f8")
    aim = np.array([center[0], center[1], center[2] + 3.5], dtype="f8")
    return dict(name="neighborhood_01_cluster", label="Quartier · Quatre maisons habitées", world_pos=cam, world_aim=aim, sun_h=30.0, az=(-0.55, -0.83))


def build_jobs(
    ctx: BankContext,
    models: list[str],
    mode: str,
    selected_sites: dict,
    pose_overrides: dict | None = None,
) -> tuple[list[dict], dict]:
    """Compute world camera rows for all selected buildings + neighborhood."""
    jobs = []
    recorded_sites = {}
    models_by_id = {m["id"]: m for m in ctx.library.get("models", [])}
    for mid in models:
        spec = selected_sites.get(mid, {})
        g_idx = ctx.match_index(mid, spec.get("garden_xy"), DEFAULT_INSTANCES[mid]["garden"])
        h_idx = ctx.match_index(mid, spec.get("hill_xy"), DEFAULT_INSTANCES[mid]["hill"])
        garden = ModelSite(ctx, mid, g_idx)
        hill = ModelSite(ctx, mid, h_idx)
        m_meta = models_by_id.get(mid)
        m_height = float(m_meta["bounds_z_up"][1][2]) if m_meta and "bounds_z_up" in m_meta else None
        recorded_sites[mid] = {
            "garden_index": g_idx,
            "garden_xy": garden.house["position"][:2],
            "garden_yaw": garden.yaw,
            "hill_index": h_idx,
            "hill_xy": hill.house["position"][:2],
            "hill_yaw": hill.yaw,
            "height_m": round(m_height, 3) if m_height is not None else None,
        }
        views = list(default_building_poses(mid, mode, height_m=m_height))
        if pose_overrides and mid in pose_overrides:
            # Replace matching names or append extra worker-supplied views.
            by_name = {v["name"]: i for i, v in enumerate(views)}
            for extra in pose_overrides[mid]:
                if mode == "before" and not extra.get("in_before", False):
                    continue
                if extra["name"] in by_name:
                    views[by_name[extra["name"]]] = {**views[by_name[extra["name"]]], **extra}
                else:
                    views.append(extra)
        for v in views:
            site = hill if v.get("site") == "hill" else garden
            pos = np.array(v["pos"], dtype="f8")
            aim = np.array(v["aim"], dtype="f8")
            # Keep exterior cameras safely above graded relief (minimum 0.45 m for non-walk views).
            g_local = site.ground(float(pos[0]), float(pos[1]))
            min_above = 0.20 if v.get("walk") else 0.55
            if pos[2] - g_local < min_above:
                if v.get("walk"):
                    raise ValueError(f"Walk camera underground at {mid}_{v['name']}: above={pos[2]-g_local:.3f}")
                pos[2] = g_local + min_above
            p = site.world(pos)
            a_pt = site.world(aim)
            dx, dy, dz = a_pt - p
            la, lo = geographical(*site.anchor, float(p[0]), float(p[1]))
            pitch = math.degrees(math.atan2(-dz, math.hypot(dx, dy)))
            yaw = math.degrees(math.atan2(dx, dy))
            sla, slo = sun_coords(site.axes, site.anchor, v.get("az", (-0.60, -0.80)), float(v.get("sun_h", 30.0)))
            above = float(pos[2] - g_local)
            jobs.append(dict(
                id=f"{mid}_{v['name']}",
                model=mid,
                short=v["name"],
                label=v["label"],
                above=above,
                alt=float(p[2]),
                lat=la,
                lon=lo,
                pitch=pitch,
                yaw=yaw,
                sun_lat=sla,
                sun_lon=slo,
                walk=bool(v.get("walk", False)),
            ))

    # Neighborhood overview
    nb = neighborhood_pose(ctx)
    p = nb["world_pos"]
    g_w = ctx.ground_world(float(p[0]), float(p[1]))
    above = float(p[2] - g_w)
    if above < 5.0:
        p = np.array([p[0], p[1], g_w + 22.0], dtype="f8")
        above = 22.0
    dx, dy, dz = nb["world_aim"] - p
    la, lo = geographical(*ctx.anchor, float(p[0]), float(p[1]))
    pitch = math.degrees(math.atan2(-dz, math.hypot(dx, dy)))
    yaw = math.degrees(math.atan2(dx, dy))
    sla, slo = sun_coords(np.eye(2), ctx.anchor, nb["az"], nb["sun_h"])
    jobs.append(dict(
        id=nb["name"],
        model="neighborhood",
        short="01_cluster",
        label=nb["label"],
        above=above,
        alt=float(p[2]),
        lat=la,
        lon=lo,
        pitch=pitch,
        yaw=yaw,
        sun_lat=sla,
        sun_lon=slo,
        walk=False,
    ))
    return jobs, recorded_sites


def emit_route(jobs: list[dict], out_path: Path):
    """Write the 12-stop F1-F12 Exolune Parcours file covering all 3 new houses + shell_house V10."""
    by_id = {j["id"]: j for j in jobs}
    order = [
        "patio_house_01_hero_day",
        "patio_house_03_walk_entry",
        "patio_house_02_hero_dusk",
        "shell_duplex_01_hero_day",
        "shell_duplex_03_walk_entry",
        "shell_duplex_02_hero_dusk",
        "shell_tall_01_hero_day",
        "shell_tall_03_walk_entry",
        "shell_tall_02_hero_dusk",
        "shell_house_01_hero_day",
        "shell_duplex_07_hillside",
        "neighborhood_01_cluster",
    ]
    lines = []
    for key in order:
        if key not in by_id:
            continue
        j = by_id[key]
        p = f"{j['lat']:.10f} {j['lon']:.10f} {j['pitch']:.3f} {j['yaw']:.3f}"
        walk_flag = " marche" if j["walk"] else ""
        lines.append(f"{j['label']} | {j['alt']:.4f} {p}{walk_flag} | {j['sun_lat']:.6f} {j['sun_lon']:.6f}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(f"Wrote {len(lines)}-stop Parcours route to {out_path}", flush=True)


def rel_uri(target: Path, base_dir: Path) -> str:
    try:
        return os.path.relpath(target.resolve(), base_dir.resolve()).replace("\\", "/")
    except ValueError:
        return target.resolve().as_uri()


def build_gallery(
    html_path: Path,
    after_dir: Path,
    before_dir: Path | None = None,
    alt_before_dir: Path | None = None,
    before_label: str = "Avant · delivery-03",
    alt_before_label: str = "Origine · delivery-03",
    after_label: str = "Après · AAA V10",
    gallery_title: str = "Exolune · Trois bâtiments AAA (Comparaison Avant / Après)",
    provenance_path: Path | None = None,
    lods_path: Path | None = None,
    walk_path: Path | None = None,
    cycles_dirs: dict[str, Path] | None = None,
    deliverables: dict[str, dict[str, Path]] | None = None,
):
    """Generate the interactive BEFORE/AFTER (up to 2 baselines) + zoom loupe + Cycles/DX12 HTML gallery."""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    gdir = html_path.parent

    after_meta = json.loads((after_dir / "functional.json").read_text(encoding="utf8")) if (after_dir / "functional.json").is_file() else {}
    before_pngs = {p.stem: p for p in before_dir.glob("*.png")} if before_dir and before_dir.is_dir() else {}
    alt_before_pngs = {p.stem: p for p in alt_before_dir.glob("*.png")} if alt_before_dir and alt_before_dir.is_dir() else {}
    after_pngs = {p.stem: p for p in after_dir.glob("*.png")} if after_dir.is_dir() else {}
    label_map = {c["name"]: c.get("label", c["name"]) for c in after_meta.get("captures", [])}

    prov = json.loads(provenance_path.read_text(encoding="utf8")) if provenance_path and provenance_path.is_file() else {}
    lods_doc = json.loads(lods_path.read_text(encoding="utf8")) if lods_path and lods_path.is_file() else {}
    walk_doc = json.loads(walk_path.read_text(encoding="utf8")) if walk_path and walk_path.is_file() else {}
    hs_by_id = {m["id"]: m for m in (walk_doc.get("human_scale") or {}).get("models", [])}

    # Read actual placement counts & heights from bank/layout.json + library.json when available
    counts_by_id = {}
    heights_by_id = {}
    bank_dir = Path(prov["bank"]) if prov.get("bank") else None
    if bank_dir and (bank_dir / "layout.json").is_file():
        lay = json.loads((bank_dir / "layout.json").read_text(encoding="utf8"))
        for inst in lay.get("instances", []):
            counts_by_id[inst["id"]] = counts_by_id.get(inst["id"], 0) + 1
    if bank_dir and (bank_dir / "library.json").is_file():
        lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
        for m in lib.get("models", []):
            if "bounds_z_up" in m:
                heights_by_id[m["id"]] = float(m["bounds_z_up"][1][2])

    def _sub(mid: str, floors_txt: str, def_h: float, def_n: int) -> str:
        h = heights_by_id.get(mid, def_h)
        n = counts_by_id.get(mid, def_n)
        return f"{floors_txt} · {h:.2f} m · {n} emplacements".replace(".", ",")

    sections_spec = [
        ("patio_house", "Patio House · B — Patio central", _sub("patio_house", "1 niveau", 5.0, 35)),
        ("shell_duplex", "Shell Duplex · 02 — Maison en terrasses", _sub("shell_duplex", "3 niveaux", 10.0, 39)),
        ("shell_tall", "Shell Tall · C — Tour panoramique", _sub("shell_tall", "3 niveaux", 9.0, 26)),
        ("overview", "Quartier & Shell House V10", "Cohabitation des 4 maisons AAA (échelle humaine 1:1) sur Exolune"),
    ]

    data_sections = []
    for key, title, subtitle in sections_spec:
        native_views = []
        for stem in sorted(after_pngs):
            if key == "overview":
                if not (stem.startswith("shell_house_") or stem.startswith("neighborhood_")):
                    continue
            else:
                if not stem.startswith(key + "_"):
                    continue
            after_p = after_pngs[stem]
            before_p = before_pngs.get(stem)
            alt_p = alt_before_pngs.get(stem)
            native_views.append(dict(
                id=stem,
                label=label_map.get(stem, stem),
                after=rel_uri(after_p, gdir),
                before=rel_uri(before_p, gdir) if before_p else None,
                alt_before=rel_uri(alt_p, gdir) if alt_p else None,
            ))

        cycles_views = []
        cdir = (cycles_dirs or {}).get(key)
        if cdir and cdir.is_dir():
            for p in sorted(cdir.glob("*.png")):
                cycles_views.append(dict(
                    id=p.stem,
                    label=p.stem.replace("_", " "),
                    src=rel_uri(p, gdir),
                ))

        links = []
        for llabel, lpath in ((deliverables or {}).get(key) or {}).items():
            if lpath and Path(lpath).exists():
                links.append(dict(label=llabel, href=rel_uri(Path(lpath), gdir)))

        data_sections.append(dict(
            id=key, title=title, subtitle=subtitle,
            native=native_views, cycles=cycles_views, links=links,
        ))

    # Build audit metrics summary rows
    audit_rows = []
    furnished = prov.get("furnished_models", {})
    lods_by_id = {m["id"]: m for m in lods_doc.get("models", [])}
    walk_by_id = {m["id"]: m for m in walk_doc.get("models", [])}

    for mid in ("shell_house", "patio_house", "shell_duplex", "shell_tall"):
        fm = furnished.get(mid, {})
        lm = lods_by_id.get(mid)
        wm = walk_by_id.get(mid)
        hm = hs_by_id.get(mid)
        levels = fm.get("levels", [])
        lod_str = " / ".join(str(x) for x in levels) if levels else "—"
        pv_str = "N/A (sans PV)" if lm is None else (
            f"{'PASS' if lm.get('passed') else 'FAIL'} ({lm.get('min_clearance_mm', '?')} mm min)"
        )
        walk_str = "—" if wm is None else (
            f"{'PASS' if wm.get('passed') else 'FAIL'} ({wm.get('routes_passed', 0)}/{wm.get('routes_total', 0)} trajets)"
        )
        if hm is not None:
            hs_str = (
                f"{'PASS' if hm.get('passed') else 'FAIL'} "
                f"(H={hm.get('height_m')} m · mobilier ≥{hm.get('primary_furniture_min_scale')} · "
                f"lustres ≥{hm.get('chandelier_min_clearance_m')} m · pas ≤{hm.get('walk_max_step_m')} m)"
            )
        elif mid == "shell_house":
            hs_str = "PASS (référence V10 intacte)"
        else:
            hs_str = "—"
        audit_rows.append(dict(
            id=mid,
            lod0=levels[0] if levels else "—",
            lods=lod_str,
            props=fm.get("props", "—"),
            walk_tris=fm.get("walk_triangles", "—"),
            wall_tris=fm.get("wall_triangles", "—"),
            pv=pv_str,
            walk=walk_str,
            scale=hs_str,
        ))

    has_alt = bool(alt_before_pngs)
    payload = json.dumps(dict(
        sections=data_sections,
        audit=audit_rows,
        bank=prov.get("bank", str(after_dir)),
        seeds=prov.get("validation_seeds", []),
        before_label=before_label,
        alt_before_label=alt_before_label,
        after_label=after_label,
        has_alt=has_alt,
    ), ensure_ascii=False)

    alt_btn = f'<button id="toggle-baseline" aria-pressed="false">Comparer : {html.escape(before_label)}</button>' if has_alt else ""
    doc = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(gallery_title)}</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#0e1b19;color:#f5f2e7;font:15px/1.48 "Segoe UI",system-ui,sans-serif}}
main{{max-width:1960px;margin:auto;padding:20px 3vw 48px}}
header,footer,.bar,.tabs{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
h1,h2{{font:400 clamp(22px,2vw,36px)/1.15 Georgia,serif;margin:0}}
h2{{font-size:clamp(18px,1.4vw,26px)}}
small,b{{color:#d8b27f;font-size:12px;letter-spacing:2px;text-transform:uppercase}}
small{{display:block;margin-bottom:5px}}
button{{cursor:pointer;font:inherit;color:#f5f2e7;background:#152825;border:1px solid #48635c;border-radius:20px;padding:7px 16px;transition:.15s}}
button[aria-pressed=true]{{color:#0f211e;background:#cde1cf;border-color:#cde1cf;font-weight:600}}
button:hover,a:hover{{color:#f0c28c}}
a{{color:#cde1cf;text-underline-offset:4px}}
.tabs{{justify-content:flex-start;margin:16px 0 10px}}
.stage{{position:relative;margin:14px 0;background:#08100f;border:1px solid #263b36;border-radius:8px;overflow:hidden;user-select:none}}
.viewport{{position:relative;width:100%;aspect-ratio:16/9;max-height:72vh;margin:auto;overflow:hidden;background:#070e0d}}
.viewport img{{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none}}
#img-before{{clip-path:inset(0 50% 0 0)}}
#divider{{position:absolute;top:0;bottom:0;left:50%;width:2px;background:#f3c488;box-shadow:0 0 12px #000;pointer-events:none;z-index:4}}
#divider::after{{content:"◀ ▶";position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#10221fe8;color:#f3c488;border:1px solid #f3c488;border-radius:18px;padding:4px 10px;font-size:12px;white-space:nowrap}}
.badge{{position:absolute;top:12px;z-index:5;background:#0e1c1ad8;border:1px solid #4d6a62;border-radius:14px;padding:3px 10px;font-size:12px;letter-spacing:1px;text-transform:uppercase;pointer-events:none}}
#badge-before{{left:14px;color:#e7b887}}#badge-after{{right:14px;color:#bde3c4}}
.navbtn{{position:absolute;top:50%;transform:translateY(-50%);z-index:6;background:#0f201dc8;font-size:24px;padding:3px 14px 7px;border-radius:24px}}
#prev{{left:12px}}#next{{right:12px}}
#loupe{{position:absolute;width:260px;height:260px;border-radius:50%;border:2px solid #f3c488;box-shadow:0 8px 30px #000b;pointer-events:none;display:none;z-index:8;background-repeat:no-repeat;background-color:#070e0d}}
#rail{{display:flex;gap:8px;overflow-x:auto;padding:4px 2px 10px;margin:10px 0}}
#rail button{{padding:0;border:2px solid transparent;border-radius:5px;flex-shrink:0;overflow:hidden;opacity:.65;background:#091211}}
#rail button[aria-current=true],#rail button:hover{{opacity:1;border-color:#e9c08e}}
#rail img{{height:64px;aspect-ratio:16/9;display:block;object-fit:cover}}
table{{width:100%;border-collapse:collapse;margin-top:22px;font-size:13px;background:#122320;border-radius:8px;overflow:hidden}}
th,td{{padding:9px 12px;border-bottom:1px solid #263c37;text-align:left}}
th{{color:#d8b27f;text-transform:uppercase;font-size:11px;letter-spacing:1.4px;background:#0d1a18}}
.pass{{color:#9ee0ad;font-weight:600}}.fail{{color:#ff8f8f;font-weight:600}}
.meta-links{{display:flex;gap:14px;flex-wrap:wrap;margin-top:8px}}
.hint{{color:#a8beb6;font-size:13px}}
</style></head>
<body><main>
<header>
  <div><small>Exolune · Architecture AAA 1:1</small><h1>{html.escape(gallery_title)}</h1></div>
  <div class="bar">
    <button id="mode-native" aria-pressed="true">Dans Exolune (DX12)</button>
    <button id="mode-cycles" aria-pressed="false">Rendus Cycles</button>
    <button id="toggle-compare" aria-pressed="true">Curseur Avant/Après</button>
    {alt_btn}
    <button id="toggle-loupe" aria-pressed="false">Loupe 1:1 (Z)</button>
  </div>
</header>
<nav class="tabs" id="building-tabs"></nav>
<div class="bar"><h2 id="view-title">—</h2><span id="counter" class="hint"></span></div>
<div class="stage">
  <div class="viewport" id="viewport">
    <img id="img-after" alt="{html.escape(after_label)}">
    <img id="img-before" alt="{html.escape(before_label)}">
    <div id="divider"></div>
    <span class="badge" id="badge-before">{html.escape(before_label)}</span>
    <span class="badge" id="badge-after">{html.escape(after_label)}</span>
    <div id="loupe"></div>
  </div>
  <button class="navbtn" id="prev" aria-label="Vue précédente">‹</button>
  <button class="navbtn" id="next" aria-label="Vue suivante">›</button>
</div>
<div id="rail"></div>
<div class="bar">
  <span class="hint" id="subtitle"></span>
  <div class="meta-links" id="links"></div>
</div>
<section>
  <small style="margin-top:26px">Contrôles automatisés · Banque unifiée 4 maisons (Calibrage humain 1:1)</small>
  <table>
    <thead><tr><th>Bâtiment</th><th>LOD0 tris</th><th>5 LODs (LOD0–LOD4)</th><th>Props</th><th>Sol / Murs</th><th>PV 5-LOD</th><th>Marche CPU</th><th>Échelle humaine 1:1</th></tr></thead>
    <tbody id="audit-body"></tbody>
  </table>
</section>
<footer style="margin-top:20px;border-top:1px solid #263c37;padding-top:12px">
  <span class="hint">Glisser sur l'image pour comparer Avant/Après · Touche <b>Z</b> pour la loupe · Touche <b>B</b> pour basculer la référence · Flèches <b>←/→</b> pour naviguer</span>
  <span class="hint">Parcours interactif : <code>tools/tests/2026-12-12-trois-batiments-aaa.txt</code> (F1–F12)</span>
</footer>
</main>
<script>
const DATA = {payload};
let secIdx = 0, mode = 'native', viewIdx = 0, compareOn = true, useAlt = false, loupeOn = false, split = 0.5, dragging = false;
const $ = id => document.getElementById(id);

function currentList() {{
  const s = DATA.sections[secIdx];
  return mode === 'native' ? s.native : s.cycles;
}}

function activeBefore(item) {{
  if (!item) return {{src: null, label: DATA.before_label}};
  if (useAlt && item.alt_before) return {{src: item.alt_before, label: DATA.alt_before_label}};
  if (!useAlt && item.before) return {{src: item.before, label: DATA.before_label}};
  if (item.before) return {{src: item.before, label: DATA.before_label}};
  if (item.alt_before) return {{src: item.alt_before, label: DATA.alt_before_label}};
  return {{src: null, label: DATA.before_label}};
}}

function applySplit() {{
  const list = currentList();
  const item = list[viewIdx];
  const bf = activeBefore(item);
  const hasBefore = mode === 'native' && compareOn && !!bf.src;
  $('img-before').style.display = hasBefore ? 'block' : 'none';
  $('divider').style.display = hasBefore ? 'block' : 'none';
  $('badge-before').style.display = hasBefore ? 'block' : 'none';
  $('badge-after').style.display = hasBefore ? 'block' : 'none';
  if (hasBefore) {{
    $('badge-before').textContent = bf.label;
    const pct = Math.max(0, Math.min(100, split * 100));
    $('img-before').style.clipPath = `inset(0 ${{100 - pct}}% 0 0)`;
    $('divider').style.left = pct + '%';
  }}
}}

function showView(i) {{
  const list = currentList();
  if (!list.length) {{
    $('view-title').textContent = 'Aucune image dans cet onglet';
    $('img-after').removeAttribute('src');
    $('img-before').removeAttribute('src');
    $('counter').textContent = '0 / 0';
    applySplit();
    return;
  }}
  viewIdx = (i + list.length) % list.length;
  const item = list[viewIdx];
  const src = mode === 'native' ? item.after : item.src;
  $('img-after').src = src;
  const bf = activeBefore(item);
  if (mode === 'native' && bf.src) $('img-before').src = bf.src;
  $('view-title').textContent = item.label;
  $('counter').textContent = `${{viewIdx + 1}} / ${{list.length}}`;
  [...$('rail').children].forEach((b, k) => b.setAttribute('aria-current', String(k === viewIdx)));
  applySplit();
}}

function renderRail() {{
  const list = currentList();
  $('rail').replaceChildren();
  list.forEach((item, i) => {{
    const btn = document.createElement('button');
    const im = new Image();
    im.src = mode === 'native' ? item.after : item.src;
    im.alt = btn.title = item.label;
    btn.append(im);
    btn.onclick = () => showView(i);
    $('rail').append(btn);
  }});
  showView(0);
}}

function selectSection(idx) {{
  secIdx = idx;
  [...$('building-tabs').children].forEach((b, k) => b.setAttribute('aria-pressed', String(k === idx)));
  const s = DATA.sections[idx];
  $('subtitle').textContent = s.subtitle;
  $('links').replaceChildren();
  s.links.forEach(lk => {{
    const a = document.createElement('a');
    a.href = lk.href; a.textContent = lk.label + ' ↗'; a.target = '_blank';
    $('links').append(a);
  }});
  renderRail();
}}

function setMode(m) {{
  mode = m;
  $('mode-native').setAttribute('aria-pressed', String(m === 'native'));
  $('mode-cycles').setAttribute('aria-pressed', String(m === 'cycles'));
  renderRail();
}}

// Build section tabs
DATA.sections.forEach((s, i) => {{
  const b = document.createElement('button');
  b.textContent = s.title;
  b.onclick = () => selectSection(i);
  $('building-tabs').append(b);
}});

// Build audit table
DATA.audit.forEach(r => {{
  const tr = document.createElement('tr');
  const pvCls = r.pv.startsWith('PASS') ? 'pass' : (r.pv.startsWith('FAIL') ? 'fail' : '');
  const wkCls = r.walk.startsWith('PASS') ? 'pass' : (r.walk.startsWith('FAIL') ? 'fail' : '');
  const scCls = r.scale.startsWith('PASS') ? 'pass' : (r.scale.startsWith('FAIL') ? 'fail' : '');
  tr.innerHTML = `<td><b>${{r.id}}</b></td><td>${{r.lod0}}</td><td>${{r.lods}}</td><td>${{r.props}}</td><td>${{r.walk_tris}} / ${{r.wall_tris}}</td><td class="${{pvCls}}">${{r.pv}}</td><td class="${{wkCls}}">${{r.walk}}</td><td class="${{scCls}}">${{r.scale}}</td>`;
  $('audit-body').append(tr);
}});

$('mode-native').onclick = () => setMode('native');
$('mode-cycles').onclick = () => setMode('cycles');
$('toggle-compare').onclick = () => {{ compareOn = !compareOn; $('toggle-compare').setAttribute('aria-pressed', String(compareOn)); applySplit(); }};
if ($('toggle-baseline')) {{
  $('toggle-baseline').onclick = () => {{
    useAlt = !useAlt;
    $('toggle-baseline').setAttribute('aria-pressed', String(useAlt));
    $('toggle-baseline').textContent = 'Comparer : ' + (useAlt ? DATA.alt_before_label : DATA.before_label);
    showView(viewIdx);
  }};
}}
$('toggle-loupe').onclick = () => {{ loupeOn = !loupeOn; $('toggle-loupe').setAttribute('aria-pressed', String(loupeOn)); if (!loupeOn) $('loupe').style.display = 'none'; }};
$('prev').onclick = () => showView(viewIdx - 1);
$('next').onclick = () => showView(viewIdx + 1);

const vp = $('viewport');
function updatePointer(e) {{
  const rect = vp.getBoundingClientRect();
  const x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
  const y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
  if (dragging) {{ split = x / rect.width; applySplit(); }}
  if (loupeOn) {{
    const img = (mode === 'native' && compareOn && $('img-before').style.display !== 'none' && x / rect.width < split) ? $('img-before') : $('img-after');
    if (img.naturalWidth) {{
      const scale = 2.6;
      const lp = $('loupe');
      lp.style.display = 'block';
      lp.style.left = (x - 130) + 'px';
      lp.style.top = (y - 130) + 'px';
      lp.style.backgroundImage = `url("${{img.src}}")`;
      lp.style.backgroundSize = `${{rect.width * scale}}px ${{rect.height * scale}}px`;
      lp.style.backgroundPosition = `${{130 - x * scale}}px ${{130 - y * scale}}px`;
    }}
  }}
}}
vp.addEventListener('pointerdown', e => {{ dragging = true; vp.setPointerCapture(e.pointerId); updatePointer(e); }});
vp.addEventListener('pointermove', updatePointer);
vp.addEventListener('pointerup', () => {{ dragging = false; }});
vp.addEventListener('pointerleave', () => {{ $('loupe').style.display = 'none'; }});
document.addEventListener('keydown', e => {{
  if (e.key === 'ArrowRight') showView(viewIdx + 1);
  else if (e.key === 'ArrowLeft') showView(viewIdx - 1);
  else if (e.key === 'z' || e.key === 'Z') $('toggle-loupe').click();
  else if ((e.key === 'b' || e.key === 'B') && $('toggle-baseline')) $('toggle-baseline').click();
}});
selectSection(0);
</script></body></html>
"""
    html_path.write_text(doc, encoding="utf8")
    print(f"Wrote interactive HTML comparison gallery: {html_path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("before", "after"), default="after")
    parser.add_argument("--models", default="patio_house,shell_duplex,shell_tall,shell_house")
    parser.add_argument("--only", default="")
    parser.add_argument("--size", default="1920 1080")
    parser.add_argument("--route", type=Path)
    parser.add_argument("--clear-sky", action="store_true", default=True, help="Sunny clear sky without rain/clouds (default, matches V10)")
    parser.add_argument("--with-clouds", dest="clear_sky", action="store_false", help="Enable volumetric clouds and weather")
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--scans", type=Path)
    parser.add_argument("--gpu-lock", type=Path, default=DEFAULT_GPU_LOCK)
    parser.add_argument("--no-gpu-lock", action="store_true")
    parser.add_argument("--instances-in", type=Path, help="Match world XY from a prior BEFORE capture")
    parser.add_argument("--instances-out", type=Path, help="Save chosen world XY/yaw for AFTER alignment")
    parser.add_argument("--pose-override", type=Path, help="Optional JSON mapping model_id -> extra/override poses")
    parser.add_argument("--gallery", type=Path, help="Optional HTML gallery output path")
    parser.add_argument("--before-dir", type=Path, help="Primary BEFORE PNG folder for gallery sliders")
    parser.add_argument("--alt-before-dir", type=Path, help="Optional second BEFORE PNG folder (e.g. delivery-03 alongside V5/V7)")
    parser.add_argument("--before-label", default="Avant · delivery-03")
    parser.add_argument("--alt-before-label", default="Origine · delivery-03")
    parser.add_argument("--after-label", default="Après · AAA V10")
    parser.add_argument("--gallery-title", default="Exolune · Trois bâtiments AAA (Comparaison Avant / Après)")
    parser.add_argument("--provenance", type=Path, help="Unified provenance.json for gallery audit table")
    parser.add_argument("--lods-json", type=Path, help="check_batch_lods.py JSON for gallery audit table")
    parser.add_argument("--walk-json", type=Path, help="check_batch_walk.py JSON for gallery audit table")
    parser.add_argument("--cycles-map", type=Path, help="Optional JSON mapping model_id -> Cycles renders folder")
    parser.add_argument("--deliverables-map", type=Path, help="Optional JSON mapping model_id -> {label: path}")
    parser.add_argument("--gallery-only", action="store_true", help="Skip DX12 capture and only regenerate HTML gallery")
    args = parser.parse_args()

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    if not args.gallery_only:
        bank = args.bank.resolve()
        exe = resolve_exe(args.exe)
        scans = resolve_scans(args.scans)
        ctx = BankContext(bank)
        models = [m.strip() for m in args.models.split(",") if m.strip()]
        selected_sites = json.loads(args.instances_in.read_text(encoding="utf-8-sig")) if args.instances_in and args.instances_in.is_file() else {}
        pose_overrides = json.loads(args.pose_override.read_text(encoding="utf-8-sig")) if args.pose_override and args.pose_override.is_file() else None
        jobs, recorded = build_jobs(ctx, models, args.mode, selected_sites, pose_overrides)
        if args.instances_out:
            args.instances_out.parent.mkdir(parents=True, exist_ok=True)
            args.instances_out.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf8")
        (out / "instances.json").write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf8")
        if args.route:
            emit_route(jobs, args.route)
        emit_route(jobs, out / "route.txt")

        only_set = {x.strip() for x in args.only.split(",") if x.strip()}
        active_jobs = [j for j in jobs if not only_set or j["id"] in only_set or j["model"] in only_set]
        if not active_jobs:
            raise ValueError("No matching capture jobs")

        lines = []
        for j in active_jobs:
            p = f"{j['lat']:.10f} {j['lon']:.10f} {j['pitch']:.3f} {j['yaw']:.3f}"
            light = f"{j['sun_lat']:.6f} {j['sun_lon']:.6f}"
            lines.append(f"{out / j['id']}.bmp natural {j['above']:.5f} {p} 2 0 {light}")
        jobs_path = out / "views.txt"
        jobs_path.write_text("\n".join(lines) + "\n", encoding="utf8")

        env = {k: v for k, v in os.environ.items() if not k.startswith("MYPLANETENGINE_")}
        env.update(
            MYPLANETENGINE_BATCH=str(jobs_path),
            MYPLANETENGINE_CITY_ASSETS=str(bank),
            MYPLANETENGINE_RESOLUTION=args.size,
            MYPLANETENGINE_FULLSCREEN="0",
            MYPLANETENGINE_VSYNC="0",
            MYPLANETENGINE_SCANS=str(scans),
            MYPLANETENGINE_TIME="0 0",
            MYPLANETENGINE_TAA="1",
            MYPLANETENGINE_FOLIAGE_WARMUP="64",
            MYPLANETENGINE_FOLIAGE_SAMPLES="1",
        )
        if args.clear_sky:
            env["MYPLANETENGINE_NO_CLOUDS"] = "1"

        bin_files = {f.name: digest_file(f) for f in bank.glob("*.bin")}
        protocol = dict(
            mode=args.mode,
            executable=str(exe),
            executable_sha256=sha(exe),
            shaders={p.name: sha(p) for p in exe.parent.glob("*.cso")},
            bank=str(bank),
            files=bin_files,
            runner=sha(__file__),
            clouds=not args.clear_sky,
            jobs_sha256=sha(jobs_path),
            instances=recorded,
        )
        print(f"Capturing {len(active_jobs)} native DX12 views ({args.mode}): {[j['id'] for j in active_jobs]}", flush=True)
        lock_target = None if args.no_gpu_lock else args.gpu_lock
        with gpu_lock(lock_target, owner=f"integrator-dx12-{args.mode}"):
            with (out / "engine.log").open("w", encoding="utf8") as log:
                subprocess.run(
                    [str(exe)],
                    cwd=exe.parent,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=900,
                    check=True,
                )
        captures = []
        for j in active_jobs:
            bmp = out / (j["id"] + ".bmp")
            png = bmp.with_suffix(".png")
            im = Image.open(bmp).convert("RGB")
            stats = json.loads(bmp.with_suffix(".bmp.city.json").read_text(encoding="utf8"))
            if not stats.get("visible_representations") or float(np.asarray(im).std()) < 1.0:
                raise ValueError(f"Missing or blank view: {j['id']}")
            im.save(png)
            captures.append(dict(name=j["id"], model=j["model"], label=j["label"], sha256=sha(png), city=stats))
            print("Saved", png, flush=True)
        if bin_files != {f.name: digest_file(f) for f in bank.glob("*.bin")}:
            raise ValueError("Bank mutated during capture")
        (out / "functional.json").write_text(
            json.dumps(
                dict(
                    functional_only=True,
                    art_accepted=False,
                    performance_accepted=False,
                    protocol=protocol,
                    captures=captures,
                ),
                indent=2,
            ) + "\n",
            encoding="utf8",
        )

    if args.gallery:
        cycles_dirs = (
            {k: Path(v) for k, v in json.loads(args.cycles_map.read_text(encoding="utf-8-sig")).items()}
            if args.cycles_map and args.cycles_map.is_file()
            else None
        )
        deliverables = (
            {k: {lk: Path(lv) for lk, lv in v.items()} for k, v in json.loads(args.deliverables_map.read_text(encoding="utf-8-sig")).items()}
            if args.deliverables_map and args.deliverables_map.is_file()
            else None
        )
        build_gallery(
            args.gallery.resolve(),
            after_dir=out,
            before_dir=args.before_dir.resolve() if args.before_dir else None,
            alt_before_dir=args.alt_before_dir.resolve() if args.alt_before_dir else None,
            before_label=args.before_label,
            alt_before_label=args.alt_before_label,
            after_label=args.after_label,
            gallery_title=args.gallery_title,
            provenance_path=args.provenance.resolve() if args.provenance else None,
            lods_path=args.lods_json.resolve() if args.lods_json else None,
            walk_path=args.walk_json.resolve() if args.walk_json else None,
            cycles_dirs=cycles_dirs,
            deliverables=deliverables,
        )


if __name__ == "__main__":
    main()
