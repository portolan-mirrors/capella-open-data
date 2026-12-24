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
  # frame.py clamps a world-wide extent to the world width and then loses
  # the 3:2 shape. When the latitudes fit a 3:2 world frame, use that frame,
  # centred on the data. Years with both Arctic and Antarctic collects keep
  # the taller frame, so no collect is cut off.
  frame=$(python3 - "$bbox" "$frame" <<'PY'
import math, sys
w, s, e, n = map(float, sys.argv[1].split(","))
y = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
lat = lambda v: math.degrees(2 * math.atan(math.exp(v)) - math.pi / 2)
half = 2 * math.pi * 2 / 3 / 2          # half the height of a 3:2 world frame
lo, hi = y(max(s, -85)) - 0.05, y(min(n, 85)) + 0.05
if e - w > 300 and hi - lo <= 2 * half:
    c = max(min((lo + hi) / 2, math.pi - half), -math.pi + half)
    print(f"-180,{lat(c - half):.3f},180,{lat(c + half):.3f}")
else:
    print(sys.argv[2])
PY
)
  echo "$cid frame $frame"
  bash "$SKILL/scripts/render_one.sh" "$dir" "$frame" png 1024
  mkdir -p "$ROOT/catalog/$cid"
  cp "$dir/thumbnail.png" "$ROOT/catalog/$cid/thumbnail.png"
done
