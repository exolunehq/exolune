"""Rebuild one furnished source in an exact, previously reviewed local city."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def check(path, expected):
    if digest(path) != expected:
        raise ValueError(f'Source hash mismatch at {path}')


def run(*args):
    print('Running', *args, flush=True)
    subprocess.run(args, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'arch', 'out', 'blender'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--atlas-cache', type=Path)
    parser.add_argument('--jobs', type=int, default=1)
    a = parser.parse_args()
    base, arch, out = a.base.resolve(), a.arch.resolve(), a.out.resolve()
    if base == out or out.is_relative_to(base):
        raise ValueError('Keep the original delivery separate')
    bank = out/'bank'
    original = base/'bank'
    original_layout = read(original/'layout.json')
    terrain = Path(original_layout['terrain_source'])
    check(terrain, original_layout['terrain_sha256'])
    recipe = read(base/'recipe.json')
    override = read(base/'overrides.json')
    proposed = read(arch/'source.json')
    key = proposed['id']
    expected = {m['id']: m['source_sha256'] for m in read(original/'library.json')['models']
                if m['kind'] != 'interior_prop'}
    if set(expected) != set(override) or set(override) != {r['id'] for r in recipe['assets']}:
        raise ValueError('Incomplete base recipe')
    if key not in expected or not proposed.get('furnished_contacts'):
        raise ValueError('Expected an assembled, contact-baked replacement')
    for role in ('tripo_source', 'props', 'collision', 'lightmap'):
        check(Path(proposed[role]), proposed[role + '_sha256'])
    check(arch/'master.glb', proposed['master_sha256'])
    check(arch/'maison.blend', proposed['furnished_contacts']['blend_sha256'])
    for filename, sha in proposed['tools'].items():
        check(HERE/filename, sha)
    old = read(Path(override[key]).parent/'source.json')
    if old['tripo_source_sha256'] != proposed['tripo_source_sha256']:
        raise ValueError('The replacement was derived from a different draft')
    for name, path in override.items():
        check(Path(path), expected[name])
    expected[key] = proposed['master_sha256']
    override[key] = str(arch/'master.glb')
    updated = next(asset for asset in recipe['assets'] if asset['id'] == key)
    lo, hi = proposed['bounds_z_up']
    updated.update(width=hi[0]-lo[0], depth=hi[1]-lo[1], height=hi[2],
                   generated_source_sha256=expected[key])
    recipe['reference_files'] = [s.replace('\ufffd\xa0', 'à') for s in recipe['reference_files']]
    props = read(Path(proposed['props']))
    sources = Path(props['prop_bank'])
    for item in props['placements']:
        name = item['prop']
        if 'prop_' + name not in expected:
            path = sources/name/'master.glb'
            record = props['models'][name]
            sha = record['master_sha256']
            check(path, sha)
            check(path.parent/'source.json', record['source_sha256'])
            expected['prop_' + name] = sha
    bank.mkdir(parents=True, exist_ok=True)
    write(out/'recipe.json', recipe)
    write(out/'overrides.json', override)
    write(bank/'overrides.json', override)
    shared = ['--recipe', out/'recipe.json', '--sources', sources, '--out', bank]
    cache = ['--atlas-cache', a.atlas_cache] if a.atlas_cache else []
    run(sys.executable, '-u', HERE/'materials.py', *shared, '--overrides', bank/'overrides.json', *cache)
    run(a.blender, '-b', '-t', '10', '--factory-startup', '--python-exit-code', '1',
        '-P', HERE/'cook.py', '--', *shared)
    models = read(bank/'library.json')['models']
    actual = {m['id']: m['source_sha256'] for m in models}
    if expected != actual:
        raise ValueError('Unexpected master change during cooking')
    shell = next(m for m in models if m['id'] == key)
    if len(shell['levels']) != 5 or shell['prop_instances'] != len(props['placements']):
        raise ValueError('Missing building levels or prop instances')
    site = ['--terrain', terrain, '--library', bank/'library.json']
    with subprocess.Popen([sys.executable, '-u', HERE/'layout.py', *site,
                           '--seed', str(original_layout['seed']), '--out', bank]) as layout:
        run(sys.executable, '-u', HERE/'validate.py', *site, '--jobs', str(a.jobs),
            '--recipe', out/'recipe.json', '--out', bank/'validation.json')
        if layout.wait():
            raise RuntimeError('Site planning failed')
    write(out/'provenance.json', dict(
        base=str(base), base_library=digest(original/'library.json'), replacement=key,
        draft=proposed['tripo_source_sha256'], source=digest(arch/'source.json'),
        unchanged_city_masters=len(override)-1, masters=actual, props=shell['prop_instances'],
        levels=[level['triangles'] for level in shell['levels']],
        files={p.name: digest(p) for p in bank.glob('*.bin')},
        validation=digest(bank/'validation.json'), runner=digest(Path(__file__)),
        art_accepted=False, performance_accepted=False))


if __name__ == '__main__':
    main()
