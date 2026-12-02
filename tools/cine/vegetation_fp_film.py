"""First-person real-gameplay Movie Maker showcase for Exolune vegetation.

Records genuine View::Walk first-person gameplay via prise_jeu.py (native 60 deg FOV, lossless
4:4:4 RGB libx264rgb, zero 3D character, zero HUD, zero ship) + native 48 kHz stereo game audio
(MYPLANETENGINE_FLIGHT_AUDIO: real footsteps per ground surface, climate wind, foliage rustle,
birds, ocean surf) across 7 hand-scouted cinematic landscapes, then mixes cuts, slow fades to
black (fondus au noir), native sound effects, and bespoke deep ambient music into 1080p60 H.264.
"""
from pathlib import Path
import argparse
import math
import os
import shutil
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prise_jeu  # noqa: E402

FPS = 60
WARMUP_FRAMES = 60  # 1.0 s settle for TAA, clouds, and WorldAudio before shot opens
REPO = Path(r"C:\Users\etien\Documents\repos\Exolune-vegetation")
EXE = REPO / "x64" / "Release" / "MyPlanetEngine.exe"
BANK = Path(r"E:\ExoluneAssets\vegetation-iter3-2026-12-02\review-bank-complete")
SCANS = Path(r"C:\Users\etien\Documents\repos\scans")
FFMPEG = Path(r"C:\ProgramData\chocolatey\bin\ffmpeg.exe")
FFPROBE = Path(r"C:\ProgramData\chocolatey\bin\ffprobe.exe")

# 7 hand-scouted cinematic landscapes (wind 0.0 -> 3.1 -> 3.4 -> 3.8 -> 5.2 -> 3.0 surf -> 5.2 sunset)
# yaw_deg: gentle total head pan (+ right, - left) across the shot; pitch_deg: gentle total tilt (+ up, - down)
SHOTS = [
    {
        "id": "fp01_foret_calme",
        "label": "01 Foret calme abritee (0.0 m/s)",
        "lat": 29.263200, "lon": 127.579400, "alt": 600.0,
        "heading": 14.0, "sun": "20 170",
        "duration": 10.5, "walk_until": 10.5,
        "init_pitch_deg": 1.5, "yaw_deg": 10.0, "pitch_deg": 2.5,
        "fade_in": 2.0, "fade_out": 0.0, "black_after": 0.0,  # clean cut to fp02
    },
    {
        "id": "fp02_tronc_moussu",
        "label": "02 Sous-bois & tronc mort moussu (3.1 m/s)",
        "lat": 34.754528, "lon": 50.750706, "alt": 600.0,
        "heading": 3.1, "sun": "30 70",
        "duration": 10.5, "walk_until": 10.5,
        "init_pitch_deg": -8.0, "yaw_deg": -8.0, "pitch_deg": 5.0,
        "fade_in": 0.0, "fade_out": 1.2, "black_after": 0.45,  # fondu au noir
    },
    {
        "id": "fp03_riviere_montagne",
        "label": "03 Riviere de montagne & vallee (3.4 m/s)",
        "lat": -6.300465, "lon": 125.335265, "alt": 1700.0,
        "heading": -96.0, "sun": "20 120",
        "duration": 11.0, "walk_until": 5.5,  # walks along dry grassy riverbank then stops to gaze over river & mountain peaks!
        "init_pitch_deg": -2.0, "yaw_deg": 42.0, "pitch_deg": 4.5,
        "fade_in": 1.2, "fade_out": 0.0, "black_after": 0.0,  # clean cut to fp04
    },
    {
        "id": "fp04_clairiere_tropicale",
        "label": "04 Clairiere tropicale & fougeres (3.8 m/s)",
        "lat": -7.749780, "lon": -37.249800, "alt": 120.0,
        "heading": 255.0, "sun": "-5 -20",
        "duration": 10.5, "walk_until": 10.5,
        "init_pitch_deg": -3.0, "yaw_deg": 12.0, "pitch_deg": 5.0,
        "fade_in": 0.0, "fade_out": 1.2, "black_after": 0.45,  # fondu au noir
    },
    {
        "id": "fp05_lac_boreal",
        "label": "05 Rive du lac boreal & coniferes (5.2 m/s)",
        "lat": 42.513025, "lon": -24.531565, "alt": 550.0,
        "heading": -142.0, "sun": "45 -20",
        "duration": 11.0, "walk_until": 11.0,
        "init_pitch_deg": -1.0, "yaw_deg": -8.0, "pitch_deg": 3.0,
        "fade_in": 1.2, "fade_out": 0.0, "black_after": 0.0,  # clean cut to fp06
    },
    {
        "id": "fp06_crete_cotiere",
        "label": "06 Crete d'anse cotiere & ressac (3.0 m/s)",
        "lat": -23.192400, "lon": 157.874500, "alt": 200.0,
        "heading": -65.0, "sun": "-18 115",
        "duration": 11.5, "walk_until": 10.0,
        "init_pitch_deg": -4.0, "yaw_deg": -18.0, "pitch_deg": 4.0,
        "fade_in": 0.0, "fade_out": 1.3, "black_after": 0.50,  # fondu au noir
    },
    {
        "id": "fp07_savane_crepuscule",
        "label": "07 Crepuscule sur la savane (5.2 m/s)",
        "lat": -11.039991, "lon": 49.783625, "alt": 120.0,
        "heading": -123.35, "sun": "-20 -15",
        "duration": 12.5, "walk_until": 6.5,  # walks 6.5 s then stops calmly facing golden sunset acacias!
        "init_pitch_deg": -1.5, "yaw_deg": 6.0, "pitch_deg": 3.5,
        "fade_in": 1.4, "fade_out": 2.6, "black_after": 0.0,
    },
]


