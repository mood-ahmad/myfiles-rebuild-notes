#!/usr/bin/env bash
# Apply every patch in this directory to a decoded apktool tree.
#
# Every patch is dry-run first; if any one of them does not apply cleanly the script
# stops before changing anything. Then the patches are applied in name order and the
# script stops at the first failure.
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

for p in "${patches[@]}"; do
  printf 'checking %s ... ' "$(basename "$p")"
  if patch -p1 --dry-run -d "$TREE" -i "$p" >/dev/null 2>&1; then
    echo ok
  else
    echo FAILED
    patch -p1 --dry-run -d "$TREE" -i "$p" >&2 || true
    exit 1
  fi
done

for p in "${patches[@]}"; do
  printf 'applying %s ... ' "$(basename "$p")"
  if patch -p1 -d "$TREE" -i "$p" >/dev/null 2>&1; then
    echo ok
  else
    echo FAILED
    exit 1
  fi
done

echo "applied ${#patches[@]} patches to $TREE"
