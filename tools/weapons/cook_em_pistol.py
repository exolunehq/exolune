"""Cook G:/ExoluneAssets/pistolet-em/pistol_em.glb + 2K PBR textures + anchors.json
into Exolune's compact native WPN1 v1 binary (assets/weapons/pistol_em.wpn).

Usage (from worktree root):
  python tools/weapons/cook_em_pistol.py --src G:/ExoluneAssets/pistolet-em --out assets/weapons/pistol_em.wpn

Format WPN1 v1 (little-endian):
  Header (64 B):
    char[8]  "WPN1\0\0\0\0"
    u32      version (1), nv, ni, nDraws, nMats, nTex, nParts (4), nAnchors (10)
    f32[3]   boundsLo, boundsHi
  Textures (nTex):
    u32      width, height, mips, format (0=PNG sRGB, 1=BC5 raw mips, 2=PNG linear), byteSize
    u8[byteSize]
  Materials (nMats x 64 B):
    f32[4] baseColor, f32[3] emissive, f32 rough, metal, normalScale, aoStrength, u32 role, i32[4] tex
  Draws (nDraws x 12 B):
    u32 firstIndex, indexCount, materialId
  Anchors (nAnchors x 64 B):
    char[24] name, f32[3] pos, f32[3] fwd, f32[3] up, f32 extra
  Vertices (nv x 52 B):
    f32[3] pos, f32[3] normal, f32[4] tangent, f32[2] uv, u32 partId
  Indices (ni x 4 B):
    u32[ni]
"""
import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "city"))
sys.path.insert(0, str(REPO_ROOT / "assets" / "vaisseau" / "chasseur"))
import bc  # noqa: E402
import paquet_moteur as vsx  # noqa: E402

PART_MAP = {
    "frame": 0,
    "coil_glow": 0,
    "slide": 1,
    "charge_led": 1,
    "sight_tritium": 1,
    "trigger": 2,
    "magazine": 3,
}

# Material name -> (role, baseColor, emissive, rough, metal, normalScale, aoStrength, tex_indices[4])
# tex indices: 0=albedo_png_srgb, 1=normal_bc5, 2=orm_png_linear, 3=emissive_png_srgb
MATERIAL_SPECS = {
    "PBR_Chassis_Atlas": (0, (1.0, 1.0, 1.0, 1.0), (0.0, 0.0, 0.0), 1.0, 1.0, 0.85, 1.0, (0, 1, 2, -1)),
    "EM_Coil_Rails":     (1, (1.0, 1.0, 1.0, 1.0), (0.35, 0.78, 1.00), 1.0, 1.0, 0.85, 1.0, (0, 1, 2, -1)),
    "EM_Charge_LED":     (2, (0.015, 0.018, 0.022, 1.0), (0.14, 0.88, 1.00), 0.14, 0.15, 0.0, 1.0, (-1, -1, -1, 3)),
    "EM_Sight_Tritium":  (3, (0.95, 0.62, 0.14, 1.0), (1.00, 0.62, 0.12), 0.18, 0.05, 0.0, 1.0, (-1, -1, -1, -1)),
}

ANCHOR_ORDER = (
    "grip_right",
    "grip_left",
    "muzzle",
    "sight_front",
    "sight_rear",
    "trigger_pivot",
    "slide_axis",
    "mag_axis",
    "coil_vent_l",
    "coil_vent_r",
)


