# Collision and KCL flags

`course.kcl` is the mesh the game collides against. It is not the visual model:
it is simpler, watertight where karts can reach, and every triangle carries a
16-bit flag that tells the game how that surface behaves.

## Authoring

In Blender, build a dedicated collision mesh and give each surface a material
named after the left column of `src/collision/kcl_flags.txt`:

- `road` for the racing line, `offroad*` for the grass and sand tiers
- `wall` for anything that should push karts back
- `fall_boundary` under everything, so a fall triggers Lakitu instead of
  dropping the kart out of the world forever
- `item_road` where items should pass but karts should not
- `boost_panel`, `boost_ramp`, `jump_pad` for the obvious ones

Export as OBJ to `src/collision/course.obj`. `tools/build.sh` runs `wkclt` with
the flag table to produce `course.kcl`.

Rules of thumb that save a debugging session:

- No gaps in the road surface. A one-unit crack is a fall through the floor.
- Walls are geometry, not one-sided planes. Backfaces do not collide the way
  you expect.
- Keep triangle counts moderate and triangles reasonably sized - KCL is spatially
  indexed, and huge triangles make that index useless.
- Collision and visual geometry must agree. Invisible walls and floating road
  are the symptom of them drifting apart.

## Flag layout

The low 5 bits are the collision type:

| Flag | Type | Flag | Type |
| --- | --- | --- | --- |
| `0x00` | road | `0x10` | fall boundary |
| `0x01` | slippery road | `0x11` | cannon activator |
| `0x02` | weak off-road | `0x12` | force recalculation |
| `0x03` | off-road | `0x13` | half-pipe ramp |
| `0x04` | heavy off-road | `0x14` | wall, karts only |
| `0x05` | slippery road 2 | `0x15` | moving road |
| `0x06` | boost panel | `0x16` | sticky road |
| `0x07` | boost ramp | `0x17` | road 2 |
| `0x08` | jump pad | `0x18` | sound trigger |
| `0x09` | item road | `0x19` | weak wall |
| `0x0a` | solid fall | `0x1a` | effect trigger |
| `0x0b` | moving water | `0x1b` | item state modifier |
| `0x0c` | wall | `0x1c` | half-pipe invisible wall |
| `0x0d` | invisible wall | `0x1d` | rotating road |
| `0x0e` | item wall | `0x1e` | special wall |
| `0x0f` | wall 3 | `0x1f` | invisible wall 2 |

The remaining bits hold the variant, which selects the surface sound and dust
effect, plus per-type flags such as trickable. Those are worth setting once the
track drives correctly - take the exact bit positions from the Wiiki's KCL page
rather than guessing, since they differ per type.

Types that need a matching KMP entry:

| Flag | Needs |
| --- | --- |
| `0x11` cannon activator | a `CNPT` entry as the destination |
| `0x15` moving road | a `POTI` route on the driving object |
| `0x18` sound trigger, `0x1a` effect trigger | the variant bits select which |

## wkclt

`tools/build.sh` calls:

    wkclt encode src/collision/course.obj --dest build/course/course.kcl \
      --overwrite --flag-file src/collision/kcl_flags.txt

The flag-file syntax varies between `wkclt` releases. If yours rejects the
file, run `wkclt help` and adjust the syntax - the flag table itself does not
change. `wkclt` can also derive flags from material names that embed the flag
value directly, which is an alternative to keeping a table.