def make_pilot(shot: dict):
    """Smooth, human first-person gameplay walk controller for prise_jeu.record."""
    total_frames = WARMUP_FRAMES + int(round(shot["duration"] * FPS))
    walk_end_frame = WARMUP_FRAMES + int(round(shot["walk_until"] * FPS))
    # D3DAppWalk.cpp: yaw += MouseX * 0.002; pitch -= MouseY * 0.002 (positive pitch = look up!)
    init_pitch_counts = -math.radians(shot["init_pitch_deg"]) / 0.002
    yaw_counts = math.radians(shot["yaw_deg"]) / 0.002
    pitch_counts = -math.radians(shot["pitch_deg"]) / 0.002
    state_box = {"frame": 0}

    def pilot(_state):
        f = state_box["frame"]
        state_box["frame"] = f + 1
        finish = 1.0 if f >= total_frames else 0.0

        # Apply initial contemplative pitch calmly over the warmup window (frames 10..40)
        mx, my = 0.0, 0.0
        if 10 <= f < 40:
            my = init_pitch_counts / 30.0
        elif WARMUP_FRAMES <= f < total_frames:
            n = max(total_frames - WARMUP_FRAMES, 1)
            u = (f - WARMUP_FRAMES + 0.5) / n
            # Smooth sin(pi*u) bell velocity profile (integral over [0,1] = 2/pi) -> silky gaze sweep
            w = (math.pi / 2.0) * math.sin(math.pi * u) / n
            mx = yaw_counts * w
            my = pitch_counts * w

        # Real gameplay walking (Burn = W key); stops calmly at walk_until for contemplative stillness
        burn = 1.0 if (WARMUP_FRAMES - 10 <= f < walk_end_frame) else 0.0
        # Controls: mouseX, mouseY, wheel, look, centreHead, brake, burn, boost, roll, finish
        return (mx, my, 0.0, 0.0, 0.0, 0.0, burn, 0.0, 0.0, finish)

    return pilot


