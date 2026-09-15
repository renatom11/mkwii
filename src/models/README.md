# Model sources

Built archives are copied straight into the SZS by `tools/build.sh`:

| File | Purpose |
| --- | --- |
| `course_model.brres` | the visible track: geometry, textures, animations |
| `vrcorn_model.brres` | skybox and far horizon |
| `map_model.brres` | minimap; `wszst minimap` fixes its bone scaling |
| `shadow_model.brres` | optional pre-baked shadows |
| `effect/`, `posteffect/` | optional particle and bloom settings |

Author the geometry in Blender, then assemble the BRRES in BrawlCrate (or export
directly with a BRRES addon). Keep the `.blend` here; it is gitignored by
default, so `git add -f` it if you want it versioned.

Budget notes: the Wii has ~24 MB of MEM1 and the game already uses most of it.
Prefer CMPR for diffuse textures, RGB5A3 where CMPR banding shows, and bake
lighting into vertex colours rather than relying on real-time lights.
