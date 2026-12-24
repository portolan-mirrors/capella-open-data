#!/usr/bin/env bash
# Render each collection's thumbnail with the portolan-thumbnails skill and
# copy it to catalog/<collection>/thumbnail.png, which git tracks.
#
#   tools/thumbnails.sh
#
# Run after tools/build.py and tools/build_indexes.py: the render reads the
# default style and footprints.pmtiles in build/catalog/. Needs a running
# chiitiler on $PORT (default 13631) and the skill at $SKILL. Every image
# must still be looked at (the skill's Gate 2) before it is committed.
# Re-run tools/build.py and tools/build_indexes.py after, so the checksums
# match the new bytes.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SKILL="${SKILL:-$HOME/.claude/plugins/cache/portolan-skills/portolan/0.6.0/skills/portolan-thumbnails}"
export PORT="${PORT:-13631}"
export WORK="${WORK:-$ROOT/build/thumbs}"

# The collects are scattered over the world, so every year uses the same
# full-world 3:2 frame (Strategy A). frame.py on each collection bbox gives
# the whole world clamped at the poles; this frame drops Antarctica, where
# no collect lies.
BBOX="-180,-60,180,82.5"

for dir in "$ROOT"/build/catalog/capella-sar-*/; do
  cid=$(basename "$dir")
  bash "$SKILL/scripts/render_one.sh" "$dir" "$BBOX" png 1024
  mkdir -p "$ROOT/catalog/$cid"
  cp "$dir/thumbnail.png" "$ROOT/catalog/$cid/thumbnail.png"
done
