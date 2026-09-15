#!/usr/bin/env bash
# Build dist/$TRACK_NAME.szs from the sources in src/.
#
# Pipeline:
#   src/kmp/course.kmp.txt      --kmpc-->   course.kmp
#   src/collision/course.obj    --wkclt-->  course.kcl
#   src/models/*.brres          --copy-->   staged as-is
#   build/course/               --wszst-->  dist/$TRACK_NAME.szs
#
# Wiimms SZS Tools provide wszst and wkclt: https://szs.wiimm.de/
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# shellcheck source=../track.conf
source track.conf

STAGE="build/course"
OUT="dist/${TRACK_NAME}.szs"
KCL_FLAGS="src/collision/kcl_flags.txt"
COLLISION="src/collision/course.obj"

log()  { printf '\033[1m==>\033[0m %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

need() {
  command -v "$1" >/dev/null 2>&1 || die "$1 not found. $2"
}

need python3 "Install Python 3.8 or newer."
need wszst "Install Wiimms SZS Tools: https://szs.wiimm.de/"
need wkclt "wkclt ships with Wiimms SZS Tools: https://szs.wiimm.de/"

rm -rf "$STAGE"
mkdir -p "$STAGE" dist

log "compiling course.kmp"
python3 tools/kmpc.py encode src/kmp/course.kmp.txt -o "$STAGE/course.kmp"

log "building course.kcl"
[ -f "$COLLISION" ] || die "$COLLISION is missing. Export your collision mesh \
as an OBJ with one material per KCL flag (see docs/kcl-flags.md)."
# NOTE: flag-file syntax varies between wkclt releases; run 'wkclt help' if this
# is rejected, and adjust src/collision/kcl_flags.txt to match your version.
wkclt encode "$COLLISION" --dest "$STAGE/course.kcl" --overwrite \
  --flag-file "$KCL_FLAGS"

log "staging models"
shopt -s nullglob
models=(src/models/*.brres)
[ ${#models[@]} -gt 0 ] || warn "no .brres files in src/models/ - the track will \
have no geometry"
for model in "${models[@]}"; do
  cp "$model" "$STAGE/"
done
for required in course_model.brres vrcorn_model.brres map_model.brres; do
  [ -f "$STAGE/$required" ] || warn "$required is missing"
done
# Optional extras the game reads if present: course.0 (lightmap), effect/,
# posteffect/, shadow_model.brres.
for extra in src/models/effect src/models/posteffect; do
  [ -d "$extra" ] && cp -r "$extra" "$STAGE/"
done

log "packing $OUT"
# NOTE: check 'wszst help create' if your release spells these flags differently.
wszst create "$STAGE" --dest "$OUT" --overwrite

log "checking $OUT"
wszst check "$OUT" || warn "wszst check reported problems - read them before testing"

printf '\n%s  (%s)\n' "$OUT" "$(du -h "$OUT" | cut -f1)"
printf 'Test with: Riivolution or Dolphin, replacing the %s slot.\n' "$TEST_SLOT"
