Target workloads for full-GPU RT traversal

From this directory, run python make_screens.py and python make_panels.py to
regenerate the four OBJ files. Pass the path of the chosen OBJ to rt_raycast
with -m, -w 32 -h 24, and --row-stride 0 (raster) or 9 (dispersed).

The crossed screens contain thin opaque diagonal slats distributed across
depth layers. Many ray-box intersections miss the enclosed triangle, leaving
other stack entries relevant. Scene 144 has 8 layers of 9 slats, uses seed
254, and serves as the development mesh. Scene 160 has 10 layers of 8 slats,
a steeper slat angle and seed 961; it is the held-out variant.

The panel racks contain nearly face-on opaque rectangular panels with gaps.
A ray through the rack can encounter a front panel before the deeper panels.
The 144-triangle development mesh uses nine layers and narrow gaps. The
160-triangle held-out variant has ten layers and wider gaps. Both mesh
families were generated before their policy timings were inspected.

input-validation.csv records mesh and image hashes, stock serialized tree
sizes, ray and hit counts, and maximum pixel differences. input-validation.zip
contains the eight complete validation logs. These input checks used the
existing shader-study build at 800 MT/s with prefetching off and zero added
shader reads. Their purpose is validating the input and image, not selecting
or ranking performance policies.
