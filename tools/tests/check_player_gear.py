"""Check the real CHR1 owner equipment, skin and shadow ranges without a GPU."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/characters"))
import check_player_source as chr1
import check_v9_station as station


PROBE = r"""
    const auto rest = vertices;
    const auto base = indices;
    const auto previous = crew.mLocalVertices;
    crew.DressPlayer(vertices,indices);
    if(memcmp(rest.data(),vertices.data(),rest.size()*sizeof(rest[0])) ||
       memcmp(base.data(),indices.data(),base.size()*sizeof(uint32_t)))
        throw std::runtime_error("Draw attachment modified the skinned contact mesh");
    uint32_t first=crew.mLocalFirst+crew.mLocalShadowCount;
    for(const auto part:{crew.mSleeves,crew.mPressureGear,crew.mHelmet}){
        if(!part.count || part.count%3 || part.first!=first)
            throw std::runtime_error("Invalid equipment draw range");
        first+=part.count;
    }
    if(first!=indices.size() || crew.mLocalVertices!=crew.mTotalSkinnedVerts)
        throw std::runtime_error("Invalid equipment buffer capacity");
    out.open("suit.bin",std::ios::binary);
    out.write((char*)&previous,4);
    out.write((char*)&crew.mLocalVertices,4);
    out.write((char*)&vertices[crew.mLocalVertex],crew.mLocalVertices*sizeof(Characters::RestVertex));
    out.write((char*)&indices[base.size()],(indices.size()-base.size())*4);
    return out.good()?0:1;
} catch(const std::exception& e){ std::fprintf(stderr,"%s\n",e.what());return 2; }
"""


def check():
    bank = ROOT/"assets/banks/personnages"
    index, _, _, _, names, ibm, vertices, faces, *_ = next(m for m in chr1.sources(bank) if m[1]=="crew_lead")
    shared = station.PROBE
    source = (chr1.CODE[:chr1.CODE.index("int main(")] + shared[:shared.index("struct D3DApp")]
              + '\n#include "CharacterSuit.inl"\n'
              + shared[shared.index("int main("):shared.index("    if(!impl.fittedFingers)")] + PROBE)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        executable = chr1.compile_probe(folder, source)
        with (folder/"model.bin").open("wb") as stream:
            stream.write(struct.pack("<3I", len(names), len(vertices), faces.size))
            for joint, matrix in zip(names, ibm):
                stream.write(struct.pack("<64s", joint.encode()))
                matrix.T.astype("<f4").tofile(stream)
            vertices.astype("<f4").tofile(stream)
            faces.astype("<u4").tofile(stream)
        subprocess.run([executable, bank, str(index)], check=True, cwd=folder)
        with (folder/"suit.bin").open("rb") as stream:
            begin,count = struct.unpack("<2I",stream.read(8))
            owner = np.fromfile(stream, "<f4", count*20).reshape(-1,20)
            equipment = np.fromfile(stream,"<u4").reshape(-1,3)
    assert begin<=equipment.min()<=equipment.max()<count
    mesh=owner[begin:]
    assert np.isfinite(mesh[:,:12]).all() and np.isfinite(mesh[:,14:18]).all()
    assert np.allclose(station.length(mesh[:,3:6]),1,atol=.0001)
    assert (mesh[:,12:14].copy().view("<u2")<len(names)).all()
    assert np.allclose(mesh[:,14:18].sum(axis=1),1) and mesh[:,14:18].min()>=0
    tri=owner[equipment,:3].astype(float)
    area=station.length(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]))
    assert area.min()>1e-12
    tags=owner[:,19].copy().view("<u4")[equipment]
    assert (tags==tags[:,:1]).all()
    assert tri[tags[:,0]==7,:,1].max()>1.70
    assert tri[:,:,1].min()>.08
    print(f"CHR1 owner equipment: {len(mesh)} vertices, {len(tri)} triangles. Original skin and grip mesh unchanged.")


if __name__=="__main__":
    check()
