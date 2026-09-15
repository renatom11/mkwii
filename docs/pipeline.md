# The track pipeline

A Mario Kart Wii track is one Yaz0-compressed U8 archive (`.szs`). The game
reads these files out of it:

| File | What it is | Made from |
| --- | --- | --- |
| `course_model.brres` | visible geometry, textures, animations | Blender → BrawlCrate |
| `vrcorn_model.brres` | skybox and far horizon | Blender → BrawlCrate |
| `map_model.brres` | minimap | Blender → BrawlCrate |
| `course.kcl` | collision mesh with per-triangle behaviour flags | `course.obj` → `wkclt` |
| `course.kmp` | all gameplay data | `course.kmp.txt` → `kmpc` |
| `course.0`, `effect/`, `posteffect/` | optional lightmap, particles, bloom | BrawlCrate / hand-written |

Everything in this repo exists to produce those files and pack them.

## 1. Model

Blender is the current standard. Keep the drivable surface clean and mostly
quads, bake lighting into vertex colours, and watch the texture budget - the Wii
has ~24 MB of MEM1 and the game already uses most of it. Assemble the BRRES in
BrawlCrate (or export it directly with a BRRES addon) and drop the result in
`src/models/`.

## 2. Collision

The collision mesh is separate from the visual one: simpler, watertight, and
with one material per KCL flag. See [kcl-flags.md](kcl-flags.md). Wrong flags
are the most common reason a track that loads fine still feels wrong.

## 3. Gameplay data

`src/kmp/course.kmp.txt` holds the KMP in text form - see
[kmp-format.md](kmp-format.md). The minimum a playable track needs:

- `KTPT` start position and `STGI` stage info
- `CKPT`/`CKPH` checkpoints, which drive lap counting *and* respawn selection
- `JGPT` respawn points, one reachable from each checkpoint
- `ENPT`/`ENPH` enemy routes so CPU karts have a path
- `ITPT`/`ITPH` item routes so red and blue shells can travel
- `CAME` at least one camera, or the opening pan breaks

`make check` catches the structural mistakes (dangling references, groups that
do not cover their points, a missing lap trigger, checkpoint types out of
order). It cannot tell you whether the track is fun, or whether your
checkpoints are mirrored.

If you prefer a GUI, author the KMP in Lorenzi's KMP Editor or KMP Cloud, then
`make decode KMP=course.kmp` to bring it back into text and commit the diff.

## 4. Pack

`make szs` stages everything into `build/course/` and calls
`wszst create`, then `wszst check`. Fix anything `wszst check` reports before
testing - it catches malformed archives that Dolphin may tolerate and the
console will not.

## 5. Test

Dolphin first, since it iterates fastest: patch the track over an existing slot
with Riivolution, or test inside an LE-CODE build. Console testing matters too -
Dolphin is more forgiving about memory than real hardware.

Check, in order: does it load, does lap 1 count, does Lakitu drop you facing
the right way from every respawn, do the CPUs drive the racing line, does a
red shell reach you, does the minimap line up, does the opening camera show the
track rather than the void.

## 6. Distribute

LE-CODE is how modern custom track distributions define slots, music and
per-track properties. `TEST_SLOT` in `track.conf` records which retail slot
this track is built against; slot choice affects which objects, water effects
and music are available.

## Tools

- [Wiimms SZS Tools](https://szs.wiimm.de/) - `wszst`, `wkclt`, `wkmpt`, `wimgt`
- [BrawlCrate](https://github.com/soopercool101/BrawlCrate) - BRRES editing
- [Blender](https://www.blender.org/)
- Lorenzi's KMP Editor or KMP Cloud - GUI KMP authoring
- [Dolphin](https://dolphin-emu.org/) - testing
- [Custom Mario Kart Wiiki](https://wiki.tockdom.com/) - the authoritative
  format documentation, and the source for the KMP object id table and the KCL
  flag bits this repo deliberately does not guess at

## Legal

Bring your own copy of the game and your own assets. Do not commit or
redistribute Nintendo's models, textures or music - that is why `.szs`,
`.brres` and friends are gitignored here.
