# mkwii: branch guide
Written 2026-12-26 against `main` at `d1eca60` (2026-09-15). 2 branches read. Branches move; check the sha.

This file lives on its own branch, `docs/branch-guide`. No other branch was changed to write it, and nothing in the repository was run.

## In short
This is the start of a custom track project for Mario Kart Wii: a text format for a track's gameplay data, a compiler for it, and a build script that packs the track. `main` holds only a one-line README. **All the work is one commit on `claude/mario-kart-wii-custom-tracks-7gf54x`, which was never merged.** Start from that branch. There is no actual track yet, only a template oval.

## The main branch
`main` has one commit, "Initial commit", with a README that says only the repo's name.

## Live branches

### `claude/mario-kart-wii-custom-tracks-7gf54x`
**Unmerged, looks unfinished or forgotten** · last commit 2026-09-15 · 1 ahead, 0 behind · split from `main` at `d1eca60`

**What it changes.** It adds the whole project, 16 files:

| Path | What it holds |
| --- | --- |
| `tools/kmpc.py` | Turns readable text into the game's binary track data (KMP) and back, and checks it for mistakes |
| `src/kmp/course.kmp.txt` | The gameplay data in text: start line, checkpoints, respawns, computer and item routes, camera. Now a flat oval, three laps |
| `src/collision/` | Where the collision mesh goes, and the table of surface types |
| `src/models/`, `src/textures/` | Where the 3D models and textures go. Empty apart from notes |
| `tools/build.sh` | Compiles the data, converts the collision mesh, copies the models and packs the track file (`.szs`) |
| `tools/check-env.sh` | Says which tools are installed |
| `track.conf` | Track name, version and the slot to replace when testing |
| `docs/` | The full pipeline, the text format, and the surface types |
| `tests/test_kmpc.py` | 30 tests for the compiler and the checker |

The point of the text format is review: a KMP file is a binary blob, and as text you can see in a diff which checkpoint moved. The checker reports dangling references, a missing lap trigger, checkpoints out of order and empty routes before you start the game.

**How to run it** (from the repo, not run for this guide):

```sh
make env       # what is installed and what is missing
make check     # check the track data
make test      # compiler tests
make decode KMP=course.kmp   # turn a KMP from a graphical editor into text
make szs       # full build into dist/
```

The first three need only Python 3.8 or newer. `make decode` also uses only the Python tool. `make szs` needs Wiimms SZS Tools (`wszst` and `wkclt`).

**State.**
- The branch's README records the compiler as tested, including text to binary to text and back with identical bytes.
- `make szs` has never been run from end to end, by the branch's own account, because the packing tools were not installed. It would also stop now, because there is no collision mesh (`course.obj`).
- Two conventions still have to be confirmed in the game: which way zero rotation faces, and which side of a checkpoint is "left". If the second is wrong, laps count backwards.
- Left to do: a model, a collision mesh, real coordinates, and a first test in the Dolphin emulator.

**Before merging.** Nothing stands in the way. `main` has not moved since, so it can be fast-forwarded.

## Worth a look
- Somebody who opens the repo sees an empty project, because the default branch does not have the work. Merging the branch fixes that.
- The branch keeps game files out of git on purpose (`.szs`, `.brres`, `.kcl`, `.kmp`). It also ignores `.obj` and `.blend`, so your own meshes need `git add -f`.
