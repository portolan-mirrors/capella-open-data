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

# Strategy A: frame each collection's whole extent. The collects are
# scattered over the world, so frame.py clamps most frames to the world width.
for dir in "$ROOT"/build/catalog/capella-sar-*/; do
  cid=$(basename "$dir")
  bbox=$(python3 "$SKILL/scripts/read_collection.py" "$dir" \
    | python3 -c "import json,sys; print(json.load(sys.stdin)['bbox'])")
  frame=$(python3 "$SKILL/scripts/frame.py" --bbox "$bbox" --size 1024 \
    | python3 -c "import json,sys; print(json.load(sys.stdin)['bbox'])")
  # Keep the 3:2 card shape where the data allows (tools/thumb_frame.py).
  frame=$(python3 "$ROOT/tools/thumb_frame.py" "$bbox" "$frame")
  echo "$cid frame $frame"
  bash "$SKILL/scripts/render_one.sh" "$dir" "$frame" png 1024
  mkdir -p "$ROOT/catalog/$cid"
  cp "$dir/thumbnail.png" "$ROOT/catalog/$cid/thumbnail.png"
done
