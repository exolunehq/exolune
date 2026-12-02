"""Generate local FLUX.3 + BiRefNet transparent botanical foliage cutouts and PBR maps.

Drives a running local ComfyUI server (default http://127.0.0.1:8190) using only
native nodes (flux3-image-klein-int8-convrot + qwen3vl_4b + flux2-vae + birefnet).
Outputs per species under --out/<species>/:
  - raw.png          : 1024x1024 FLUX.3 studio render
  - cutout_rgba.png  : BiRefNet alpha cutout with RGB edge bleed padding
  - cutout_normal.png: Botanical vein/needle tangent-space normal map
  - cutout_mask.png  : AO (R), botanical roughness (G), subsurface mask (B)
  - cutout.json      : Prompt, seed, and SHA-256 provenance
Plus --out/cutouts_sheet.png for immediate visual inspection.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import time
import urllib.error
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent

STUDIO_TAIL = (
    " Isolated flat front view for a AAA first-person exploration game foliage texture card. "
    "The shoot grows upward from its short brown woody stem entering at the bottom center, "
    "filling about seventy-five percent of the square frame with generous clean empty margin on all sides so no leaf tip touches the border. "
    "Soft even neutral diffuse studio illumination with zero cast shadows, crisp fine botanical edges and subtle leaf vein detail. "
    "Completely plain uniform pale grey studio background. "
    "No whole tree, no trunk, no soil, no ground, no pot, no shadow on background, no frame, no text, no watermark."
)

SPECIES_PROMPTS = {
    "boreal_spruce": (
        41011,
        "One single isolated Norway spruce (Picea abies) feathery conifer needle spray branchlet, "
        "a slender dark russet-brown forked woody shoot densely clothed with hundreds of short crisp dark boreal spruce-green needles "
        "radiating naturally along three forked sub-twigs in an irregular asymmetric organic conifer bough fan, "
        "deep natural forest pine-green needles with subtle fresh olive tips and crisp dark gaps between needle clusters."
        + STUDIO_TAIL,
    ),
    "boreal_scots_pine": (
        41022,
        "One single isolated Scots pine (Pinus sylvestris) organic pine needle branchlet cluster, "
        "a short crooked scaly orange-brown woody pine twig forking into three tufted tips bursting with dense radiating fans of long slender blue-green pine needles, "
        "natural organic needle tufts with airy irregular silhouette and rich muted boreal blue-green conifer colour."
        + STUDIO_TAIL,
    ),
    "temperate_birch": (
        41033,
        "One single isolated European silver birch (Betula pendula) slender leafy twig branchlet, "
        "a delicate dark chocolate-brown curving twig branching into fine petioles carrying nine individually readable diamond-ovate silver birch leaves "
        "with crisp doubly-serrated toothed edges, pointed tips, delicate pinnate veins, natural medium warm-olive and sunlit forest-green tones, "
        "arranged with airy organic spacing and natural asymmetry."
        + STUDIO_TAIL,
    ),
    "savanna_acacia": (
        41044,
        "One single isolated African umbrella thorn acacia (Vachellia tortilis) feathery bipinnate foliage sprig, "
        "a slender grey-brown thorny twig branching into six delicate feathery fern-like compound leaves composed of tiny crisp dusty-olive green leaflets, "
        "airy delicate sunlit silhouette with abundant fine openings between tiny leaflet rows, natural dry savanna olive-green colour."
        + STUDIO_TAIL,
    ),
    "tropical_tree_fern": (
        41055,
        "One single isolated rainforest Cyathea tree-fern compound frond segment, "
        "a slender dark fibrous central stem rising from the bottom center with lush deep emerald-green opposite divided pinnae "
        "tapering gracefully into a delicate pointed fern tip, each leaflet finely serrated with subtle rib venation and crisp airy gaps between pinnae, "
        "rich natural humid tropical forest-green colour, not neon."
        + STUDIO_TAIL,
    ),
    "tropical_palm": (
        41066,
        "One single isolated tropical feather palm (Cocos nucifera) arching frond tip section, "
        "a slender pale olive-green central midrib rising from the bottom center with long graceful lance-shaped deep tropical-green palm leaflets "
        "sweeping outward on both sides with natural slight irregularity and crisp pointed leaflet tips, rich natural tropical emerald-olive colour."
        + STUDIO_TAIL,
    ),
    "boreal_shrub": (
        41077,
        "One single isolated boreal tundra dwarf birch and bilberry (Betula nana) woody leafy twiglet, "
        "a gnarled dark-brown thin woody stem branching irregularly into three small sub-twigs bearing dense clusters of small rounded scalloped deep forest-green "
        "and muted olive-moss leaves with fine veins and natural organic asymmetry, rich dark Nordic tundra foliage tones."
        + STUDIO_TAIL,
    ),
    "steppe_sagebrush": (
        41088,
        "One single isolated wild big sagebrush (Artemisia tridentata) woody steppe sprig, "
        "a gnarled silvery grey-brown fibrous twig forking into irregular dusty-green branchlets covered in dense soft narrow wedge-shaped three-lobed sagebrush leaves, "
        "authentic muted silvery sage-green and pale grey-olive desert-steppe foliage colour with velvety botanical texture."
        + STUDIO_TAIL,
    ),
    "steppe_caragana": (
        41099,
        "One single isolated dry steppe scrub shrub (Caragana arborescens) woody leafy sprig, "
        "a crooked grey-ochre thorny branchlet carrying airy sprays of tiny oval warm olive-green and dry khaki-green compound pinnate leaves, "
        "authentic sun-baked semi-arid steppe shrub foliage with crisp tiny leaves and open woody gaps."
        + STUDIO_TAIL,
    ),
    "montane_juniper": (
        41110,
        "One single isolated alpine dwarf juniper (Juniperus communis nana) dense prickly evergreen needle sprig, "
        "a crooked reddish-brown woody mountain stem splitting into irregular bushy sub-twigs packed with short spiky deep mossy blue-green juniper needles "
        "and a few tiny dusty slate-blue juniper berries, rugged organic alpine krummholz character."
        + STUDIO_TAIL,
    ),
    "montane_willow": (
        41121,
        "One single isolated alpine dwarf willow (Salix reticulata / Salix glauca) woody leafy twiglet, "
        "a dark twisted mountain woody twig bearing seven small elliptical-lanceolate silky grey-green and muted olive alpine leaves with prominent fine veins, "
        "rugged organic wind-sculpted high-altitude shrub foliage with natural gaps."
        + STUDIO_TAIL,
    ),
    "desert_creosote": (
        41132,
        "One single isolated desert creosote bush (Larrea tridentata) gnarly dryland woody sprig, "
        "a dark grey-brown crooked resinous twig branching into slender airy desert shoots bearing dense clusters of tiny paired waxy olive-bronze and warm khaki-green resinous leaflets, "
        "authentic sun-baked arid desert scrub character with delicate airy gaps between tiny twigs."
        + STUDIO_TAIL,
    ),
    "desert_saltbush": (
        41143,
        "One single isolated arid fourwing saltbush (Atriplex canescens) woody desert shrub sprig, "
        "a gnarled pale silver-grey fibrous desert twig forking irregularly into dense soft narrow dusty grey-green and pale silvery-ochre leathery desert leaves, "
        "authentic dryland scrub silhouette with muted dusty botanical colours and fine surface texture."
        + STUDIO_TAIL,
    ),
    "dryland_olive": (
        41154,
        "One single isolated wild Mediterranean olive tree (Olea europaea) leafy branchlet, "
        "a crooked pale silvery-grey gnarled woody twig carrying twelve slender lance-shaped leathery olive leaves showing deep muted dusty-olive upper surfaces "
        "and soft silvery-green undersides with subtle central veins, authentic dryland sunlit canopy foliage."
        + STUDIO_TAIL,
    ),
    "savanna_bushwillow": (
        41165,
        "One single isolated African savanna bushwillow / marula (Combretum molle) leafy woody branchlet, "
        "a slender warm grey-brown crooked twig carrying nine oval leathery warm savanna olive-green and sun-warmed khaki-green leaves with subtle netted venation "
        "and slightly wavy organic margins, airy natural spacing suitable for a dry savanna woodland canopy."
        + STUDIO_TAIL,
    ),
    "temperate_hazel": (
        41176,
        "One single isolated European woodland hazel (Corylus avellana) leafy shrub branchlet, "
        "a slender warm grey-brown woody twig bearing six broad rounded-heart-shaped doubly-serrated rich woodland forest-green hazel leaves "
        "with crisp pleated pinnate veins and pointed tips, lush organic understory foliage with natural gaps."
        + STUDIO_TAIL,
    ),
    "temperate_dogwood": (
        41187,
        "One single isolated European woodland red dogwood (Cornus sanguinea) leafy shrub branchlet, "
        "a slender reddish-brown organic twig bearing seven oval-pointed deep woodland green leaves with distinctive curving arcuate veins "
        "and subtle warm russet-olive margin tinting, natural airy understory shrub spacing."
        + STUDIO_TAIL,
    ),
    "tropical_piper": (
        41198,
        "One single isolated tropical rainforest pepper shrub (Piper auritum / Piper aduncum) leafy branchlet, "
        "a slender knotted dark-green woody stem bearing six lush broad heart-ovate glossy deep rainforest emerald-green leaves "
        "with crisp sunken pinnate veins and subtle drip tips, rich humid tropical understory tone, not neon."
        + STUDIO_TAIL,
    ),
    "tropical_psychotria": (
        41209,
        "One single isolated tropical rainforest understory shrub (Psychotria) leafy branchlet, "
        "a slender dark olive-brown woody twig bearing seven glossy deep jungle-green elliptical-pointed leathery leaves "
        "with prominent pale central midribs and crisp curved lateral veins, authentic lush rainforest foliage."
        + STUDIO_TAIL,
    ),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class ComfyClient:
    def __init__(self, url: str, comfy_root: Path):
        self.url = url.rstrip("/")
        self.comfy_root = comfy_root.resolve()

    def call(self, route: str, body=None):
        data = json.dumps(body).encode("utf8") if body is not None else None
        req = urllib.request.Request(
            f"{self.url}/{route}",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"ComfyUI HTTP {err.code}: {err.read().decode(errors='replace')}") from err

    def wait_ready(self, timeout_s: float = 90.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                stats = self.call("system_stats")
                if "system" in stats:
                    return stats
            except Exception:
                time.sleep(1.5)
        raise TimeoutError(f"ComfyUI at {self.url} did not become ready within {timeout_s}s")

    def run_graph(self, prompt_dict: dict, target_node: str) -> Path:
        body = {"prompt": prompt_dict, "client_id": "exolune-iter3-cutouts"}
        resp = self.call("prompt", body)
        if resp.get("node_errors"):
            raise RuntimeError(f"ComfyUI node_errors: {resp['node_errors']}")
        pid = resp["prompt_id"]
        while True:
            hist = self.call(f"history/{pid}")
            if pid in hist:
                break
            time.sleep(1.5)
        entry = hist[pid]
        if entry["status"]["status_str"] != "success":
            raise RuntimeError(f"ComfyUI execution failed: {entry['status']}")
        items = entry["outputs"][target_node]["images"]
        item = items[0]
        src = self.comfy_root / item["type"] / item.get("subfolder", "") / item["filename"]
        return src.resolve()

    def release(self):
        try:
            self.call("free", {"unload_models": True, "free_memory": True})
            time.sleep(1.0)
        except Exception:
            pass


def build_flux_text_graph(prompt_text: str, seed: int, prefix: str, size: int = 1024) -> dict:
    tpl = json.loads((HERE / "templates" / "reference.json").read_text(encoding="utf8"))
    p = tpl["prompt"]
    for nid in ("10", "11", "12", "13", "14"):
        p.pop(nid, None)
    p["4"]["inputs"]["text"] = prompt_text
    p["6"]["inputs"].update(width=size, height=size)
    p["7"]["inputs"].update(seed=seed, steps=16, positive=["4", 0], negative=["5", 0])
    p["9"]["inputs"]["filename_prefix"] = prefix
    return p


def build_alpha_graph(comfy_input_rel: str, prefix: str) -> dict:
    tpl = json.loads((HERE / "templates" / "alpha.json").read_text(encoding="utf8"))
    p = tpl["prompt"]
    p["1"]["inputs"]["image"] = comfy_input_rel
    p["6"]["inputs"]["filename_prefix"] = prefix
    return p


def pad_and_build_pbr(rgba_path: Path, out_dir: Path):
    """Pad RGB bleed into transparent pixels and synthesize botanical normal & PBR mask maps."""
    img = Image.open(rgba_path).convert("RGBA")
    arr = np.asarray(img, dtype=np.float32) / 255.0
    rgb = arr[:, :, :3].copy()
    alpha = arr[:, :, 3].copy()

    # Clean tiny stray specks outside main silhouette and de-fringe grey studio halo at edges
    # Gently erode semi-transparent pale-grey background fringes without thinning delicate needles
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    grey_halo = (alpha < 0.72) & (lum > 0.62) & (sat < 0.09)
    alpha[grey_halo] *= 0.25
    alpha = np.clip((alpha - 0.08) / 0.86, 0.0, 1.0)

    # Edge-bleed RGB outward 16 pixels from solid interior so mipmaps never bleed grey
    solid = alpha > 0.55
    known = solid.copy()
    padded = rgb.copy()
    # Replace low-alpha fringe colours with nearest opaque leaf colour first
    for _ in range(20):
        expanded = known.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            y0, y1 = max(0, dy), min(known.shape[0], known.shape[0] + dy)
            x0, x1 = max(0, dx), min(known.shape[1], known.shape[1] + dx)
            take = (~expanded[y0:y1, x0:x1]) & known[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
            padded[y0:y1, x0:x1][take] = padded[y0 - dy:y1 - dy, x0 - dx:x1 - dx][take]
            expanded[y0:y1, x0:x1] |= take
        known = expanded

    # Blend edge RGB slightly toward padded interior so translucent margins stay rich green
    edge_mix = np.clip((0.80 - alpha) / 0.55, 0.0, 1.0) * (alpha > 0.02)
    final_rgb = rgb * (1.0 - edge_mix[:, :, None]) + padded * edge_mix[:, :, None]
    final_rgb[alpha <= 0.02] = padded[alpha <= 0.02]

    out_rgba = np.concatenate([np.clip(final_rgb, 0, 1), alpha[:, :, None]], axis=-1)
    rgba_img = Image.fromarray((out_rgba * 255.0 + 0.5).astype(np.uint8), "RGBA")
    rgba_img.save(out_dir / "cutout_rgba.png")

    # Botanical normal map: combine fine vein/needle luminance relief + broad organic pillow curvature
    gray = 0.2126 * final_rgb[:, :, 0] + 0.7152 * final_rgb[:, :, 1] + 0.0722 * final_rgb[:, :, 2]
    gray_img = Image.fromarray((np.clip(gray, 0, 1) * 255).astype(np.uint8), "L")
    blur_fine = np.asarray(gray_img.filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.float32) / 255.0
    blur_med = np.asarray(gray_img.filter(ImageFilter.GaussianBlur(radius=4.5)), dtype=np.float32) / 255.0
    alpha_img = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8), "L")
    pillow = np.asarray(alpha_img.filter(ImageFilter.GaussianBlur(radius=10.0)), dtype=np.float32) / 255.0

    # Micro vein height + medium blade contour + gentle silhouette pillow
    height = 0.45 * (blur_fine - blur_med) + 0.30 * blur_med + 0.35 * pillow
    dy, dx = np.gradient(height)
    nx = -dx * 5.2
    ny = -dy * 5.2
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    normal_rgb = np.stack([nx * 0.5 + 0.5, -ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    Image.fromarray((np.clip(normal_rgb, 0, 1) * 255.0 + 0.5).astype(np.uint8), "RGB").save(
        out_dir / "cutout_normal.png"
    )

    # Botanical PBR mask: R=AO, G=roughness (waxy leaves 0.44-0.60, matte brown stems ~0.82), B=transmission
    greenness = np.clip((final_rgb[:, :, 1] - np.maximum(final_rgb[:, :, 0] * 0.85, final_rgb[:, :, 2])) * 4.5 + 0.35, 0.0, 1.0)
    ao = np.clip(0.76 + 0.24 * np.clip(blur_med * 1.45, 0.0, 1.0), 0.72, 1.0)
    rough = np.clip(0.80 - 0.30 * greenness + 0.12 * (blur_med - blur_fine), 0.42, 0.86)
    trans = np.clip(0.12 + 0.74 * greenness, 0.08, 0.88)
    mask_rgb = np.stack([ao, rough, trans], axis=-1)
    Image.fromarray((np.clip(mask_rgb, 0, 1) * 255.0 + 0.5).astype(np.uint8), "RGB").save(
        out_dir / "cutout_mask.png"
    )


def make_contact_sheet(out_root: Path, names: list[str]):
    cols = 4
    rows = (len(names) + cols - 1) // cols
    cell = 320
    sheet = Image.new("RGB", (cols * cell, rows * cell), (36, 38, 42))
    draw = ImageDraw.Draw(sheet)
    # Checkerboard tile
    cb = Image.new("RGB", (cell, cell))
    cb_arr = np.zeros((cell, cell, 3), dtype=np.uint8)
    yy, xx = np.mgrid[:cell, :cell]
    check = ((xx // 16) + (yy // 16)) % 2 == 0
    cb_arr[check] = (72, 76, 82)
    cb_arr[~check] = (52, 56, 62)
    cb = Image.fromarray(cb_arr, "RGB")

    for idx, name in enumerate(names):
        p = out_root / name / "cutout_rgba.png"
        if not p.is_file():
            continue
        r, c = divmod(idx, cols)
        tile = cb.copy()
        fg = Image.open(p).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
        tile.paste(fg, (0, 0), fg)
        sheet.paste(tile, (c * cell, r * cell))
        draw.rectangle([c * cell + 4, r * cell + 4, c * cell + 210, r * cell + 24], fill=(15, 18, 22))
        draw.text((c * cell + 10, r * cell + 8), name, fill=(235, 245, 220))
    sheet.save(out_root / "cutouts_sheet.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--comfy-url", default="http://127.0.0.1:8190")
    parser.add_argument("--comfy-root", type=Path, default=Path("E:/ComfyUI"))
    parser.add_argument("--only", nargs="*", help="Optional subset of species names to generate or regenerate")
    parser.add_argument("--force", action="store_true", help="Regenerate even if cutout_rgba.png exists")
    parser.add_argument("--seed-offset", type=int, default=0)
    args = parser.parse_args()

    out_root = args.out.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    targets = args.only if args.only else list(SPECIES_PROMPTS.keys())

    comfy = ComfyClient(args.comfy_url, args.comfy_root)
    print("Waiting for ComfyUI...", flush=True)
    comfy.wait_ready(120.0)
    print("ComfyUI ready.", flush=True)

    input_dir = args.comfy_root / "input" / "exolune_iter3_cutouts"
    input_dir.mkdir(parents=True, exist_ok=True)

    for idx, name in enumerate(targets, 1):
        seed, prompt = SPECIES_PROMPTS[name]
        seed += args.seed_offset
        sp_dir = out_root / name
        sp_dir.mkdir(parents=True, exist_ok=True)
        rgba_out = sp_dir / "cutout_rgba.png"
        if rgba_out.is_file() and not args.force:
            print(f"[{idx}/{len(targets)}] {name}: reusing existing cutout", flush=True)
            continue

        t0 = time.monotonic()
        print(f"[{idx}/{len(targets)}] {name}: FLUX.3 generating (seed {seed})...", flush=True)
        flux_graph = build_flux_text_graph(prompt, seed, f"Exolune/iter3_cutouts/{name}_raw", 1024)
        raw_src = comfy.run_graph(flux_graph, "9")
        raw_dst = sp_dir / "raw.png"
        shutil.copyfile(raw_src, raw_dst)

        # Upload to ComfyUI input and run BiRefNet
        in_name = f"{name}_{seed}.png"
        shutil.copyfile(raw_dst, input_dir / in_name)
        print(f"[{idx}/{len(targets)}] {name}: BiRefNet matting...", flush=True)
        alpha_graph = build_alpha_graph(f"exolune_iter3_cutouts/{in_name}", f"Exolune/iter3_cutouts/{name}_rgba")
        alpha_src = comfy.run_graph(alpha_graph, "6")
        raw_rgba = sp_dir / "birefnet_rgba.png"
        shutil.copyfile(alpha_src, raw_rgba)

        pad_and_build_pbr(raw_rgba, sp_dir)
        meta = {
            "species": name,
            "seed": seed,
            "prompt": prompt,
            "raw_sha256": sha256(raw_dst),
            "cutout_rgba_sha256": sha256(rgba_out),
            "cutout_normal_sha256": sha256(sp_dir / "cutout_normal.png"),
            "cutout_mask_sha256": sha256(sp_dir / "cutout_mask.png"),
            "elapsed_s": round(time.monotonic() - t0, 1),
        }
        (sp_dir / "cutout.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")
        print(f"[{idx}/{len(targets)}] {name}: done in {meta['elapsed_s']}s", flush=True)

    comfy.release()
    make_contact_sheet(out_root, list(SPECIES_PROMPTS.keys()))
    print("Contact sheet written:", out_root / "cutouts_sheet.png", flush=True)


if __name__ == "__main__":
    main()
