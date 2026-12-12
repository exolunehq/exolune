"""Download a curated Poly Haven CC0 3D furniture, lighting, botanical & rock prop bank for Exolune architecture.

All models and textures are CC0 (public domain) from Poly Haven's public API.
Outputs stay outside Git (default: G:/ExoluneAssets/prop-bank-cc0).
"""
from pathlib import Path
import argparse
import hashlib
import io
import json
import urllib.request
from PIL import Image, ImageDraw

USER_AGENT = 'Exolune-PropBank/1.0'

CURATED_PROPS = [
    # Living room seating & tables
    'sofa_02',
    'sofa_03',
    'mid_century_lounge_chair',
    'modern_arm_chair_01',
    'coffee_table_round_01',
    'modern_coffee_table_01',
    'modern_wooden_cabinet',
    'throw_pillows_01',
    # Dining & terrace
    'dining_chair_02',
    'round_wooden_table_01',
    'wooden_table_02',
    'outdoor_table_chair_set_01',
    # Shelving, books & decor
    'wooden_display_shelves_01',
    'steel_frame_shelves_03',
    'book_encyclopedia_set_01',
    'decorative_book_set_01',
    'ceramic_vase_01',
    'ceramic_vase_02',
    'ceramic_vase_03',
    'wooden_bowl_01',
    'tea_set_01',
    'standing_picture_frame_01',
    # Bedroom & lighting
    'side_table_01',
    'modern_ceiling_lamp_01',
    'desk_lamp_arm_01',
    # Botanical indoor & garden plants + pond rocks
    'potted_plant_01',
    'potted_plant_02',
    'potted_plant_04',
    'calathea_orbifolia_01',
    'pachira_aquatica_01',
    'fern_02',
    'rock_moss_set_01',
]


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def download_file(url: str, dst: Path, expected_md5: str | None = None):
    if dst.exists():
        if not expected_md5 or hashlib.md5(dst.read_bytes()).hexdigest() == expected_md5:
            return
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = fetch_bytes(url)
    if expected_md5 and hashlib.md5(data).hexdigest() != expected_md5:
        raise ValueError(f'MD5 mismatch for {url}')
    dst.write_bytes(data)


def download_prop(asset_id: str, out_dir: Path, res: str = '2k') -> dict | None:
    meta = json.loads(fetch_bytes(f'https://api.polyhaven.com/files/{asset_id}').decode('utf8'))
    gltf_map = meta.get('gltf', {})
    if not gltf_map:
        print(f'  SKIP {asset_id} (no glTF export, formats={list(meta.keys())})', flush=True)
        return None
    chosen_res = res if res in gltf_map else ('1k' if '1k' in gltf_map else next(iter(gltf_map.keys())))
    entry = gltf_map[chosen_res]['gltf']
    folder = out_dir / asset_id
    folder.mkdir(parents=True, exist_ok=True)
    gltf_name = Path(entry['url']).name
    gltf_path = folder / gltf_name
    download_file(entry['url'], gltf_path, entry.get('md5'))
    files = [gltf_name]
    for rel, info in entry.get('include', {}).items():
        download_file(info['url'], folder / rel, info.get('md5'))
        files.append(rel)
    # Also fetch thumbnail for quick visual review contact sheet
    thumb_path = folder / 'thumb.png'
    if not thumb_path.exists():
        try:
            thumb_path.write_bytes(fetch_bytes(f'https://cdn.polyhaven.com/asset_img/thumbs/{asset_id}.png?height=256'))
        except Exception:
            pass
    return {
        'id': asset_id,
        'license': 'CC0',
        'source': f'https://polyhaven.com/a/{asset_id}',
        'resolution': chosen_res,
        'gltf': str(gltf_path),
        'gltf_sha256': hashlib.sha256(gltf_path.read_bytes()).hexdigest(),
        'files': sorted(files),
    }


def make_contact_sheet(records, out_path: Path):
    cols = 6
    cell_w, cell_h = 260, 220
    rows = (len(records) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cell_w, rows * cell_h), (28, 30, 34))
    draw = ImageDraw.Draw(sheet)
    for idx, rec in enumerate(records):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell_w, r * cell_h
        thumb = Path(rec['gltf']).parent / 'thumb.png'
        if thumb.exists():
            im = Image.open(thumb).convert('RGB')
            im.thumbnail((cell_w - 16, cell_h - 36), Image.Resampling.LANCZOS)
            sheet.paste(im, (x0 + (cell_w - im.width) // 2, y0 + 6 + (cell_h - 36 - im.height) // 2))
        draw.text((x0 + 8, y0 + cell_h - 24), rec['id'], fill=(235, 238, 240))
    sheet.save(out_path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=Path('G:/ExoluneAssets/prop-bank-cc0'))
    p.add_argument('--res', default='2k', choices=['1k', '2k', '4k'])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    records = []
    for i, aid in enumerate(CURATED_PROPS, 1):
        print(f'[{i:02d}/{len(CURATED_PROPS)}] Downloading {aid} ({a.res})...', flush=True)
        rec = download_prop(aid, a.out, res=a.res)
        if rec is not None:
            records.append(rec)
    (a.out / 'manifest.json').write_text(json.dumps({'license': 'CC0', 'props': records}, indent=2) + '\n', encoding='utf8')
    make_contact_sheet(records, a.out / 'contact_sheet.png')
    print(f'DONE: {len(records)} CC0 AAA props saved to {a.out}', flush=True)


if __name__ == '__main__':
    main()
