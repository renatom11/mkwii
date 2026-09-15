# The text KMP format

`tools/kmpc.py` compiles a line-oriented text file into the binary `course.kmp`
the game loads, and decodes in the other direction. The point is reviewability:
a one-field-per-line text file shows in a diff exactly which checkpoint moved,
while a binary KMP shows nothing.

    make check                     # validate src/kmp/course.kmp.txt
    make kmp                       # compile it
    make decode KMP=course.kmp     # import a KMP from a GUI editor
    make schema                    # every section, field, type and default

## Syntax

```
# comments run to the end of the line

@version = 2520          # optional; file-level setting, before any section

[KTPT]                   # a section
entry                    # starts a new entry in that section
  pos            = 0, 100, 0
  rot            = 0, 180, 0
  player         = -1
```

- Sections may appear in any order; the compiler always writes them in the
  binary's fixed order.
- `entry` opens an entry. Fields are `key = value`, one per line, in any order.
- Omitted fields take the default `make schema` lists. Required fields (`pos`
  on most sections, `id` on `GOBJ`) error out if missing.
- `-` means "no link": `0xff` for byte indices, `0xffff` for `GOBJ.route`.
- Integers accept decimal or `0x` hex. Vectors are comma separated.
- `prev` and `next` on group sections take up to six comma-separated group
  indices, or `-` for none.
- Enums: `left`/`right`, `normal`/`narrow`, `on`/`off`.
- `[CAME]` carries one section-level setting, `@opening_index`.
- `[POTI]` nests: `route` opens a route, `point` adds a point to it.

```
[POTI]
route
  smooth = on
  cyclic = on
  point
    pos = 1000, 0, 500
  point
    pos = 1200, 0, 700
```

## Sections

All 15 standard sections exist, in this order, and `kmpc` writes every one of
them even when empty - the game expects all 15 to be present.

| Section | Holds | Notes |
| --- | --- | --- |
| `KTPT` | start positions | `player = -1` applies to the whole grid |
| `ENPT` / `ENPH` | enemy route points / groups | CPU pathing |
| `ITPT` / `ITPH` | item route points / groups | red and blue shells |
| `CKPT` / `CKPH` | checkpoints / groups | lap counting and respawn selection |
| `GOBJ` | objects | ids are slot dependent; look them up on the Wiiki |
| `POTI` | routes | for moving objects, areas and cameras |
| `AREA` | areas | camera switches, effects, boo, moving road |
| `CAME` | cameras | opening pan, replays, area cameras |
| `JGPT` | respawn points | referenced by `CKPT.respawn` |
| `CNPT` | cannon destinations | paired with cannon KCL triangles |
| `MSPT` | battle end positions | battle arenas only |
| `STGI` | stage info | exactly one entry: laps, pole, lens flare, speed factor |

Groups (`ENPH`, `ITPH`, `CKPH`) slice their point section: `start` plus
`length`, with `prev` and `next` linking groups into a graph. A closed circuit
with a single group links back to itself (`prev = 0`, `next = 0`).

## What the validator checks

`make check` reports errors (it refuses to build) and warnings (it builds):

- `STGI` has exactly one entry and a lap count of 1..9
- `KTPT`, `CKPT` and `JGPT` are non-empty; `ENPT`, `ITPT`, `CAME` warn if empty
- every group covers its points exactly once and stays in range
- group `prev`/`next`, `CKPT.respawn`/`prev`/`next`, `GOBJ.route`,
  `AREA.camera`/`route`/`enemy_point`, `CAME.next`/`route` and
  `@opening_index` all point at entries that exist
- some checkpoint has `type = 0`, and key checkpoint types are unique and
  ascending
- no checkpoint has zero width, no object has id 0, no route is empty

## What it cannot check

- **Mirrored checkpoints.** `left` and `right` are from the driver's point of
  view. Swap them and laps count backwards. The template computes `left` as the
  centreline plus `(dz, -dx) * half_width` for a driving direction `(dx, dz)`;
  confirm that against your own track in game.
- **Rotation convention.** The template treats yaw 0 as facing `+Z`, with
  positive yaw turning toward `+X`. Confirm it before trusting it: a wrong yaw
  points the grid at a wall.
- **Object ids and settings.** Slot dependent, and an object the slot never
  loads is a silent crash. The Wiiki's object table is the reference.
- **Whether any of it is reachable.** Geometry, collision and KMP have to
  agree; only driving the track shows that.

## Binary layout

Big endian, as on the Wii:

```
header    'RKMD', u32 file size, u16 section count (15), u16 header size (0x4c),
          u32 version (2520), u32 offset[15]   (offsets relative to header end)
section   4-byte magic, u16 entry count, u16 extra value, entries
```

The extra value is the opening camera index for `CAME`, the total point count
for `POTI`, and 0 elsewhere. Entry sizes: `KTPT` 28, `ENPT` 20, `ENPH` 16,
`ITPT` 20, `ITPH` 16, `CKPT` 20, `CKPH` 16, `GOBJ` 60, `POTI` point 16 (after a
4-byte route header), `AREA` 48, `CAME` 72, `JGPT` 28, `CNPT` 28, `MSPT` 28,
`STGI` 12. `tests/test_kmpc.py` asserts all of them, plus that
text → binary → text → binary is byte identical.
