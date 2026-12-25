#!/usr/bin/env python3
"""Offline checks of tools/build_indexes.py.

One footprint pair per collect, from the preferred product; checksums that
match the bytes; item-index rows whose links resolve from the index.

Needs stac-geoparquet and pyarrow, which build_indexes.py imports.

Run: python3 tests/test_build_indexes.py
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_indexes as bi  # noqa: E402
import site_config as cfg  # noqa: E402

errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def item(iid: str, ptype: str, collect: str, x: float) -> dict:
    return {
        "id": iid,
        "geometry": {"type": "Polygon",
                     "coordinates": [[[x, 0], [x + 1, 0], [x + 1, 1], [x, 1], [x, 0]]]},
        "properties": {"capella:collect_id": collect, "sar:product_type": ptype,
                       "sar:instrument_mode": "spotlight", "sar:polarizations": ["HH"],
                       "platform": "capella-9", "datetime": "2024-01-01T00:00:00Z",
                       "capella:use_cases": ["Other"]},
        "links": [{"rel": "root", "href": "../../../catalog.json"},
                  {"rel": "collection", "href": "../../collection.json"},
                  {"rel": "derived_from", "href": "https://example.org/x.json"}],
    }


items = [item("a-slc", "SLC", "A", 10), item("a-geo", "GEO", "A", 20),
         item("b-sicd", "SICD", "B", 30), item("b-cphd", "CPHD", "B", 40)]
pairs = bi.collect_features(items)
check(len(pairs) == 2, f"{len(pairs)} feature pairs for 2 collects")
by = {p[0]["properties"]["collect_id"]: p for p in pairs}
check(by["A"][0]["properties"]["footprint_from"] == "a-geo", "collect A uses the GEO footprint")
check(by["B"][0]["properties"]["footprint_from"] == "b-sicd", "collect B prefers SICD to CPHD")
check(by["A"][0]["properties"]["products"] == "GEO,SLC", "products list")
check(by["A"][1]["geometry"]["coordinates"] == [20.5, 0.5], "centre of the GEO footprint")

row = bi.absolute_links(items[0], "capella-sar-2024")
hrefs = {x["rel"]: x["href"] for x in row["links"]}
check(hrefs["root"] == f"{cfg.PUBLIC_BASE}/catalog.json", f"root {hrefs['root']}")
check(hrefs["collection"] == f"{cfg.PUBLIC_BASE}/capella-sar-2024/collection.json",
      f"collection {hrefs['collection']}")
check(hrefs["self"] == f"{cfg.PUBLIC_BASE}/capella-sar-2024/A/a-slc/a-slc.json", "self link")
check(hrefs["derived_from"] == "https://example.org/x.json", "absolute link kept")
check(items[0]["links"][0]["href"] == "../../../catalog.json", "the item JSON is not modified")

with tempfile.TemporaryDirectory() as tmp:
    cdir = Path(tmp)
    (cdir / "items.parquet").write_bytes(b"parquet bytes")
    (cdir / "collection.json").write_text(json.dumps({
        "stac_extensions": [],
        "assets": {"items": {"href": "./items.parquet"},
                   "remote": {"href": "https://example.org/r.tif"}}}))
    bi.stamp_assets(cdir)
    coll = json.loads((cdir / "collection.json").read_text())
    a = coll["assets"]["items"]
    check(a["file:size"] == len(b"parquet bytes"), "file:size")
    check(a["file:checksum"] == "1220" + hashlib.sha256(b"parquet bytes").hexdigest(),
          "sha2-256 multihash")
    check("file:size" not in coll["assets"]["remote"], "remote asset left alone")
    check(cfg.FILE_EXT in coll["stac_extensions"], "file extension declared")

for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print("OK: indexes, footprints and checksums behave as documented")
