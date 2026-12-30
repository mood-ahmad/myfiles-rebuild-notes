#!/usr/bin/env bash
# Apply every patch in this directory to a decoded apktool tree.
#
# Every patch is dry-run first; if any one of them does not apply cleanly the script
# stops before changing anything. Then the patches are applied in name order and the
# script stops at the first failure.
#
# "Cleanly" is meant strictly: a patch that applies only with an offset or with fuzz is
# a failure. patch accepts up to two lines of fuzz by default, which lets a patch land in
# the wrong place and still exit 0, so -F0 is passed and the output is read for an offset.
# What patch said is printed when it fails, and nothing is printed when it succeeds.
#
# Usage:
#   ./patches/apply.sh build/tree
#   ./patches/apply.sh /path/to/tree /path/to/patches
set -euo pipefail

TREE=${1:?usage: apply.sh <decoded-tree> [patch-dir]}
DIR=${2:-$(cd "$(dirname "$0")" && pwd)}

[ -d "$TREE" ] || { echo "error: no such tree: $TREE" >&2; exit 1; }

shopt -s nullglob
patches=("$DIR"/*.patch)
[ ${#patches[@]} -gt 0 ] || { echo "error: no patches in $DIR" >&2; exit 1; }

# run_patch <dry-run|apply> <tree> <patch>
# Returns 0 only if patch succeeded and reported neither an offset nor fuzz.
run_patch() {
  local mode=$1 tree=$2 file=$3 out rc=0
  local flags=(-p1 -F0 -d "$tree" -i "$file")
  [ "$mode" = dry-run ] && flags=(--dry-run "${flags[@]}")
  out=$(patch "${flags[@]}" 2>&1) || rc=$?
  if [ $rc -ne 0 ]; then
    printf '%s\n' "$out" >&2
    return $rc
  fi
  case "$out" in
    *"offset"*|*"fuzz"*|*"Hunk"*|*"hunk"*)
      echo "error: $(basename "$file") did not apply at its stated position:" >&2
      printf '%s\n' "$out" >&2
      return 1
      ;;
  esac
  return 0
}

for p in "${patches[@]}"; do
  printf 'checking %s ... ' "$(basename "$p")"
  if run_patch dry-run "$TREE" "$p"; then
    echo ok
  else
    echo FAILED
    exit 1
  fi
done

for p in "${patches[@]}"; do
  printf 'applying %s ... ' "$(basename "$p")"
  if run_patch apply "$TREE" "$p"; then
    echo ok
  else
    echo FAILED
    exit 1
  fi
done

echo "applied ${#patches[@]} patches to $TREE"
