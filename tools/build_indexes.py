#!/usr/bin/env python3
"""Write each collection's derived files next to its collection.json.

    ~/.local/share/uv/tools/portolan-cli/bin/python tools/build_indexes.py

Run it after tools/build.py. Per collection in build/catalog/ it writes:

- items.parquet: every item JSON, in stac-geoparquet layout (PORTO-FMT-040).
  The item JSON stays normative. The build checks one row per item.
- footprints.pmtiles: one polygon and one centre point per collect, in the
  layers "collects" and "collect_centres". The styles in styles/ read them.

Needs stac-geoparquet and pyarrow (both in the portolan-cli tool
environment) and tippecanoe on PATH.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin

import pyarrow.parquet as pq
from stac_geoparquet.arrow import parse_stac_items_to_arrow, to_parquet

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import site_config as cfg  # noqa: E402
OUT = ROOT / "build" / "catalog"

# The footprint of a collect comes from its most ground-true product.
FOOTPRINT_PREFERENCE = ["GEO", "GEC", "SIDD", "SICD", "SLC", "CPHD", "CSI"]


def load_items(cdir: Path) -> list[dict]:
    """The collection's items: its item links, and those of its collect
    subcatalogs (child links), in link order."""
    coll = json.loads((cdir / "collection.json").read_text())
    items = []
    for link in coll["links"]:
        if link["rel"] == "item":
            items.append(json.loads((cdir / link["href"]).read_text()))
        elif link["rel"] == "child":
            sub = cdir / link["href"]
            for il in json.loads(sub.read_text())["links"]:
                if il["rel"] == "item":
                    items.append(json.loads((sub.parent / il["href"]).read_text()))
    return items


def absolute_links(item: dict, cid: str) -> dict:
    """A copy of the item whose relative links resolve from anywhere.

    The item JSON keeps relative links. A row of items.parquet sits two
    levels higher, so a relative link there would resolve to the wrong
    document.
    The row gets absolute links built from the item's published URL, plus a
    self link to that URL.
    """
    collect = item["properties"]["capella:collect_id"]
    base = f"{cfg.PUBLIC_BASE}/{cid}/{collect}/{item['id']}/{item['id']}.json"
    out = dict(item)
    links = []
    for link in item["links"]:
        link = dict(link)
        if "://" not in link["href"]:
            link["href"] = urljoin(base, link["href"])
        links.append(link)
    links.insert(0, {"rel": "self", "href": base, "type": "application/geo+json"})
    out["links"] = links
    return out


def write_items_parquet(cdir: Path, items: list[dict]) -> None:
    out = cdir / "items.parquet"
    table = parse_stac_items_to_arrow([absolute_links(i, cdir.name) for i in items])
    to_parquet(table, out)
    rows = pq.ParquetFile(out).metadata.num_rows
    if rows != len(items):
        raise SystemExit(f"{out}: {rows} rows for {len(items)} items")


def centroid(geom: dict) -> list[float]:
    ring = geom["coordinates"][0][:-1]
    return [sum(p[0] for p in ring) / len(ring),
            sum(p[1] for p in ring) / len(ring)]


def collect_features(items: list[dict]) -> list[tuple[dict, dict]]:
    """One (polygon, centre point) feature pair per collect, sorted by id.

    The footprint comes from the collect's most ground-true product
    (FOOTPRINT_PREFERENCE), so the polygon is a projected product's when the
    collect has one.
    """
    by_collect: dict[str, list[dict]] = {}
    for it in items:
        by_collect.setdefault(it["properties"]["capella:collect_id"], []).append(it)
    out = []
    for cid, group in sorted(by_collect.items()):
        rep = min(group, key=lambda i: FOOTPRINT_PREFERENCE.index(
            i["properties"]["sar:product_type"]))
        p = rep["properties"]
        props = {
            "collect_id": cid,
            "instrument_mode": p["sar:instrument_mode"],
            "collection_type": p.get("capella:collection_type"),
            "orbit_state": p.get("sat:orbit_state"),
            "incidence_angle": p.get("view:incidence_angle"),
            "polarization": p["sar:polarizations"][0],
            "platform": p["platform"],
            "datetime": p["datetime"],
            "products": ",".join(sorted(
                i["properties"]["sar:product_type"] for i in group)),
            "use_cases": ",".join(p["capella:use_cases"]),
            "footprint_from": rep["id"],
        }
        out.append((
            {"type": "Feature", "properties": props, "geometry": rep["geometry"]},
            {"type": "Feature", "properties": props,
             "geometry": {"type": "Point", "coordinates": centroid(rep["geometry"])}},
        ))
    return out


def write_footprints(cdir: Path, items: list[dict]) -> int:
    features = collect_features(items)
    with tempfile.TemporaryDirectory() as tmp:
        polys = Path(tmp) / "collects.geojsonl"
        points = Path(tmp) / "centres.geojsonl"
        with polys.open("w") as fp, points.open("w") as fc:
            for poly, point in features:
                fp.write(json.dumps(poly) + "\n")
                fc.write(json.dumps(point) + "\n")
        # tippecanoe records its command line in the archive metadata. Run it
        # in the temp dir with relative paths, so the same items give the
        # same bytes and an unchanged collection is not re-uploaded.
        subprocess.run([
            "tippecanoe", "-q", "--force", "-o", "footprints.pmtiles",
            "-Z0", "-z12", "-r1", "--no-feature-limit", "--no-tile-size-limit",
            "--no-simplification-of-shared-nodes", "--detect-shared-borders",
            "-L", f"collects:{polys.name}", "-L", f"collect_centres:{points.name}",
        ], check=True, cwd=tmp)
        shutil.move(Path(tmp) / "footprints.pmtiles", cdir / "footprints.pmtiles")
    return len(features)


def stamp_assets(cdir: Path) -> None:
    """Set file:size and file:checksum on the collection's own assets.

    The checksum is a sha2-256 multihash, as the file extension defines it.
    The upstream product files get file:size from the bucket listing in
    tools/build.py and no checksum.
    """
    path = cdir / "collection.json"
    coll = json.loads(path.read_text())
    for asset in coll["assets"].values():
        href = asset["href"]
        if "://" in href:
            continue
        f = cdir / href
        if not f.exists():
            # Only before the first tools/thumbnails.sh run. tests/test_links.py
            # fails on the missing file, so it cannot be published.
            print(f"warning: {path}: asset {href} is missing", file=sys.stderr)
            continue
        data = f.read_bytes()
        asset["file:size"] = len(data)
        asset["file:checksum"] = "1220" + hashlib.sha256(data).hexdigest()
    if cfg.FILE_EXT not in coll["stac_extensions"]:
        coll["stac_extensions"].append(cfg.FILE_EXT)
    path.write_text(json.dumps(coll, indent=2, ensure_ascii=False) + "\n")


def main() -> int:
    for cdir in sorted(p for p in OUT.iterdir() if (p / "collection.json").exists()):
        items = load_items(cdir)
        write_items_parquet(cdir, items)
        n = write_footprints(cdir, items)
        stamp_assets(cdir)
        print(f"{cdir.name}: {len(items)} items, {n} collects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
