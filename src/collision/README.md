# Collision source

Put the collision mesh here as `course.obj`.

It is a *separate*, simpler mesh from the visual model:

- watertight where karts can reach, no stray or duplicate faces
- one material per KCL flag, named after the left column of `kcl_flags.txt`
- no smoothing, no UVs needed, triangles or quads both fine
- walls modelled as real geometry, not as thin planes with backfaces

`tools/build.sh` converts it with `wkclt` into `course.kcl`.

`.obj` and `.blend` files are gitignored by default - they are large and binary.
Commit them with `git add -f` if you want them versioned, or keep the `.blend`
in the repo and export the OBJ at build time.
