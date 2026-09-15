#!/usr/bin/env bash
# Report which parts of the toolchain are installed.
set -uo pipefail

missing=0
check() {
  local tool="$1" what="$2" where="$3"
  if command -v "$tool" >/dev/null 2>&1; then
    printf '  ok      %-10s %s\n' "$tool" "$(command -v "$tool")"
  else
    printf '  MISSING %-10s %s - %s\n' "$tool" "$what" "$where"
    missing=1
  fi
}

echo "Required to build an SZS:"
check python3 "runs tools/kmpc.py" "any Python 3.8+"
check wszst "packs the SZS" "https://szs.wiimm.de/"
check wkclt "builds course.kcl" "ships with Wiimms SZS Tools"

echo
echo "Useful but optional:"
check wkmpt "second opinion on course.kmp" "ships with Wiimms SZS Tools"
check wimgt "texture conversion" "ships with Wiimms SZS Tools"
check blender "models the track" "https://www.blender.org/"

echo
if [ "$missing" -eq 0 ]; then
  echo "Toolchain complete."
else
  echo "Install the tools marked MISSING before running 'make szs'."
fi
exit "$missing"
