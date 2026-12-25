#!/usr/bin/env python3
"""Offline checks of tools/build.py on a small upstream fixture.

Covers the guarantees the gates over the full build cannot see: the view
reconciliation, overlapping use cases, InSAR stacks, the subset views, the
missing-asset record, the projection upgrade, the id check, and the roles,
sizes and hrefs of product assets.

Run: python3 tests/test_build.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402
import site_config as cfg  # noqa: E402

HOST = "https://capella-open-data.s3.amazonaws.com/"
errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def item(iid: str, collect: str, epsg=None) -> dict:
    parts = iid.split("_")
    mode = {"SP": "spotlight", "SM": "stripmap"}[parts[2]]
    props = {
        "datetime": "2024-05-01T10:00:00Z", "platform": "capella-9",
        "sar:product_type": parts[3], "sar:polarizations": [parts[4]],
        "sar:instrument_mode": mode, "capella:collect_id": collect,
        "proj:shape": [10, 20],
    }
    if epsg:
        props["proj:epsg"] = epsg
    key = f"data/2024/5/1/{iid}/{iid}.tif"
    return {
        "type": "Feature", "stac_version": "1.0.0", "id": iid,
        "stac_extensions": [cfg.PROJ_EXT_OLD],
        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
        "bbox": [0, 0, 1, 1], "properties": props, "links": [],
        "assets": {parts[4]: {"href": HOST + key, "type": "image/tiff; application=geotiff",
                              "roles": ["data"]},
                   "preview": {"href": HOST + f"data/2024/5/1/{collect}_preview.tif",
                               "type": "image/tiff", "roles": ["overview"]}},
    }


def write(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


def collection(title: str, item_hrefs: list[str], children: list[str] = ()) -> dict:
    links = [{"rel": "item", "href": h} for h in item_hrefs]
    links += [{"rel": "child", "href": c} for c in children]
    return {"type": "Collection", "title": title, "links": links}


UA = "0b6f6c62-1a8e-4c3e-9d0f-6a2c1f3b9e01"
UB = "7d2e4a10-55c1-4b7f-8e3a-2f9c0d6b1a02"
A_GEO = "CAPELLA_C09_SP_GEO_HH_20240501100000_20240501100010"
A_SLC = "CAPELLA_C09_SP_SLC_HH_20240501100000_20240501100010"
B_SICD = "CAPELLA_C09_SM_SICD_VV_20240501110000_20240501110010"
IDS = [A_GEO, A_SLC, B_SICD]


def fixture(src: Path, product_view_ids=IDS) -> None:
    day = src / build.DATE_VIEW / "capella-open-data-2024" / "m" / "d"
    write(day / A_GEO / f"{A_GEO}.json", item(A_GEO, UA, epsg=32633))
    write(day / A_SLC / f"{A_SLC}.json", item(A_SLC, UA))
    write(day / B_SICD / f"{B_SICD}.json", item(B_SICD, UB))

    def href(i):
        return f"../../{build.DATE_VIEW}/x/{i}/{i}.json"
    write(src / build.FULL_VIEWS[0] / "p" / "collection.json",
          collection("P", [href(i) for i in product_view_ids]))
    write(src / build.FULL_VIEWS[1] / "m" / "collection.json",
          collection("M", [href(i) for i in IDS]))
    uc = src / build.USE_CASE_VIEW
    write(uc / "other" / "collection.json", collection("Other", [href(A_GEO), href(A_SLC)]))
    write(uc / "disaster" / "collection.json",
          collection("Disaster Reponse", [href(A_GEO)]))
    # InSAR: a site linked as a child, with an extra folder level under it.
    write(uc / "insar" / "collection.json",
          collection("InSAR", [], ["./site/collection.json"]))
    write(uc / "insar" / "site" / "collection.json", collection("Etna,  Italy", []))
    write(uc / "insar" / "site" / "deep" / "sicd" / "collection.json",
          collection("Etna SICD", [href(B_SICD)]))
    write(src / build.CAPITAL_VIEW / "rome" / "collection.json",
          collection("Rome", [href(B_SICD)]))
    write(src / build.CONTEST_VIEW / "collection.json", collection("IEEE", [href(A_GEO)]))


def expect_fail(fn, what: str) -> None:
    try:
        fn()
    except SystemExit:
        return
    errors.append(f"{what}: expected the build to fail")


with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "upstream-stac"
    fixture(src)
    build.SRC = src
    raw = build.read_date_view()
    check(sorted(raw) == sorted(IDS), f"date view ids {sorted(raw)}")
    notes, counts = build.read_views(set(raw))
    check(notes[A_GEO]["use_cases"] == {"Other", "Disaster Response"},
          f"A_GEO use cases {notes[A_GEO]['use_cases']}")
    check(notes[B_SICD]["use_cases"] == {"InSAR"}, f"B use cases {notes[B_SICD]['use_cases']}")
    check(notes[B_SICD]["insar_stack"] == "Etna, Italy",
          f"B stack {notes[B_SICD]['insar_stack']!r}")
    check(notes[B_SICD]["capital"] == "Rome", "B capital")
    check(notes[A_GEO]["contest"] and not notes[A_SLC]["contest"], "contest flags")
    check(counts[build.USE_CASE_VIEW]["item links"] == 4, "use-case link count")

    # A product-type view that lacks an item must stop the build.
    src2 = Path(tmp) / "upstream-bad"
    fixture(src2, product_view_ids=[A_GEO, A_SLC])
    build.SRC = src2
    expect_fail(lambda: build.read_views(set(build.read_date_view())),
                "product-type view missing an item")

    # Transform: href kept, size from the listing, roles, projection v2.
    geo = raw[A_GEO][0]
    geo["_upstream_path"] = "x.json"
    key = f"data/2024/5/1/{A_GEO}/{A_GEO}.tif"
    missing: list[str] = []
    out = build.transform_item(geo, "capella-sar-2024", notes[A_GEO], {key: 1234},
                               set(), missing, {})
    hh = out["assets"]["HH"]
    check(hh["href"] == HOST + key, f"href rewritten to {hh['href']}")
    check(hh["file:size"] == 1234, "file:size from the listing")
    check(hh["roles"] == ["data", "source"], f"roles {hh['roles']}")
    check(out["properties"]["proj:code"] == "EPSG:32633", "proj:epsg to proj:code")
    check("proj:epsg" not in out["properties"], "proj:epsg kept")
    check(cfg.PROJ_EXT in out["stac_extensions"]
          and cfg.PROJ_EXT_OLD not in out["stac_extensions"], "projection extension")
    check(out["properties"]["capella:use_cases"] == ["Disaster Response", "Other"],
          "use cases sorted onto the item")
    check(len(missing) == 1 and "preview" in missing[0],
          f"the preview has no listing entry and must be recorded: {missing}")

    bad = json.loads(json.dumps(raw[A_SLC][0]))
    bad["properties"]["sar:product_type"] = "GEO"
    expect_fail(lambda: build.check_id(bad), "id that disagrees with sar:product_type")
    bad = json.loads(json.dumps(raw[A_SLC][0]))
    bad["id"] = "CAPELLA_C09_SP_SLC_HH_1_2') OR 1=1 --"
    expect_fail(lambda: build.check_id(bad), "id with SQL in it")

    # Collect ids must be canonical UUID strings.
    for value in ("---", "aaaa-0001", 123, None, UA.upper(), UA + "x"):
        bad = json.loads(json.dumps(raw[A_SLC][0]))
        bad["properties"]["capella:collect_id"] = value
        expect_fail(lambda: build.check_id(bad), f"collect id {value!r}")

    # A collect in two years stops the build.
    a, b = raw[A_SLC][0], raw[A_GEO][0]
    expect_fail(lambda: build.check_collect_years({"2024": [a], "2025": [b]}),
                "a collect spanning two years")
    build.check_collect_years({"2024": [a, b]})

    # Projection values that are not EPSG integers stop the build, so upstream
    # text cannot reach the docs through them.
    for props in ({"proj:epsg": "32633\n```sql"}, {"proj:epsg": 3.5},
                  {"proj:code": "EPSG:32633 ```"}, {"proj:code": "WKT:x"}):
        bad = json.loads(json.dumps(raw[A_GEO][0]))
        bad["properties"].pop("proj:epsg", None)
        bad["properties"].update(props)
        expect_fail(lambda: build.transform_item(bad, "capella-sar-2024", notes[A_GEO],
                                                 {key: 1}, set(), [], {}),
                    f"projection {props}")

    # The asset description names the CRS only when the item has one.
    check("Its CRS is EPSG:32633" in hh["description"], f"CRS sentence: {hh['description']}")
    nocrs = json.loads(json.dumps(raw[A_GEO][0]))
    nocrs["properties"].pop("proj:epsg", None)
    out2 = build.transform_item(nocrs, "capella-sar-2024", notes[A_GEO], {key: 1},
                                set(), [], {})
    d = out2["assets"]["HH"]["description"]
    check("no proj:code" in d and "Its CRS" not in d, f"no-CRS sentence: {d}")

    # Checksums come from the table, and only while the size matches.
    build.CHECKSUMS[key] = (1234, "ab" * 32)
    out3 = build.transform_item(json.loads(json.dumps(geo)), "capella-sar-2024",
                                notes[A_GEO], {key: 1234}, set(), [], {})
    check(out3["assets"]["HH"].get("file:checksum") == "1220" + "ab" * 32, "checksum from the table")
    out4 = build.transform_item(json.loads(json.dumps(geo)), "capella-sar-2024",
                                notes[A_GEO], {key: 999}, set(), [], {})
    check("file:checksum" not in out4["assets"]["HH"], "a stale checksum (size differs) is dropped")
    build.CHECKSUMS.clear()

    # A TileDB array is a link, not an asset.
    out5 = build.transform_item(json.loads(json.dumps(geo)), "capella-sar-2024",
                                notes[A_GEO], {key: 1}, {A_GEO}, [], {})
    check("tiledb" not in out5["assets"], "no TileDB asset")
    check(any(x.get("type") == "application/vnd.tiledb" and x["rel"] == "alternate"
              for x in out5["links"]), "TileDB link")

    # Items are grouped into one subcatalog per collect, with relative links
    # that resolve from <collection>/<collect>/<id>/<id>.json.
    groups = build.by_collect([out, raw[A_SLC][0], raw[B_SICD][0]])
    check(sorted(groups) == sorted([UA, UB]) and len(groups[UA]) == 2, "grouped by collect")
    sub = build.collect_catalog("capella-sar-2024", UA, groups[UA])
    rels = {x["rel"]: x["href"] for x in sub["links"] if x["rel"] != "item"}
    check(rels["parent"] == "../collection.json" and rels["root"] == "../../catalog.json",
          f"subcatalog links {rels}")
    check({"describedby", "agents"} <= set(rels), "subcatalog docs links")
    check([x["href"] for x in sub["links"] if x["rel"] == "item"][0] == f"./{A_GEO}/{A_GEO}.json",
          "GEO is listed first")
    ilinks = {x["rel"]: x["href"] for x in out["links"]}
    check(ilinks["root"] == "../../../catalog.json" and ilinks["parent"] == "../catalog.json"
          and ilinks["collection"] == "../../collection.json", f"item links {ilinks}")

    # A year with no configured palette still gets styles.
    cfg.write_styles(Path(tmp) / "styles", "capella-sar-2031", "2031")
    check((Path(tmp) / "styles" / "imaging-mode.json").exists(), "fallback palette")

# A product file re-uploaded in place moves its LastModified. That moves the
# item's `updated` and the year's source_updated, but not items_digest, so
# the sync treats it as a metadata-only change (no new version).
key = "data/x/a.tif"
href = "https://capella-open-data.s3.us-west-2.amazonaws.com/" + key
it = {"id": "a", "properties": {"datetime": "2024-01-01T00:00:00Z"},
      "assets": {"HH": {"href": href, "roles": ["data", "source"]}}}
saved = dict(build.MTIMES)
try:
    build.MTIMES.clear()
    build.MTIMES[key] = "2024-01-01T00:00:00Z"
    one = json.loads(json.dumps(it))
    one["properties"]["updated"] = build.source_updated([one])
    build.MTIMES[key] = "2025-06-01T00:00:00Z"
    two = json.loads(json.dumps(it))
    two["properties"]["updated"] = build.source_updated([two])
    check(one["properties"]["updated"] != two["properties"]["updated"], "updated follows LastModified")
    check(build.items_digest([one]) == build.items_digest([two]),
          "items_digest ignores updated, so an in-place re-upload is metadata-only")
    three = json.loads(json.dumps(two))
    three["properties"]["datetime"] = "2024-01-02T00:00:00Z"
    check(build.items_digest([three]) != build.items_digest([two]), "a real change moves the digest")
finally:
    build.MTIMES.clear()
    build.MTIMES.update(saved)

for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print("OK: build reconciles views and transforms items as documented")
