#!/usr/bin/env python3
"""Every collection with items has a stac-geoparquet index next to it.

For each collection.json under build/catalog/ that has items (item links in
its own tree), checks:
- `items.parquet` exists beside it, and the collection links it as an asset;
- the file is stac-geoparquet: it has `type`, `stac_version`, `id`,
  `geometry`, `bbox` and `assets` columns;
- it holds one row per item JSON in the collection's tree, with the same ids.

A single-file collection carries its data at collection level and has no
items (PORTO-CORE-017, rashid PTL-COL-001). It is exempt, and this test
says so instead of failing. Capella has none today.

Run after tools/build.py and tools/build_indexes.py:
    python3 tests/test_item_indexes.py
"""
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "build" / "catalog"
REQUIRED = {"type", "stac_version", "id", "geometry", "bbox", "assets"}


def item_ids(cdir: Path) -> set[str]:
    ids = set()
    for p in cdir.rglob("*.json"):
        if p.name in ("collection.json", "catalog.json"):
            continue
        d = json.loads(p.read_text())
        if d.get("type") == "Feature":
            ids.add(d["id"])
    return ids


def check_collection(cpath: Path) -> list[str]:
    cdir = cpath.parent
    coll = json.loads(cpath.read_text())
    ids = item_ids(cdir)
    if not ids:
        print(f"exempt {cdir.name}: no items (a single-file collection)")
        return []
    errors = []
    index = cdir / "items.parquet"
    if not index.exists():
        return [f"{cdir.name}: has {len(ids)} items but no items.parquet"]
    hrefs = {a.get("href") for a in coll.get("assets", {}).values()}
    if not hrefs & {"./items.parquet", "items.parquet"} and not any(
            str(h).endswith(f"/{cdir.name}/items.parquet") for h in hrefs):
        errors.append(f"{cdir.name}: collection.json does not link items.parquet")
    schema = pq.read_schema(index)
    missing = REQUIRED - set(schema.names)
    if missing:
        errors.append(f"{cdir.name}: items.parquet lacks {sorted(missing)}")
    got = set(pq.read_table(index, columns=["id"]).column("id").to_pylist())
    if got != ids:
        errors.append(f"{cdir.name}: items.parquet ids differ from the item JSON "
                      f"({len(got - ids)} extra, {len(ids - got)} missing)")
    return errors


def main() -> int:
    colls = sorted(CAT.glob("*/collection.json"))
    if not colls:
        print(f"error  no collections under {CAT}; run tools/build.py first")
        return 1
    errors = [e for c in colls for e in check_collection(c)]
    for e in errors:
        print(f"error  {e}")
    if errors:
        return 1
    print(f"OK: {len(colls)} collections, each with a stac-geoparquet item index")
    return 0


if __name__ == "__main__":
    sys.exit(main())
