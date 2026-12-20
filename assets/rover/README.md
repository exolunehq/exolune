# LVR fleet

**Approved sources**

- Use the second generated studies from the V9 design review. The references and the two prompt sets stay under `G:/ExoluneAssets/lune-lumiere-2026-12-20/design`.
- `LVR-04-concept-02.png` SHA-256 `2c6c6e34e2d812a2282814e335e44e7dcffc57cca5aa0622b1abf3aa8aa77ea9`.
- `LVR-04-cockpit-02.png` SHA-256 `99671d709c5a0b32d38437bd42884bf48211a59039a302b90f4afd15e4a3f6f8`.
- `LVR-06-concept-02.png` SHA-256 `0537fd7bb80f49a758ba22a6525f9b9a0b7dedbe766b50638b5469afa40a2d89`.
- The compact body seats two. The transport seats six in three rows. Only the driver position has interactive boarding.

**Geometry**

- Follow the [shuttle's structured surface method](../vaisseau/navette_aaa/README.md). [RoverHull.inl](../../MyPlanetEngine/RoverHull.inl) lofts 15 sections around each half of the vehicle. Clip the door and pane boundaries on integer grid lines. Sweep the reveal on the same curve.
- The [shared builder](../../MyPlanetEngine/RoverMesh.h) forms the running gear and interior. Stations, the sight point and all contacts use metres, +X forward, +Y port, +Z up. [Hard points](../../MyPlanetEngine/RoverMeshLayout.h)
- Each rod and barrel rotates about its own pin. [Native poses](../../MyPlanetEngine/CityRovers.inl) retain steering, wheel spin and damping at all four LODs. The art review clip samples the access mechanism alone.
- Exolune builds the mesh directly from the section recipe. The review exporter consumes its LOD 0 buffer. The scene and GLB require no hand edits. Live instrument content, tyre prints, the player and sounds belong to Exolune.

**Rebuild the review files**

Run from an x64 Visual Studio developer PowerShell at the worktree root. Keep the output directory outside Git.

~~~powershell
$out = 'G:/ExoluneAssets/lune-lumiere-2026-12-20'
$blender = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
New-Item -ItemType Directory -Force $out | Out-Null
cl /std:c++14 /permissive- /EHsc /O2 /Fo:x64/review_mesh.obj /Fe:x64/review_mesh.exe assets/rover/review_mesh.cpp
& x64/review_mesh.exe $out
& $blender -b --factory-startup --python-exit-code 1 -P assets/rover/review.py -- $out 1648 save concept side rear entry detail cockpit
foreach ($id in '04','06') {
    & $blender -b "$out/LVR-$id.blend" --python-exit-code 1 -P assets/vaisseau/navette_aaa/review.py -- $out --cam "LVR-$id;8.2,11.4,3.8;0.25,0,1.3;57" --modes wire,zebra --res 1248x702
}
~~~

- [Review](review.py) checks the reloaded GLB index count, the wheel, ram, hub and rod nodes and one common clip with six animated nodes. Frame 0 is closed. Frame 48 is fully open.
- [Mesh test](../../tools/tests/check_rover_mesh.cpp) checks the eight LODs, eye rays, instrument UVs, tyre sweep, step contacts and rod engagement. [Camera transfer](../../tools/tests/check_rover_access.cpp) and [hands](../../tools/tests/check_rover_driver.py) validate the native anchors.
- Use the [native route](../../tools/tests/2026-12-20.txt) to review both models on the Moon. [Controls](../../docs/lancement.md#lunar-rover)