def record_shot(shot: dict, work: Path, bank: Path):
    sid = shot["id"]
    sdir = work / sid
    if sdir.exists():
        shutil.rmtree(sdir)
    test_file = work / f"{sid}_start.txt"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text(
        f"{sid} | {shot['alt']:.1f} {shot['lat']:.6f} {shot['lon']:.6f} 0.0 {shot['heading']:.2f} marche | {shot['sun']}\n",
        encoding="utf8",
    )
    wav_path = work / f"{sid}_audio.wav"
    if wav_path.exists():
        wav_path.unlink()

    env = {
        "MYPLANETENGINE_TESTS": str(test_file),
        "MYPLANETENGINE_FIRST_TEST": "1",
        "MYPLANETENGINE_VAISSEAU": "libre",
        "MYPLANETENGINE_COORDINATES": "0",
        "MYPLANETENGINE_RESOLUTION": "1920 1080",
        "MYPLANETENGINE_FULLSCREEN": "0",
        "MYPLANETENGINE_VSYNC": "0",
        "MYPLANETENGINE_TAA": "1",
        "MYPLANETENGINE_TAKE_CRF": "10",
        "MYPLANETENGINE_FOLIAGE_ASSETS": str(bank),
        "MYPLANETENGINE_SCANS": str(SCANS),
        "MYPLANETENGINE_AUDIO": "1.0 0.85 1.0 0.0",
        "MYPLANETENGINE_FLIGHT_AUDIO": str(wav_path),
    }
    print(f"Recording first-person gameplay {sid} ({shot['duration']}s + 1s warmup @ 1080p60 + 48kHz WAV)...", flush=True)
    frames = prise_jeu.record(EXE, sdir, make_pilot(shot), env)
    mkv = sdir / "frames.mkv"
    if not mkv.is_file() or not wav_path.is_file():
        raise RuntimeError(f"Missing video or audio for {sid}")
    # Immediately compact 700 MB raw libx264rgb take -> visually lossless CRF 12 MP4 (~45 MB) to preserve E: headroom
    clip_mp4 = work / f"{sid}_clip.mp4"
    subprocess.run(
        [
            str(FFMPEG), "-y", "-i", str(mkv),
            "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-an", str(clip_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    mkv.unlink()
    print(f"Recorded {sid}: {frames} frames, clip={clip_mp4.stat().st_size // 1024} KB, audio={wav_path.stat().st_size // 1024} KB", flush=True)


def build_contact_sheet(work: Path):
    W, H = 480, 270
    thumbs = []
    trim = WARMUP_FRAMES / FPS
    for shot in SHOTS:
        sid = shot["id"]
        clip = work / f"{sid}_clip.mp4"
        if not clip.is_file():
            continue
        d = shot["duration"]
        for idx, rel_t in enumerate((0.4, d * 0.5, max(0.5, d - 0.5))):
            ts = trim + rel_t
            png = work / sid / f"thumb_{idx}.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [str(FFMPEG), "-y", "-ss", f"{ts:.2f}", "-i", str(clip), "-frames:v", "1", "-q:v", "2", str(png)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            thumbs.append((f"{shot['label']}  t={rel_t:.1f}s", png))
    if not thumbs:
        return
    rows = (len(thumbs) + 2) // 3
    sheet = Image.new("RGB", (W * 3, H * rows), (14, 16, 20))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 14) if Path(r"C:\Windows\Fonts\segoeuib.ttf").is_file() else ImageFont.load_default()
    for i, (lbl, p) in enumerate(thumbs):
        r, c = divmod(i, 3)
        im = Image.open(p).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        sheet.paste(im, (c * W, r * H))
        draw.rectangle([c * W + 4, r * H + 4, c * W + W - 4, r * H + 26], fill=(10, 12, 16))
        draw.text((c * W + 10, r * H + 7), lbl, font=font, fill=(175, 250, 200))
    out_sheet = work / "fp_contact_sheet.png"
    sheet.save(out_sheet, optimize=True)
    print("Saved first-person contact sheet:", out_sheet, flush=True)


def stage_assemble(work: Path, music: Path | None, out_mp4: Path):
    inputs = []
    filters = []
    v_concat = []
    a_concat = []
    trim_s = WARMUP_FRAMES / FPS
    total_dur = 0.0
    b_idx = 0

    for idx, shot in enumerate(SHOTS):
        sid = shot["id"]
        clip = work / f"{sid}_clip.mp4"
        wav = work / f"{sid}_audio.wav"
        if not clip.is_file() or not wav.is_file():
            raise FileNotFoundError(f"Missing take for {sid}")
        v_in = len(inputs) // 2
        inputs.extend(["-i", str(clip)])
        a_in = len(inputs) // 2
        inputs.extend(["-i", str(wav)])

        d = shot["duration"]
        total_dur += d

        # Video: trim warmup, normalize to crisp yuv420p 60 fps, apply slow fade in/out
        vc = [f"[{v_in}:v]trim=start={trim_s:.4f}:duration={d:.4f},setpts=PTS-STARTPTS,fps={FPS},setsar=1,format=yuv420p"]
        if shot["fade_in"] > 0:
            vc.append(f"fade=t=in:st=0:d={shot['fade_in']:.2f}")
        if shot["fade_out"] > 0:
            vc.append(f"fade=t=out:st={max(0.0, d - shot['fade_out']):.2f}:d={shot['fade_out']:.2f}")
        filters.append(",".join(vc) + f"[v{idx}]")
        v_concat.append(f"[v{idx}]")

        # Native gameplay sound effects: trim identically, smooth micro-fades on cuts & slow fades on blacks
        af_in = shot["fade_in"] if shot["fade_in"] > 0 else 0.12
        af_out = shot["fade_out"] if shot["fade_out"] > 0 else 0.12
        ac = [
            f"[{a_in}:a]atrim=start={trim_s:.4f}:duration={d:.4f},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"afade=t=in:st=0:d={af_in:.2f},afade=t=out:st={max(0.0, d - af_out):.2f}:d={af_out:.2f}"
        ]
        filters.append(",".join(ac) + f"[a{idx}]")
        a_concat.append(f"[a{idx}]")

        if shot["black_after"] > 0:
            bd = shot["black_after"]
            filters.append(f"color=c=black:s=1920x1080:r={FPS}:d={bd:.2f},setsar=1,format=yuv420p[vb{b_idx}]")
            filters.append(f"anullsrc=r=48000:cl=stereo:d={bd:.2f}[ab{b_idx}]")
            v_concat.append(f"[vb{b_idx}]")
            a_concat.append(f"[ab{b_idx}]")
            total_dur += bd
            b_idx += 1

    filters.append(f"{''.join(v_concat)}concat=n={len(v_concat)}:v=1:a=0,format=yuv420p[vout]")
    # Lift natural Exolune footsteps/wind/leaves/birds/surf (-32 dB RMS -> -22 dB RMS) with clean limiter
    filters.append(
        f"{''.join(a_concat)}concat=n={len(a_concat)}:v=0:a=1,"
        f"highpass=f=35,volume=+10.0dB,alimiter=limit=0.88[sfx]"
    )

    if music is not None and music.is_file():
        m_in = len(inputs) // 2
        inputs.extend(["-i", str(music)])
        # Deep ambient score blooms warmly alongside natural footsteps/wind/birds/surf, mastered to -14 LUFS
        filters.append(
            f"[{m_in}:a]atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume=-4.5dB,"
            f"afade=t=in:st=0:d=2.2,afade=t=out:st={max(0.0, total_dur - 4.0):.2f}:d=4.0[mus]"
        )
        filters.append(
            f"[sfx][mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]"
        )
    else:
        filters.append("[sfx]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]")

    fg = ";\n".join(filters)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(FFMPEG), "-y", *inputs,
        "-filter_complex", fg,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
        str(out_mp4),
    ]
    print(f"Assembling {total_dur:.1f}s first-person gameplay film (SFX + {'deep ambient music' if music else 'SFX only'}) -> {out_mp4}...", flush=True)
    subprocess.run(cmd, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    print("FINAL FIRST-PERSON FILM READY:", out_mp4, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=["record", "assemble"], required=True)
    ap.add_argument("--work", type=Path, default=Path(r"E:\ExoluneAssets\film-vegetation-fp-2026-12-02"))
    ap.add_argument("--bank", type=Path, default=BANK)
    ap.add_argument("--music", type=Path, default=Path(r"E:\ExoluneAssets\film-vegetation-fp-2026-12-02\music\exolune_deep_ambient.wav"))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    args.work.mkdir(parents=True, exist_ok=True)
    if args.stage == "record":
        for shot in SHOTS:
            if args.only and shot["id"] not in args.only:
                continue
            record_shot(shot, args.work, args.bank)
        build_contact_sheet(args.work)
    elif args.stage == "assemble":
        out_mp4 = args.out or (args.work / "exolune-vegetation-fp-1080p60.mp4")
        music = args.music if (args.music and args.music.is_file()) else None
        stage_assemble(args.work, music, out_mp4)


if __name__ == "__main__":
    main()
