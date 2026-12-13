"""Download the 5 curated 2K Poly Haven CC0 PBR ground texture sets for Exolune city grounds.

All textures are CC0 (public domain) from Poly Haven's public API and stay outside Git
under G:\\ExoluneAssets\\arch-scans\\<scan_id>\\. Existing architectural scans listed in
manifest.json are never overwritten; provenance and SHA-256/MD5 hashes are written to
ground-manifest.json.
"""
from pathlib import Path
import argparse
import hashlib
import json
import urllib.request
from PIL import Image

USER_AGENT = 'Exolune-GroundScans/1.0'
DEFAULT_OUT = Path(r'G:\ExoluneAssets\arch-scans')

# Role -> Poly Haven 2K CC0 scan mapping for city ground materials (Lot A).
GROUND_SCANS = {
    'permeable': {
        'role': 12,
        'scan': 'gravel_floor',
        'description': 'Fine warm ochre stabilized crushed gravel for garden footpaths',
    },
    'path_border': {
        'role': 13,
        'scan': 'stone_tile_wall',
        'description': 'Dressed ashlar limestone blocks for path curbs',
    },
    'common_paving': {
        'role': 14,
        'scan': 'sandstone_blocks_08',
        'description': 'Warm architectural sandstone/travertine slabs for plazas and stair treads',
    },
    'masonry': {
        'role': 26,
        'scan': 'rustic_stone_wall_02',
        'description': 'Weathered coursed dry-stone masonry for stair risers and curb skirts',
    },
    'crop': {
        'role': 27,
        'scan': 'farm_soil',
        'description': 'Rich dark tilled agricultural loam soil for terraced crop fields',
    },
}

# Preferred Poly Haven file formats matching arch-scans/manifest.json.
MAP_SPECS = [
    ('Diffuse', ('jpg', 'png')),
    ('nor_dx', ('png', 'jpg')),
    ('nor_gl', ('png', 'jpg')),
    ('arm', ('jpg', 'png')),
    ('Rough', ('jpg', 'png')),
    ('AO', ('jpg', 'png')),
]


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def download_verified(url: str, dst: Path, expected_md5: str | None = None, force: bool = False) -> tuple[str, str, int]:
    """Download `url` atomically to `dst`, verifying MD5 when supplied. Returns (md5, sha256, bytes)."""
    if dst.is_file() and not force:
        existing = dst.read_bytes()
        got_md5 = md5_bytes(existing)
        if not expected_md5 or got_md5 == expected_md5:
            return got_md5, sha256_bytes(existing), len(existing)
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = fetch_bytes(url)
    got_md5 = md5_bytes(data)
    if expected_md5 and got_md5 != expected_md5:
        raise ValueError(f'MD5 mismatch for {url}: expected {expected_md5}, got {got_md5}')
    tmp = dst.with_name(f'.{dst.name}.tmp')
    try:
        tmp.write_bytes(data)
        tmp.replace(dst)
    finally:
        if tmp.exists():
            tmp.unlink()
    return got_md5, sha256_bytes(data), len(data)


def protected_arch_scans(out_dir: Path) -> set[str]:
    """Return existing architectural scan IDs from manifest.json so we never overwrite them."""
    manifest_path = out_dir / 'manifest.json'
    if not manifest_path.is_file():
        return set()
    doc = json.loads(manifest_path.read_text(encoding='utf8'))
    return set(doc.keys()) if isinstance(doc, dict) else set()


def download_ground_scans(out_dir: Path, res: str = '2k', force: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    protected = protected_arch_scans(out_dir)
    catalog = json.loads(fetch_bytes('https://api.polyhaven.com/assets?t=textures').decode('utf8'))

    scans_out: dict[str, dict] = {}
    roles_out: dict[str, dict] = {}

    for material_name, spec in GROUND_SCANS.items():
        scan_id = spec['scan']
        if scan_id in protected:
            raise RuntimeError(f'Refusing to overwrite existing architectural scan in manifest.json: {scan_id}')
        if scan_id not in catalog:
            raise ValueError(f'Unknown Poly Haven texture asset: {scan_id}')

        print(f'[{material_name} -> {scan_id}] Querying Poly Haven {res} files...', flush=True)
        files_meta = json.loads(fetch_bytes(f'https://api.polyhaven.com/files/{scan_id}').decode('utf8'))
        folder = out_dir / scan_id
        folder.mkdir(parents=True, exist_ok=True)

        maps_record: dict[str, dict] = {}
        for map_key, formats in MAP_SPECS:
            res_table = files_meta.get(map_key, {}).get(res)
            if not isinstance(res_table, dict):
                raise ValueError(f'Missing {map_key}@{res} for {scan_id}')
            chosen = next((res_table[fmt] for fmt in formats if fmt in res_table), None)
            if not chosen:
                raise ValueError(f'No supported format {formats} for {scan_id}/{map_key}@{res}')
            url = chosen['url']
            expected_md5 = chosen.get('md5')
            dst = folder / Path(url).name
            got_md5, got_sha256, nbytes = download_verified(url, dst, expected_md5, force=force)
            with Image.open(dst) as im:
                width, height = im.size
            if (width, height) != (2048, 2048) and res == '2k':
                raise ValueError(f'Unexpected dimensions for {dst}: {width}x{height} (expected 2048x2048)')
            maps_record[map_key] = {
                'file': str(dst),
                'md5': got_md5,
                'sha256': got_sha256,
                'bytes': nbytes,
                'size': [width, height],
                'url': url,
            }
            print(f'  {map_key:8s} {dst.name:42s} {width}x{height} sha256={got_sha256[:12]}', flush=True)

        dims_mm = catalog[scan_id].get('dimensions')
        scans_out[scan_id] = {
            'id': scan_id,
            'license': 'CC0',
            'source': f'https://polyhaven.com/a/{scan_id}',
            'resolution': res,
            'dimensions_m': [round(d / 1000.0, 3) for d in dims_mm] if dims_mm else None,
            'maps': maps_record,
        }
        roles_out[material_name] = {
            'role': spec['role'],
            'scan': scan_id,
            'description': spec['description'],
        }

    manifest = {
        'license': 'CC0',
        'source': 'https://polyhaven.com',
        'resolution': res,
        'roles': roles_out,
        'scans': scans_out,
    }
    manifest_path = out_dir / 'ground-manifest.json'
    tmp = manifest_path.with_name('.ground-manifest.json.tmp')
    try:
        tmp.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
        tmp.replace(manifest_path)
    finally:
        if tmp.exists():
            tmp.unlink()
    print(f'Wrote {manifest_path} ({len(scans_out)} verified 2K ground scans).', flush=True)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    p.add_argument('--res', default='2k', choices=['1k', '2k', '4k'])
    p.add_argument('--force', action='store_true', help='Re-download the 5 ground scans even if cached')
    args = p.parse_args()
    download_ground_scans(args.out, res=args.res, force=args.force)


if __name__ == '__main__':
    main()
