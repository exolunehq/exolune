"""Verify fitted photovoltaic surfaces across all 5 native CITYLIB1 LODs for 1..N buildings.

Generalizes tools/city/check_fitted_lods.py to audit every building in a unified city bank
whose source.json declares roof_laminate (supporting 1, 2, or N PV fields, including both
disk fields with euler==1 and ring fields around an oculus with euler==0), and runs the
immutable tools/city/check_fitted_lods.py on shell_house V10 to guarantee zero regression.

python tools/city/check_batch_lods.py BANK [--out fitted-batch-lods.json]
Requires NumPy and Shapely 2. Runs after cook.py, without Blender or a GPU.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np

if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")
import shapely as sh

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import check_fitted_lods as base_lods


def count_border_loops(border: np.ndarray) -> int:
    """Count closed simple boundary loops formed by border segments (N, 2, 3)."""
    if not len(border):
        return 0
    pts, ix = np.unique(border.reshape(-1, 3), axis=0, return_inverse=True)
    edges = ix.reshape(-1, 2)
    adj = {}
    for a, b in edges:
        a, b = int(a), int(b)
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    visited = set()
    loops = 0
    for start in adj:
        if start in visited:
            continue
        stack = [start]
        comp = []
        while stack:
            u = stack.pop()
            if u in visited:
                continue
            visited.add(u)
            comp.append(u)
            for v in adj[u]:
                if v not in visited:
                    stack.append(v)
        if comp and all(len(adj[u]) == 2 for u in comp):
            loops += 1
        else:
            loops += 100  # Open or branched boundary
    return loops


def connected_components(triangles: np.ndarray) -> list[np.ndarray]:
    """Split (T, 3, 3) triangles into edge-adjacent connected sheets."""
    if not len(triangles):
        return []
    _, ix = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    f = ix.reshape(-1, 3)
    edges = np.sort(np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]])), axis=1)
    _, inverse = np.unique(edges, axis=0, return_inverse=True)
    parent = list(range(len(f)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first = {}
    for i, edge in enumerate(inverse.ravel()):
        face = i % len(f)
        parent[root(face)] = root(first.setdefault(int(edge), face))

    groups = {}
    for face in range(len(f)):
        groups.setdefault(root(face), []).append(face)
    return [triangles[np.asarray(ids, dtype=int)] for ids in groups.values()]


def read_model_levels(bank: Path, report: dict, materials: dict, vertices: np.memmap, indices: np.memmap,
                      master: Path, spec: dict):
    """Extract [panels, frames, roof] triangle arrays for all 5 LODs of one model."""
    raw = master.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    matches = [m for m in report["models"] if m["source_sha256"] == digest]
    if len(matches) != 1:
        raise ValueError(f"Master {master} not uniquely present in {bank / 'library.json'}")
    model = matches[0]
    if len(model["levels"]) != 5:
        raise ValueError(f"{model['id']}: expected 5 LOD levels, got {len(model['levels'])}")

    glb = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    slots = materials["mapping"][model["id"]]
    node_names = (spec["cells"], spec["edging"], spec["support"])
    parts = []
    for name in node_names:
        obj = next((n for n in glb["nodes"] if n.get("name") == name), None)
        if obj is None:
            raise ValueError(f"{model['id']}: GLB missing roof_laminate node {name!r}")
        prims = glb["meshes"][obj["mesh"]]["primitives"]
        if len(prims) != 1:
            raise ValueError(f"{model['id']}: expected single primitive for {name!r}, got {len(prims)}")
        prim = prims[0]
        slot = slots[glb["materials"][prim["material"]]["name"]]
        parts.append((slot, glb["accessors"][prim["indices"]]["count"] // 3))

    levels = []
    for level, lod in enumerate(model["levels"]):
        start = lod["first_index"]
        tri = indices[start:start + lod["indices"]].reshape(-1, 3)
        mat = vertices[tri[:, 0], 8]
        runs = np.split(tri, np.flatnonzero(np.diff(mat)) + 1)
        ids = [int(round(float(vertices[r[0, 0], 8]))) for r in runs]

        adj = [i for i in range(len(runs) - 1) if ids[i:i + 2] == [parts[0][0], parts[1][0]]]
        if len(adj) == 1:
            panel_run, frame_run = runs[adj[0]], runs[adj[0] + 1]
        else:
            p_hits = [i for i, slot in enumerate(ids) if slot == parts[0][0]]
            if len(p_hits) != 1:
                raise ValueError(f"{model['id']} LOD{level}: cannot isolate solar_pv_arrays run ({p_hits})")
            panel_run = runs[p_hits[0]]
            p_xyz = vertices[panel_run, :3]
            p_lo, p_hi = p_xyz.min((0, 1)) - 0.5, p_xyz.max((0, 1)) + 0.5
            f_hits = [
                i for i, slot in enumerate(ids)
                if slot == parts[1][0]
                and (vertices[runs[i], :3].max((0, 1)) >= p_lo).all()
                and (vertices[runs[i], :3].min((0, 1)) <= p_hi).all()
            ]
            if level == 0 and len(f_hits) > 1:
                f_hits = [i for i in f_hits if len(runs[i]) == parts[1][1]]
            if not f_hits:
                raise ValueError(f"{model['id']} LOD{level}: cannot isolate solar_pv_frames run")
            frame_run = np.concatenate([runs[i] for i in f_hits], axis=0)

        s_hits = [i for i, slot in enumerate(ids) if slot == parts[2][0]]
        if len(s_hits) != 1:
            if level == 0:
                s_hits = [i for i in s_hits if len(runs[i]) == parts[2][1]]
            if len(s_hits) != 1:
                raise ValueError(f"{model['id']} LOD{level}: cannot isolate support shell run ({s_hits})")
        roof_run = runs[s_hits[0]]

        chosen = [panel_run, frame_run, roof_run]
        if level == 0 and any(len(r) != n for r, (_, n) in zip(chosen, parts)):
            got = [len(r) for r in chosen]
            exp = [n for _, n in parts]
            raise ValueError(f"{model['id']}: LOD0 draw ranges differ from master GLB (got={got}, expected={exp})")
        levels.append([vertices[r, :3].astype("f8") for r in chosen])
    return model, levels


def assign_fields(panels: np.ndarray, frames: np.ndarray, fields: list[dict]):
    """Partition panel and frame triangles across 1..N declared roof_laminate fields."""
    n_fields = len(fields)
    if n_fields == 1:
        return [(0, panels, frames)]

    polys = [sh.Polygon(f["outline"]) for f in fields]
    z_bands = [f["height"] for f in fields]

    def best_field_for_centroid(centroid: np.ndarray) -> int:
        pt = sh.Point(float(centroid[0]), float(centroid[1]))
        cz = float(centroid[2])
        best_i, best_score = 0, float("inf")
        for i, (poly, band) in enumerate(zip(polys, z_bands)):
            dxy = float(poly.distance(pt))
            dz = 0.0 if band[0] - 0.5 <= cz <= band[1] + 0.5 else min(abs(cz - band[0]), abs(cz - band[1]))
            score = dxy + 5.0 * dz
            if score < best_score:
                best_score, best_i = score, i
        return best_i

    p_buckets = [[] for _ in range(n_fields)]
    for comp in connected_components(panels):
        c = comp.reshape(-1, 3).mean(0)
        p_buckets[best_field_for_centroid(c)].append(comp)

    # Precompute border edge sets per panel bucket to match each frame component by exact seam edges.
    panel_border_keys = []
    panel_arrays = []
    for bucket in p_buckets:
        if bucket:
            arr = np.concatenate(bucket, axis=0)
            _, _, border = base_lods.topology(arr)
            keys = {tuple(e.ravel()) for e in border}
        else:
            arr = np.zeros((0, 3, 3), dtype="f8")
            keys = set()
        panel_arrays.append(arr)
        panel_border_keys.append(keys)

    f_buckets = [[] for _ in range(n_fields)]
    for comp in connected_components(frames):
        _, edges, _ = base_lods.topology(comp)
        ekeys = {tuple(e.ravel()) for e in edges}
        overlaps = [len(ekeys & pkeys) for pkeys in panel_border_keys]
        if max(overlaps) > 0:
            owner = int(np.argmax(overlaps))
        else:
            owner = best_field_for_centroid(comp.reshape(-1, 3).mean(0))
        f_buckets[owner].append(comp)

    result = []
    for i in range(n_fields):
        f_arr = np.concatenate(f_buckets[i], axis=0) if f_buckets[i] else np.zeros((0, 3, 3), dtype="f8")
        result.append((i, panel_arrays[i], f_arr))
    return result


def check_field(panel: np.ndarray, frame: np.ndarray, roof: np.ndarray, field_meta: dict) -> dict:
    """Audit one PV field (disk euler==1 or oculus ring euler==0) against its reduced roof."""
    if not len(panel) or not len(frame):
        return dict(passed=False, error="Missing panel or frame triangles")

    active, _, border = base_lods.topology(panel)
    bezel, edges, rim = base_lods.topology(frame)
    keys = {tuple(e.ravel()) for e in edges}
    free = border[[tuple(e.ravel()) not in keys for e in border]]
    dz, cuts = base_lods.overlap(panel, roof)

    shear = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.271, 0.319, 1.0]])
    slant = frame @ shear
    _, contacts = base_lods.overlap(panel @ shear, slant)
    _, self_cuts = base_lods.overlap(slant, slant)

    seam = {tuple(e.ravel()) for e in border}
    lip = rim[[tuple(e.ravel()) not in seam for e in rim]]
    reveal = base_lods.skirt_reveal(lip, roof) if not len(free) else None
    exposed = reveal is not None and reveal > 1e-5
    reversed_faces = int((base_lods.normals(panel)[:, 2] <= 0).sum())

    border_loops = count_border_loops(border)
    expected_euler = 2 - border_loops
    is_ring = bool(field_meta.get("ring")) or border_loops == 2
    euler_ok = (border_loops in (1, 2)) and (active["euler"] == expected_euler)
    frame_sheets_ok = (bezel["sheets"] in (1, 2)) if is_ring else (bezel["sheets"] == 1)

    valid = (
        len(border) > 0
        and not len(free)
        and not reversed_faces
        and not contacts
        and not self_cuts
        and not exposed
        and dz is not None
        and dz > 0
        and euler_ok
        and active["sheets"] == 1
        and frame_sheets_ok
        and not active["nonmanifold_edges"]
        and not active["branched_border"]
        and not bezel["nonmanifold_edges"]
        and not bezel["branched_border"]
    )
    return dict(
        passed=bool(valid),
        topology_kind="ring" if is_ring else "disk",
        border_loops=border_loops,
        panel=active,
        frame=bezel,
        border_edges=len(border),
        unmatched_edges=len(free),
        sampled_max_gap_mm=round(1000.0 * base_lods.sampled_gap(free, frame), 3),
        downward_faces=reversed_faces,
        frame_crossings=contacts,
        roof_crossings=cuts,
        frame_self_crossings=self_cuts,
        exposed_skirt=exposed,
        sampled_skirt_z_mm=round(1000.0 * reveal, 3) if reveal is not None and np.isfinite(reveal) else None,
        min_roof_clearance_z_mm=None if dz is None else round(dz * 1000.0, 3),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--overrides", type=Path, help="Defaults to BANK/overrides.json")
    parser.add_argument("--models", default="", help="Optional comma-separated model IDs to audit")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-shell-regression", action="store_true", help="Skip immutable check_fitted_lods.py on shell_house")
    args = parser.parse_args()

    bank = args.bank.resolve()
    overrides_path = args.overrides or (bank / "overrides.json")
    overrides = json.loads(overrides_path.read_text(encoding="utf8"))
    report = json.loads((bank / "library.json").read_text(encoding="utf8"))
    materials = json.loads((bank / "materials.json").read_text(encoding="utf8"))

    lib_path = bank / "library.bin"
    with lib_path.open("rb") as f:
        tag, version, _, _, nv, ni = struct.unpack("<8s5I", f.read(28))
        f.seek(0)
        if tag != b"CITYLIB1" or version != 5 or hashlib.file_digest(f, "sha256").hexdigest() != report["library_sha256"]:
            raise ValueError("Incompatible or stale library.bin")
    offset = lib_path.stat().st_size - ni * 4 - nv * 48
    vertices = np.memmap(lib_path, dtype="<f4", mode="r", offset=offset, shape=(nv, 12))
    indices = np.memmap(lib_path, dtype="<u4", mode="r", offset=offset + nv * 48, shape=(ni,))

    filter_ids = {m.strip() for m in args.models.split(",") if m.strip()}
    model_results = []
    skipped_no_pv = []
    all_passed = True

    for model_entry in report["models"]:
        mid = model_entry["id"]
        if model_entry.get("kind") == "interior_prop":
            continue
        if filter_ids and mid not in filter_ids:
            continue
        master_str = overrides.get(mid)
        if not master_str:
            continue
        master = Path(master_str)
        smeta_path = master.parent / "source.json"
        if not smeta_path.is_file():
            continue
        smeta = json.loads(smeta_path.read_text(encoding="utf8"))
        spec = smeta.get("roof_laminate")
        if not spec or not spec.get("fields"):
            if smeta.get("furnished_contacts"):
                skipped_no_pv.append(mid)
            continue

        model, levels = read_model_levels(bank, report, materials, vertices, indices, master, spec)
        span = np.ptp(model["bounds_z_up"], axis=0)
        fields = spec["fields"]
        print(f"\n=== {mid} ({len(fields)} PV field(s)) ===")
        print("LOD field  kind  unmatched   gap_mm   clearance_z_mm   frame_cuts  roof_cuts  euler  sheets  status")
        lod_rows = []
        min_clearances = []
        model_ok = True
        for level, (panels, frames, roof) in enumerate(levels):
            threshold = (None, 520, 260, 115, 42)[level]
            start = 0 if not level else round(float(span.max() * 1080 / (1.2 * threshold) + 0.15 * np.linalg.norm(span)), 2)
            row = dict(lod=level, first_visible_m_at_1080p=start, fields={})
            for fi, p, f in assign_fields(panels, frames, fields):
                fname = fields[fi].get("name") or f"field_{fi}"
                r = check_field(p, f, roof, fields[fi])
                row["fields"][fname] = r
                if not r["passed"]:
                    model_ok = False
                if r.get("min_roof_clearance_z_mm") is not None:
                    min_clearances.append(r["min_roof_clearance_z_mm"])
                if "error" in r:
                    print(f"{level}   {fname:<6} ERR   {r['error']}")
                else:
                    print(
                        f"{level}   {fname:<6} {r['topology_kind']:<4}  "
                        f"{r['unmatched_edges']:3}/{r['border_edges']:<3}   "
                        f"{r['sampled_max_gap_mm']:8.3f} {str(r['min_roof_clearance_z_mm']):>13}  "
                        f"{r['frame_crossings']:11} {r['roof_crossings']:10}  "
                        f"{r['panel']['euler']:5}  {r['panel']['sheets']}/{r['frame']['sheets']:<4}  "
                        f"{'pass' if r['passed'] else 'FAIL'}"
                    )
            lod_rows.append(row)
        if not model_ok:
            all_passed = False
        model_results.append(dict(
            id=mid,
            source_sha256=model["source_sha256"],
            field_count=len(fields),
            passed=model_ok,
            min_clearance_mm=round(min(min_clearances), 3) if min_clearances else None,
            levels=lod_rows,
        ))

    # Run unchanged tools/city/check_fitted_lods.py on shell_house V10 for zero-regression guarantee
    shell_regression = None
    if not args.no_shell_regression and "shell_house" in overrides and (not filter_ids or "shell_house" in filter_ids):
        print("\n=== shell_house V10 immutable regression check (check_fitted_lods.py) ===")
        proc = subprocess.run(
            [sys.executable, "-u", str(HERE / "check_fitted_lods.py"), str(bank), str(overrides["shell_house"])],
            capture_output=True,
            text=True,
        )
        print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        shell_regression = dict(returncode=proc.returncode, passed=(proc.returncode == 0))
        if proc.returncode != 0:
            all_passed = False

    summary = dict(
        bank=str(bank),
        library_sha256=report["library_sha256"],
        passed=all_passed,
        audited_models=[m["id"] for m in model_results],
        furnished_without_roof_laminate=skipped_no_pv,
        shell_house_v10_regression=shell_regression,
        models=model_results,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(f"\nBatch PV LOD audit: {'PASS' if all_passed else 'FAIL'} ({len(model_results)} model(s) audited)", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