def encode_bc5_normal_mips(path: Path) -> tuple[int, int, int, bytes]:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    assert w == h and (w & (w - 1)) == 0, f"Expected square power-of-two normal map, got {w}x{h}"
    mips = int(round(math.log2(w))) + 1
    chunks = []
    for level in range(mips):
        s = max(w >> level, 1)
        cur = im if level == 0 else im.resize((s, s), Image.Resampling.LANCZOS)
        arr = np.asarray(cur, dtype=np.uint8)
        if level > 0:
            n = arr.astype(np.float32) / 127.5 - 1.0
            ln = np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-5)
            n = n / ln
            arr = np.clip(np.rint((n * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
        chunks.append(bc.bc5(arr[..., :2]))
    return w, h, mips, b"".join(chunks)


def png_dims(path: Path) -> tuple[int, int, bytes]:
    raw = path.read_bytes()
    with Image.open(path) as im:
        w, h = im.size
    return w, h, raw


def pack_denoised_orm_png(path: Path) -> tuple[int, int, bytes]:
    """Remove 16-spp Cycles Monte Carlo grain from R=AO only (preserving G=Roughness, B=Metallic exact)."""
    import io
    im = Image.open(path).convert("RGB")
    w, h = im.size
    arr = np.asarray(im, dtype=np.uint8).copy()
    ao = arr[..., 0].astype(np.float32)
    # Edge-preserving 3x3 bilateral pass on AO only (preserves crisp cavity creases, kills bake speckle)
    pad = np.pad(ao, 1, mode="edge")
    acc = np.zeros_like(ao)
    wsum = np.zeros_like(ao)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            nb = pad[1 + dy : 1 + dy + h, 1 + dx : 1 + dx + w]
            sw = 1.0 if (dx == 0 and dy == 0) else (0.75 if (dx == 0 or dy == 0) else 0.5)
            rw = np.exp(-((nb - ao) * (1.0 / 28.0)) ** 2)
            wt = sw * rw
            acc += nb * wt
            wsum += wt
    arr[..., 0] = np.clip(np.rint(acc / np.maximum(wsum, 1e-6)), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG", optimize=True, compress_level=9)
    return w, h, buf.getvalue()


def cook(src_dir: Path, out_path: Path):
    glb_path = src_dir / "pistol_em.glb"
    anchors_path = src_dir / "anchors.json"
    tex_dir = src_dir / "textures"
    for p in (glb_path, anchors_path, tex_dir / "pistol_albedo.png",
              tex_dir / "pistol_normal_gl.png", tex_dir / "pistol_orm.png", tex_dir / "pistol_emissive.png"):
        if not p.is_file():
            raise FileNotFoundError(f"Missing required build output: {p}")

    anchors_meta = json.loads(anchors_path.read_text(encoding="utf-8"))
    anchors_dict = anchors_meta["anchors"]
    for name in ANCHOR_ORDER:
        if name not in anchors_dict:
            raise ValueError(f"Missing required anchor: {name}")

    gltf, binary = vsx.lire_glb(glb_path)
    mat_names_glb = [m["name"] for m in gltf["materials"]]

    # Collect primitives in canonical Weapon-Local coordinates (+X Left, +Y Up, +Z Forward)
    # Note: build_em_pistol.py exported with export_yup=True from (x_w, -z_w, y_w) -> GLB is ALREADY exact Weapon-Local!
    blocks_by_mat: dict[str, list[tuple[np.ndarray, np.ndarray]]] = {}

    def visit(node_idx: int, parent: np.ndarray):
        node = gltf["nodes"][node_idx]
        m = parent @ vsx.matrice(node)
        name = node.get("name", "")
        if "mesh" in node:
            if name not in PART_MAP:
                raise ValueError(f"Unexpected GLB node name: {name!r}")
            part_id = PART_MAP[name]
            lin = m[:3, :3]
            nlin = np.linalg.inv(lin).T
            det = float(np.linalg.det(lin))
            for prim in gltf["meshes"][node["mesh"]]["primitives"]:
                mat_name = mat_names_glb[prim.get("material", 0)].split(".")[0]
                if mat_name not in MATERIAL_SPECS:
                    raise ValueError(f"Unexpected GLB material: {mat_name!r}")
                at = prim["attributes"]
                get = lambda k: vsx.accesseur(gltf, binary, at[k]) if k in at else None
                pos = get("POSITION").astype(np.float64)
                count = len(pos)
                nrm = get("NORMAL").astype(np.float64)
                tan = get("TANGENT")
                uv0 = get("TEXCOORD_0")
                if uv0 is None:
                    uv0 = np.zeros((count, 2), dtype=np.float64)
                else:
                    uv0 = uv0.astype(np.float64)

                p = pos @ lin.T + m[:3, 3]
                n = nrm @ nlin.T
                n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
                t = np.zeros((count, 4), dtype=np.float64)
                t[:, 3] = 1.0
                if tan is not None:
                    t[:, :3] = tan[:, :3].astype(np.float64) @ lin.T
                    t[:, :3] /= np.maximum(np.linalg.norm(t[:, :3], axis=1, keepdims=True), 1e-12)
                    t[:, 3] = tan[:, 3] * (1.0 if det >= 0.0 else -1.0)
                idx = vsx.accesseur(gltf, binary, prim["indices"]).astype(np.uint32).ravel()
                if det < 0.0:
                    idx = idx.reshape(-1, 3)[:, ::-1].ravel()

                # Repair any singular UV pole tangents so every vertex has exact finite orthonormal TBN!
                t = vsx.tangentes_valides(t, n, p, uv0, idx)

                # Pack 52-byte vertex struct: 12 floats + 1 uint32 partId
                vbuf = np.empty(count, dtype=[
                    ("pos", "<3f4"), ("normal", "<3f4"), ("tangent", "<4f4"),
                    ("uv", "<2f4"), ("partId", "<u4"),
                ])
                vbuf["pos"] = p.astype(np.float32)
                vbuf["normal"] = n.astype(np.float32)
                vbuf["tangent"] = t.astype(np.float32)
                vbuf["uv"] = uv0.astype(np.float32)
                vbuf["partId"] = np.uint32(part_id)
                blocks_by_mat.setdefault(mat_name, []).append((vbuf, idx))
        for child in node.get("children", []):
            visit(child, m)

    for root_i in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        visit(root_i, np.eye(4, dtype=np.float64))

    # Merge into 1 draw per canonical material (sorted by role: 0, 1, 2, 3)
    ordered_mats = sorted(blocks_by_mat.keys(), key=lambda mn: MATERIAL_SPECS[mn][0])
    all_verts = []
    all_indices = []
    draws = []
    mat_records = []
    v_base = 0
    i_base = 0
    for mat_idx, mname in enumerate(ordered_mats):
        role, base_col, em_col, rough, metal, nscale, ao_str, tex_ids = MATERIAL_SPECS[mname]
        mat_records.append(struct.pack(
            "<4f3f4fI4i",
            *base_col, *em_col, rough, metal, nscale, ao_str, role, *tex_ids
        ))
        first_i = i_base
        for vbuf, idx in blocks_by_mat[mname]:
            all_verts.append(vbuf)
            all_indices.append(idx + np.uint32(v_base))
            v_base += len(vbuf)
            i_base += len(idx)
        draws.append((first_i, i_base - first_i, mat_idx))

    vertices = np.concatenate(all_verts)
    indices = np.concatenate(all_indices)
    lo = vertices["pos"].min(axis=0)
    hi = vertices["pos"].max(axis=0)

    # Encode 4 textures:
    #   0: 2K Albedo (fmt=0 PNG sRGB)
    #   1: 2K glTF/OpenGL Tangent Normal (fmt=1 pre-mipped BC5_UNORM via tools/city/bc.py, matching CHR1 & ShipPixel)
    #   2: 2K ORM (fmt=2 PNG linear, AO R-channel softly denoised)
    #   3: 512 Emissive (fmt=0 PNG sRGB)
    w0, h0, raw0 = png_dims(tex_dir / "pistol_albedo.png")
    w1, h1, mips1, raw1 = encode_bc5_normal_mips(tex_dir / "pistol_normal_gl.png")
    w2, h2, raw2 = pack_denoised_orm_png(tex_dir / "pistol_orm.png")
    w3, h3, raw3 = png_dims(tex_dir / "pistol_emissive.png")
    textures = [
        (w0, h0, int(round(math.log2(max(w0, h0)))) + 1, 0, raw0),
        (w1, h1, mips1, 1, raw1),
        (w2, h2, int(round(math.log2(max(w2, h2)))) + 1, 2, raw2),
        (w3, h3, int(round(math.log2(max(w3, h3)))) + 1, 0, raw3),
    ]

    # Pack 10 anchors (64 B each)
    anchor_records = []
    for name in ANCHOR_ORDER:
        a = anchors_dict[name]
        nb = name.encode("ascii")
        assert len(nb) < 24, f"Anchor name too long: {name}"
        anchor_records.append(struct.pack(
            "<24s3f3f3ff",
            nb.ljust(24, b"\0"),
            *map(float, a["pos"]),
            *map(float, a["fwd"]),
            *map(float, a["up"]),
            float(a["extra"]),
        ))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_suffix(".wpn.tmp")
    with tmp_out.open("wb") as f:
        # 64-byte header
        f.write(struct.pack(
            "<8s8I6f",
            b"WPN1\0\0\0\0",
            1,
            len(vertices),
            len(indices),
            len(draws),
            len(mat_records),
            len(textures),
            4,
            len(anchor_records),
            float(lo[0]), float(lo[1]), float(lo[2]),
            float(hi[0]), float(hi[1]), float(hi[2]),
        ))
        for w, h, mips, fmt, data in textures:
            f.write(struct.pack("<5I", w, h, mips, fmt, len(data)))
            f.write(data)
        for rec in mat_records:
            f.write(rec)
        for first_i, cnt_i, m_id in draws:
            f.write(struct.pack("<3I", first_i, cnt_i, m_id))
        for arec in anchor_records:
            f.write(arec)
        f.write(vertices.tobytes())
        f.write(indices.tobytes())
    tmp_out.replace(out_path)

    sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
    size_mb = out_path.stat().st_size / (1024.0 * 1024.0)
    print(f"Cooked {out_path} ({size_mb:.2f} MB, sha256={sha})")
    print(f"  verts={len(vertices)}, tris={len(indices)//3}, draws={len(draws)}, mats={len(mat_records)}, anchors={len(anchor_records)}")
    print(f"  bounds_mm: X=[{lo[0]*1000:.1f},{hi[0]*1000:.1f}] Y=[{lo[1]*1000:.1f},{hi[1]*1000:.1f}] Z=[{lo[2]*1000:.1f},{hi[2]*1000:.1f}]")
    print(f"  L={(hi[2]-lo[2])*1000:.1f} mm, H={(hi[1]-lo[1])*1000:.1f} mm, W={(hi[0]-lo[0])*1000:.1f} mm")
    for k, (w, h, mips, fmt, data) in enumerate(textures):
        print(f"  tex[{k}]: {w}x{h} mips={mips} fmt={fmt} ({len(data)/1024:.1f} KB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, default=Path(r"G:\ExoluneAssets\pistolet-em"))
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "assets/weapons/pistol_em.wpn")
    args = parser.parse_args()
    cook(args.src.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
