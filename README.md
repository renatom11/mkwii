# mkwii

A Mario Kart Wii custom track project: text sources in `src/`, a build that
produces `dist/<track>.szs`, and a KMP compiler that keeps the gameplay data
reviewable in git.

## Quick start

```sh
make env       # what is installed, and what is missing
make check     # validate the KMP source
make test      # run the kmpc test suite
make szs       # full build -> dist/my_track.szs
```

`make env`, `make check` and `make test` work with nothing but Python 3.8+.
`make szs` additionally needs [Wiimms SZS Tools](https://szs.wiimm.de/) for
`wszst` and `wkclt`.

## Layout

```
track.conf              track name, author, test slot
Makefile                entry point for every task
src/
  kmp/course.kmp.txt    all gameplay data, as reviewable text
  collision/            course.obj + the KCL flag table
  models/               course_model / vrcorn_model / map_model .brres
  textures/             texture sources
tools/
  kmpc.py               text KMP <-> binary KMP, plus a validator
  build.sh              stages build/course/ and packs the SZS
  check-env.sh          toolchain report
docs/
  pipeline.md           how a track is made, start to finish
  kmp-format.md         the text KMP format and what gets validated
  kcl-flags.md          collision authoring and the KCL flag table
tests/                  kmpc round-trip and validator tests
```

## Why a text KMP

The KMP holds everything that makes a track playable - start line, checkpoints,
respawns, CPU and item routes, objects, cameras, areas - and as a binary blob it
is invisible to code review. `tools/kmpc.py` compiles a text form into it:

```
[CKPT]
entry
  left           = 0, 1800
  right          = 0, 2200
  respawn        = 0
  type           = 0        # the lap trigger
  prev           = -
  next           = 1
```

`make check` catches dangling references, groups that do not cover their
points, a missing lap trigger, checkpoint types out of order, zero-width
checkpoints and empty routes before you ever boot the game. Authoring in a GUI
editor still works: `make decode KMP=course.kmp` brings a binary KMP back into
text so the change shows up in a diff.

`src/kmp/course.kmp.txt` currently holds a template - a flat oval of radius
2000, three laps, fully wired and passing validation. Replace the coordinates
once your model exists.

## State of this scaffold

- `tools/kmpc.py` is tested here: 30 tests cover the section layout, the
  header, text → binary → text → binary byte equality, and the validator.
- `tools/build.sh` has **not** been executed end to end, because `wszst` and
  `wkclt` are not installed in the environment this was set up in. The `wszst
  create` and `wkclt encode` flag spellings, and the `kcl_flags.txt` syntax,
  are worth confirming against your release with `wszst help` / `wkclt help`.
- Two conventions the template assumes and you should confirm in game: yaw 0
  faces `+Z` with positive yaw turning toward `+X`, and `CKPT.left`/`right` are
  ordered from the driver's point of view. Both are flagged in
  `docs/kmp-format.md`. A mirrored checkpoint pair counts laps backwards.
- Object ids, KCL variant bits and camera types are deliberately not guessed
  at anywhere in this repo. The
  [Custom Mario Kart Wiiki](https://wiki.tockdom.com/) is the reference.

Start with [docs/pipeline.md](docs/pipeline.md).

## Legal

Bring your own copy of the game and your own assets. Nintendo's models,
textures and music do not belong in this repo - `.szs`, `.brres`, `.kcl` and
`.kmp` are gitignored for that reason.
