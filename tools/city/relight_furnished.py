"""Accept a lighting-only recook in a local furnished test bank.

Use the same materials.py invocation as the full delivery, writing into an
empty staging directory. Keep the prior source and provenance for review.
"""
import argparse
from pathlib import Path
import shutil
import struct
from PIL import Image

from deliver_furnished import HERE, check, digest, read, write


def install(root, arch, previous, staged):
    bank = root/'bank'
    tex = 'texture2.bin'
    provenance = read(root/'provenance.json')
    if provenance['art_accepted'] or provenance['performance_accepted']:
        raise ValueError('Expected a local review bank')
    check(previous/'source.json', provenance['source'])
    check(previous/'provenance.json', digest(root/'provenance.json'))
    check(previous/tex, provenance['files'][tex])
    for name, fingerprint in provenance['files'].items():
        check(bank/name, fingerprint)
    check(bank/'validation.json', provenance['validation'])
    old = read(previous/'source.json')
    source = read(arch/'source.json')
    for key in ('master_sha256','props_sha256','collision_sha256','tripo_source_sha256'):
        if source[key] != old[key]:
            raise ValueError('Geometry changed. Run a full delivery.')
    check(arch/'master.glb', provenance['masters'][source['id']])
    check(arch/'maison.blend', old['furnished_contacts']['blend_sha256'])
    for name in ('lightmap','props','collision','tripo_source'):
        check(Path(source[name]),source[name+'_sha256'])
    for name, fingerprint in source['tools'].items():
        check(HERE/name, fingerprint)
    materials = read(bank/'materials.json')
    updated = read(staged/'materials.json')
    for name in (*materials['textures'],*materials['atlases']['files']):
        if name != tex:
            check(staged/name,provenance['files'][name])
    check(staged/tex, updated['textures'][tex])
    materials['textures'][tex] = updated['textures'][tex]
    if materials != updated:
        raise ValueError('Material descriptors changed. Run a full delivery.')
    layers = {updated['materials'][i]['texture'][2]
              for i in updated['mapping'][source['id']].values()} - {0}
    if len(layers) != 1:
        raise ValueError('Expected one lightmap')
    layer = int(layers.pop())
    before = (bank/tex).read_bytes()
    after = (staged/tex).read_bytes()
    magic,size,count,levels,channel = struct.unpack_from('<8s4I',after)
    length = sum(4*(size>>k)**2 for k in range(levels))
    start = 24+layer*length
    end = start+length
    if (magic!=b'CITYTEX1' or channel!=2 or len(after)!=24+count*length
            or before[:start]!=after[:start] or before[end:]!=after[end:]):
        raise ValueError('Change outside the existing lightmap')
    with Image.open(source['lightmap']) as image:
        if image.size!=(size,size) or after[start:start+size*size*4]!=image.convert('RGBA').tobytes():
            raise ValueError('Texture does not match the final lightmap')
    for name in (tex,'materials.json'):
        shutil.copyfile(staged/name,bank/name)
    check(bank/tex,updated['textures'][tex])
    provenance['relight'] = dict(previous=digest(previous/'provenance.json'),
        previous_source=provenance['source'],layer=layer,runner=digest(Path(__file__)),
        cooker=digest(HERE/'materials.py'))
    provenance['source'] = digest(arch/'source.json')
    provenance['files'][tex] = digest(bank/tex)
    write(root/'provenance.json',provenance)
    print('Updated only lighting layer',layer,provenance['files'][tex])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('root','arch','previous','staged'):
        parser.add_argument('--'+key,type=Path,required=True)
    install(**vars(parser.parse_args()))
