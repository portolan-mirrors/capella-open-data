#!/usr/bin/env python3
"""Build the published catalog in build/catalog/ from the upstream STAC.

    tools/fetch_upstream.sh      # sources/upstream-stac/, sources/data-listing.txt
    python3 tools/build.py       # build/catalog/ (STAC JSON and generated docs)
    tools/build_indexes.py       # items.parquet, footprints.pmtiles

The upstream catalog offers six views of one set of items: by date, product
type, instrument mode, use case, capital city, and the IEEE 2026 data contest.
Only the date view holds item files. The other views are collections whose
item links point into it. This build keeps one copy of each item, read from
the date view, and groups the items into one collection per year.

What the other views said about an item is not lost. Use case, InSAR stack,
capital city and contest membership become item properties.

The build checks its counts before it writes anything:

- Each item id appears once in the date view.
- The product-type and instrument-mode views hold the same set of ids.
- The use-case view covers every id. The capital and contest views hold a
  subset.

Stdlib only, so CI runs it without installing anything.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import site_config as cfg  # noqa: E402
import docs  # noqa: E402

SRC = ROOT / "sources" / "upstream-stac"
LISTING = ROOT / "sources" / "data-listing.txt"
FETCHED = ROOT / "sources" / "fetched_at.txt"
TRACKED = ROOT / "catalog"
OUT = ROOT / "build" / "catalog"
# The sync record, tracked in git and written by tools/sync.py: per
# collection, the digest of the items last published, when that version was
# made, and the archived earlier versions of its item index.
STATE = ROOT / "sync" / "state.json"
CHANGES = ROOT / "build" / "sync-collections.json"

DATE_VIEW = "capella-open-data-by-datetime"
FULL_VIEWS = ("capella-open-data-by-product-type",
              "capella-open-data-by-instrument-mode")
USE_CASE_VIEW = "capella-open-data-by-use-case"
CAPITAL_VIEW = "capella-open-data-by-capital"
CONTEST_VIEW = "capella-open-data-ieee-data-contest"

POLARIZATIONS = ("HH", "HV", "VH", "VV")

# Upstream spells one use case two ways. Both mean the same group.
USE_CASE_SPELLING = {"Disaster Reponse": "Disaster Response"}


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def fail(msg: str) -> None:
    raise SystemExit(f"build failed: {msg}")


# --------------------------------------------------------------------------
# Read upstream
# --------------------------------------------------------------------------

def read_date_view() -> dict[str, tuple[dict, str]]:
    """Map item id to (item, year folder). Fails on a duplicate id."""
    items: dict[str, tuple[dict, str]] = {}
    for path in sorted((SRC / DATE_VIEW).rglob("*.json")):
        if path.name in ("catalog.json", "collection.json"):
            continue
        item = load(path)
        if item.get("type") != "Feature":
            fail(f"{path} is not a STAC item")
        year = next((p for p in path.parts if re.fullmatch(
            r"capella-open-data-\d{4}", p)), None)
        if year is None:
            fail(f"{path} is outside a year folder")
        if item["id"] in items:
            fail(f"item id {item['id']} appears twice in the date view")
        items[item["id"]] = (item, year[-4:])
    return items


def item_ids_under(directory: Path) -> dict[Path, set[str]]:
    """Map each collection.json under directory to the item ids it links."""
    out = {}
    for path in sorted(directory.rglob("collection.json")):
        ids = set()
        for link in load(path).get("links", []):
            if link.get("rel") == "item":
                ids.add(Path(link["href"]).stem)
        out[path] = ids
    return out


def read_views(ids: set[str]) -> tuple[dict, dict]:
    """Check every view against the date view. Return the per-item
    annotations and the view counts that the docs print."""
    counts = {"date view items": len(ids)}
    for view in FULL_VIEWS:
        links = item_ids_under(SRC / view)
        union = set().union(*links.values())
        n_links = sum(len(v) for v in links.values())
        counts[view] = {"item links": n_links, "unique ids": len(union)}
        if union != ids:
            fail(f"{view} holds {len(union)} ids, the date view {len(ids)};"
                 f" {len(union - ids)} only in the view,"
                 f" {len(ids - union)} only in the date view")
        if n_links != len(union):
            fail(f"{view} links {n_links} items but {len(union)} are unique")

    notes = collections.defaultdict(lambda: {
        "use_cases": set(), "insar_stack": None, "capital": None,
        "contest": False})

    # Use cases. A top-level use-case directory is one use case. Under InSAR
    # each site is a child collection, split again by product type.
    uc_links = 0
    for uc_dir in sorted(p for p in (SRC / USE_CASE_VIEW).iterdir()
                         if p.is_dir()):
        uc = load(uc_dir / "collection.json")
        top = USE_CASE_SPELLING.get(uc["title"].strip(), uc["title"].strip())
        # The use case's child links name its sites. A site folder can hold
        # extra nesting (upstream turned a "/" in one title into a folder),
        # so find the site by link, not by depth.
        sites = {(uc_dir / x["href"]).resolve() for x in uc["links"]
                 if x["rel"] == "child"}
        for path, members in item_ids_under(uc_dir).items():
            uc_links += len(members)
            stack = None
            if path.parent != uc_dir:
                d = path.parent
                while (d / "collection.json").resolve() not in sites:
                    if d == uc_dir:
                        fail(f"{path} is under no child of {uc_dir.name}")
                    d = d.parent
                stack = " ".join(load(d / "collection.json")["title"].split())
            for i in members:
                if i not in ids:
                    fail(f"use case {top} links {i}, absent from the date view")
                notes[i]["use_cases"].add(top)
                if stack:
                    notes[i]["insar_stack"] = stack
    missing = ids - set(notes)
    if missing:
        fail(f"{len(missing)} items have no use case, e.g. {sorted(missing)[0]}")
    counts[USE_CASE_VIEW] = {"item links": uc_links, "unique ids": len(notes)}

    cap_ids = set()
    for path, members in item_ids_under(SRC / CAPITAL_VIEW).items():
        city = load(path)["title"].strip()
        for i in members:
            if i not in ids:
                fail(f"capital {city} links {i}, absent from the date view")
            if notes[i]["capital"] not in (None, city):
                fail(f"{i} is listed under two capitals")
            notes[i]["capital"] = city
            cap_ids.add(i)
    counts[CAPITAL_VIEW] = {"unique ids": len(cap_ids)}

    contest = set().union(*item_ids_under(SRC / CONTEST_VIEW).values())
    if contest - ids:
        fail(f"{len(contest - ids)} contest items are absent from the date view")
    for i in contest:
        notes[i]["contest"] = True
    counts[CONTEST_VIEW] = {"unique ids": len(contest)}
    return notes, counts


MTIMES: dict[str, str] = {}


def read_listing() -> tuple[dict[str, int], set[str]]:
    """Object sizes under data/, and the names of the TileDB arrays.

    Also fills MTIMES with each object's LastModified (UTC; fetch_upstream.sh
    lists with TZ=UTC), the source's own edit date."""
    sizes: dict[str, int] = {}
    tiledb: set[str] = set()
    for line in LISTING.read_text().splitlines():
        parts = line.split(None, 3)
        if len(parts) != 4:
            continue
        key = parts[3]
        sizes[key] = int(parts[2])
        MTIMES[key] = f"{parts[0]}T{parts[1]}Z"
        m = re.match(r"data/tiledb/([^/]+)/", key)
        if m:
            tiledb.add(m.group(1))
    if not sizes:
        fail(f"{LISTING} is empty; run tools/fetch_upstream.sh")
    return sizes, tiledb


# --------------------------------------------------------------------------
# Items
# --------------------------------------------------------------------------

PRODUCT_DESCRIPTIONS = {
    "SLC": "Capella SLC, {pol}, {mode}, {when} UTC. Complex samples in "
           "slant-range geometry, no map projection.",
    "GEO": "Capella GEO, {pol}, {mode}, {when} UTC. Amplitude, "
           "terrain-corrected and map-projected. {crs}",
    "GEC": "Capella GEC, {pol}, {mode}, {when} UTC. Amplitude, map-projected "
           "on the ellipsoid without terrain correction. {crs}",
    "SICD": "Capella SICD, {pol}, {mode}, {when} UTC. Complex image in the "
            "NGA SICD format, an NITF container.",
    "SIDD": "Capella SIDD, {pol}, {mode}, {when} UTC. Detected image in the "
            "NGA SIDD format, an NITF container.",
    "CPHD": "Capella CPHD, {pol}, {mode}, {when} UTC. Phase history before "
            "image formation (NGA CPHD format). No IANA media type exists.",
    "CSI": "Capella colorized subaperture image, {pol}, {mode}, {when} UTC. "
           "Map-projected GeoTIFF. {crs}",
}

ASSET_TITLES = {
    "SLC": "Single Look Complex GeoTIFF (complex int16, slant range)",
    "GEO": "Geocoded terrain-corrected GeoTIFF (amplitude)",
    "GEC": "Geocoded ellipsoid-corrected GeoTIFF (amplitude)",
    "SICD": "Sensor Independent Complex Data (SICD) in NITF",
    "SIDD": "Sensor Independent Derived Data (SIDD) in NITF",
    "CPHD": "Compensated Phase History Data (CPHD)",
    "CSI": "Colorized Subaperture Image GeoTIFF",
}


def https_key(href: str) -> str:
    m = re.match(r"https://capella-open-data\.s3(?:\.us-west-2)?"
                 r"\.amazonaws\.com/(.+)$", href)
    if not m:
        fail(f"asset href outside the Capella bucket: {href}")
    return m.group(1)


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def check_collect_years(by_year: dict[str, list[dict]]) -> None:
    """The docs say a collect never spans two years. Keep that true."""
    seen: dict[str, str] = {}
    for year, items in by_year.items():
        for it in items:
            c = it["properties"]["capella:collect_id"]
            if seen.setdefault(c, year) != year:
                fail(f"collect {c} has items in {seen[c]} and {year}")


def check_id(item: dict) -> None:
    """The id names the product type and polarization; they must agree."""
    # The id also lands in generated SQL examples, so it must be plain.
    if not re.fullmatch(r"CAPELLA_[A-Z0-9_]+", item["id"]):
        fail(f"{item['id']!r} is not a plain Capella product id")
    parts = item["id"].split("_")
    p = item["properties"]
    cid = p.get("capella:collect_id")
    if not (isinstance(cid, str) and UUID_RE.fullmatch(cid)):
        fail(f"{item['id']}: capella:collect_id {cid!r} is not a canonical UUID")
    if len(parts) != 7 or parts[0] != "CAPELLA":
        fail(f"{item['id']}: id is not CAPELLA_<sat>_<mode>_<product>_<pol>_<start>_<end>")
    if parts[3] != p["sar:product_type"]:
        fail(f"{item['id']}: id says {parts[3]}, sar:product_type {p['sar:product_type']}")
    if [parts[4]] != p["sar:polarizations"]:
        fail(f"{item['id']}: id says {parts[4]}, sar:polarizations {p['sar:polarizations']}")
    mode = {"SP": "spotlight", "SS": "sliding_spotlight", "SM": "stripmap"}.get(parts[2])
    if mode != p["sar:instrument_mode"]:
        fail(f"{item['id']}: id says {parts[2]}, sar:instrument_mode {p['sar:instrument_mode']}")


def transform_item(item: dict, coll_id: str, note: dict,
                   sizes: dict[str, int], tiledb: set[str],
                   missing: list[str], shared: dict[str, int]) -> dict:
    check_id(item)
    p = dict(item["properties"])
    ptype = p["sar:product_type"]

    p["capella:use_cases"] = sorted(note["use_cases"])
    if note["insar_stack"]:
        p["capella:insar_stack"] = note["insar_stack"]
    if note["capital"]:
        p["capella:capital"] = note["capital"]
    p["capella:ieee_data_contest_2026"] = note["contest"]
    # The upstream property is set on 73 items only. The use-case list above
    # replaces it.
    p.pop("capella:use_case", None)

    # Projection v1.1.0 becomes v2.0.0, the version the Portolan extension
    # registry pins: proj:epsg becomes proj:code. proj:shape is [rows, cols].
    # 30 CPHD items give a third dimension, kept as capella:cphd_shape.
    if "proj:epsg" in p:
        epsg = p.pop("proj:epsg")
        if epsg is not None and not isinstance(epsg, int):
            fail(f"{item['id']}: proj:epsg {epsg!r} is not an integer")
        p["proj:code"] = f"EPSG:{epsg}" if epsg is not None else None
    if p.get("proj:code") is not None and not re.fullmatch(r"EPSG:\d+", p["proj:code"]):
        fail(f"{item['id']}: proj:code {p['proj:code']!r} is not EPSG:<integer>")
    shape = p.get("proj:shape")
    if isinstance(shape, list) and len(shape) != 2:
        p["capella:cphd_shape"] = p.pop("proj:shape")

    exts = [e for e in item.get("stac_extensions", []) if e != cfg.PROJ_EXT_OLD]
    if any(k.startswith("proj:") for k in p):
        exts.append(cfg.PROJ_EXT)
    for ext in (cfg.SAR_EXT, cfg.FILE_EXT):
        if ext not in exts:
            exts.append(ext)

    when = p["datetime"][:16].replace("T", " ")
    mode = p["sar:instrument_mode"].replace("_", " ")
    assets = {}
    for key, asset in item["assets"].items():
        a = dict(asset)
        # The href stays as upstream wrote it. The key finds its size.
        k = https_key(a["href"])
        if k in sizes:
            a["file:size"] = sizes[k]
        else:
            missing.append(f"{item['id']} {key} {a['href']}")
        if key in POLARIZATIONS:
            a["title"] = f"{ASSET_TITLES[ptype]}, {key}"
            # The upstream original, linked where Capella publishes it
            # (PORTO-FMT-002). The source role exempts it from the COG
            # requirement (PORTO-FMT-045); the GeoTIFFs are tiled with
            # internal overviews but fail a strict COG check.
            a["roles"] = ["data", "source"]
            crs = (f"Its CRS is {p['proj:code']} (proj:code)."
                   if p.get("proj:code") else
                   "The item has no proj:code; read the CRS from the file.")
            a["description"] = PRODUCT_DESCRIPTIONS[ptype].format(
                pol=key, mode=mode, when=when, crs=crs).strip()
            if ptype == "CPHD":
                a["type"] = "application/octet-stream"
        elif key == "metadata":
            a["title"] = "Extended metadata (Capella JSON)"
            a["description"] = ("Capella's sidecar JSON: collect geometry, "
                                "radar parameters, orbit state vectors and "
                                "processing settings for this product.")
        elif key == "preview":
            a["title"] = "Preview: reduced-resolution amplitude COG"
            n = shared.get(a["href"], 1)
            a["description"] = (
                "A detected amplitude image at reduced resolution, for display."
                + (f" {n} products of this collect link the same file."
                   if n > 1 else " Only this product links this file."))
        elif key == "thumbnail":
            a["title"] = "Thumbnail (PNG)"
            a["description"] = "A small PNG quicklook of the collect."
        assets[key] = a

    if item["id"] in tiledb:
        assets["tiledb"] = {
            "href": f"{cfg.UPSTREAM_DATA_BASE}data/tiledb/{item['id']}/",
            "type": "application/octet-stream",
            "title": "TileDB array of the same product",
            "description": (
                "A TileDB dense array directory, not a single file. Open it "
                "with TileDB at s3://capella-open-data/data/tiledb/"
                f"{item['id']} (anonymous access, region us-west-2)."),
            "roles": ["data", "source"],
        }

    up_path = item["_upstream_path"]
    links = [
        {"rel": "root", "href": "../../catalog.json",
         "type": "application/json", "title": cfg.CATALOG_TITLE},
        {"rel": "parent", "href": "../collection.json",
         "type": "application/json"},
        {"rel": "collection", "href": "../collection.json",
         "type": "application/json"},
        {"rel": "derived_from", "href": cfg.UPSTREAM_STAC_BASE + up_path,
         "type": "application/geo+json",
         "title": "Upstream STAC item (Capella Open Data)"},
        {"rel": "license", "href": cfg.LICENSE_URL, "type": "text/html",
         "title": "Creative Commons Attribution 4.0 International"},
    ]

    out = {
        "type": "Feature",
        "stac_version": cfg.STAC_VERSION,
        "stac_extensions": exts,
        "id": item["id"],
        "geometry": item["geometry"],
        "bbox": item["bbox"],
        "properties": p,
        "links": links,
        "assets": assets,
        "collection": coll_id,
    }
    return out


# --------------------------------------------------------------------------
# Collections and catalog
# --------------------------------------------------------------------------

def summaries(items: list[dict]) -> dict:
    def values(key):
        out = set()
        for it in items:
            v = it["properties"].get(key)
            if isinstance(v, list):
                out.update(v)
            elif v is not None:
                out.add(v)
        return sorted(out)

    def rng(key):
        vals = [it["properties"][key] for it in items
                if isinstance(it["properties"].get(key), (int, float))]
        return {"minimum": min(vals), "maximum": max(vals)} if vals else None

    s = {k: values(k) for k in (
        "constellation", "platform", "instruments", "sar:instrument_mode",
        "sar:frequency_band", "sar:product_type", "sar:polarizations",
        "sar:observation_direction", "sat:orbit_state")}
    s["sar:center_frequency"] = values("sar:center_frequency")
    for k in ("view:incidence_angle", "sar:resolution_range",
              "sar:resolution_azimuth"):
        r = rng(k)
        if r:
            s[k] = r
    return s


def extent(items: list[dict]) -> dict:
    bb = [it["bbox"] for it in items]
    times = sorted(t for it in items for t in (
        it["properties"].get("start_datetime") or it["properties"]["datetime"],
        it["properties"].get("end_datetime") or it["properties"]["datetime"]))
    return {
        "spatial": {"bbox": [[min(b[0] for b in bb), min(b[1] for b in bb),
                              max(b[2] for b in bb), max(b[3] for b in bb)]]},
        "temporal": {"interval": [[times[0], times[-1]]]},
    }


ITEM_ASSETS = {
    "HH": {"title": "Product file, HH polarization", "roles": ["data", "source"],
           "description": "The upstream product file. Its format depends on "
                          "sar:product_type.",
           "sar:polarizations": ["HH"]},
    "VV": {"title": "Product file, VV polarization", "roles": ["data", "source"],
           "description": "The upstream product file. Its format depends on "
                          "sar:product_type.",
           "sar:polarizations": ["VV"]},
    "metadata": {"title": "Extended metadata (Capella JSON)",
                 "description": "Capella's sidecar JSON. SLC, GEO, GEC and "
                                "CSI items have it.",
                 "type": "application/json", "roles": ["metadata"]},
    "preview": {"title": "Preview: reduced-resolution amplitude COG",
                "description": "Usually shared by the products of one collect. "
                               "The asset description says how many.",
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "roles": ["overview"]},
    "thumbnail": {"title": "Thumbnail (PNG)",
                  "description": "A small PNG quicklook of the collect.",
                  "type": "image/png", "roles": ["thumbnail"]},
    "tiledb": {"title": "TileDB array of the same product",
               "description": "A TileDB array directory. Some SLC, GEO and "
                              "GEC items have one.",
               "type": "application/octet-stream", "roles": ["data", "source"]},
}


def nav_links(rel_path: str) -> list[dict]:
    """The four navigation links for the object at rel_path."""
    return [
        {"rel": "alternate", "href": cfg.browser_url(rel_path),
         "type": "text/html", "title": "Open in the Portolan data browser"},
        {"rel": "vcs", "href": cfg.REPO_URL, "type": "text/html",
         "title": "Source repository"},
        {"rel": "issues", "href": cfg.REPO_URL + "/issues",
         "type": "text/html", "title": "Report a problem"},
        {"rel": "about", "href": cfg.SOURCE_COOP_PAGE, "type": "text/html",
         "title": "Hosting page on Source Cooperative"},
    ]


def merge_links(existing: list[dict], generated: list[dict]) -> list[dict]:
    """Replace links the generator owns, keep every other link."""
    owned = {(g["rel"], g.get("type")) for g in generated}
    kept = [x for x in existing if (x["rel"], x.get("type")) not in owned]
    return kept + generated


def items_digest(items: list[dict]) -> str:
    """sha256 over the canonical JSON of the items, in id order. Equal
    digests mean the collection's published items did not change."""
    h = hashlib.sha256()
    for it in sorted(items, key=lambda i: i["id"]):
        h.update(json.dumps(it, sort_keys=True, separators=(",", ":")).encode())
        h.update(b"\n")
    return h.hexdigest()


def source_updated(items: list[dict]) -> str | None:
    """The newest LastModified of the collection's product files."""
    times = [MTIMES[k] for it in items for a in it["assets"].values()
             if (k := https_key(a["href"])) in MTIMES]
    return max(times) if times else None


def version_assets(cid: str, versions: list[dict]) -> dict:
    """One archive asset per earlier version of the item index."""
    out = {}
    for v in versions:
        label = v["label"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(-\d+)?", label):
            fail(f"{STATE}: {cid} version label {label!r} is not a date")
        out[f"version-{label}"] = {
            "href": f"{cfg.PUBLIC_BASE}/{cid}/versions/{label}.parquet",
            "type": "application/vnd.apache.parquet",
            "title": f"Item index, version {label}",
            "description": f"The item index as published from {label} until "
                           f"{v['replaced']}, when a sync replaced it. It never "
                           "changes. `items` is the current version.",
            "roles": ["archive"],
            "file:size": int(v["file:size"]),
            "file:checksum": v["file:checksum"],
        }
    return out


def build_collection(year: str, items: list[dict], updated: str,
                     versions: list[dict] | None = None) -> dict:
    cid = cfg.collection_id(year)
    meta = cfg.YEARS.get(year, {})
    links = [
        {"rel": "root", "href": "../catalog.json", "type": "application/json",
         "title": cfg.CATALOG_TITLE},
        {"rel": "parent", "href": "../catalog.json",
         "type": "application/json", "title": cfg.CATALOG_TITLE},
        {"rel": "self", "href": f"{cfg.PUBLIC_BASE}/{cid}/collection.json",
         "type": "application/json"},
        {"rel": "license", "href": cfg.LICENSE_URL, "type": "text/html",
         "title": "Creative Commons Attribution 4.0 International"},
        {"rel": "via", "href": cfg.AWS_REGISTRY_PAGE, "type": "text/html",
         "title": "Capella Space Open Data on the Registry of Open Data on AWS"},
        {"rel": "canonical", "href": cfg.UPSTREAM_STAC_ROOT,
         "type": "application/json",
         "title": "Upstream static STAC catalog (Capella Space)"},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
         "title": "Collection README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
         "title": "Collection agent guide"},
        {"rel": "pmtiles", "href": "./footprints.pmtiles",
         "type": "application/vnd.pmtiles",
         "title": "Collect footprints and centres (PMTiles)",
         "pmtiles:layers": ["collects", "collect_centres"]},
    ]
    links += nav_links(f"{cid}/collection.json")
    for it in sorted(items, key=lambda i: (i["properties"]["datetime"], i["id"])):
        ip = it["properties"]
        pol = ",".join(ip["sar:polarizations"])
        links.append({"rel": "item", "href": f"./{it['id']}/{it['id']}.json",
                      "type": "application/geo+json",
                      "title": f"{ip['sar:product_type']} {pol}, "
                               f"{ip['sar:instrument_mode'].replace('_', ' ')}"
                               f", {ip['datetime'][:16].replace('T', ' ')} UTC"})

    assets = {
        "items": {
            "href": "./items.parquet",
            "type": "application/vnd.apache.parquet",
            "title": "Item index (stac-geoparquet, one row per item)",
            "description": "Every item of this collection as one GeoParquet "
                           "row, derived from the item JSON. Query it with "
                           "DuckDB; the AGENTS.md has recipes.",
            "roles": ["collection-mirror"],
        },
        "thumbnail": {
            "href": "./thumbnail.png", "type": "image/png",
            "title": f"Collect footprints, {year}",
            "description": "The default style (imaging mode) over a "
                           "basemap, framed on the collection extent.",
            "roles": ["thumbnail"],
        },
    }
    for i, st in enumerate(cfg.STYLES):
        roles = ["style", "default"] if i == 0 else ["style"]
        assets[f"style-{st['id']}"] = {
            "href": f"./styles/{st['id']}.json",
            "type": "application/vnd.mapbox.style+json",
            "title": st["title"],
            "description": st["description"],
            "roles": roles,
        }

    assets.update(version_assets(cid, versions or []))
    exts = [cfg.PORTOLAN_SCHEMA, cfg.WEB_MAP_LINKS_EXT, cfg.SAR_EXT,
            cfg.SAT_EXT, cfg.VIEW_EXT]
    return {
        "type": "Collection",
        "stac_version": cfg.STAC_VERSION,
        "stac_extensions": exts,
        "id": cid,
        "title": cfg.collection_title(year),
        "description": docs.collection_description(year, items, meta),
        "keywords": cfg.KEYWORDS,
        "license": cfg.LICENSE,
        "providers": cfg.PROVIDERS,
        "extent": extent(items),
        "summaries": summaries(items),
        "item_assets": ITEM_ASSETS,
        "assets": assets,
        "links": links,
        "updated": updated,
        "capella:source_updated": source_updated(items),
    }


def main() -> int:
    if not SRC.is_dir():
        fail(f"{SRC} is missing; run tools/fetch_upstream.sh")
    fetched = FETCHED.read_text().strip() if FETCHED.exists() else None
    state = load(STATE) if STATE.exists() else {"collections": {}}
    updated = fetched or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")

    raw = read_date_view()
    for path in (SRC / DATE_VIEW).rglob("*.json"):
        if path.name not in ("catalog.json", "collection.json"):
            iid = path.stem
            if iid in raw:
                raw[iid][0]["_upstream_path"] = str(path.relative_to(SRC))
    notes, counts = read_views(set(raw))
    sizes, tiledb = read_listing()

    # How many items link each preview, so its description can say so.
    shared = collections.Counter(
        a["href"] for item, _ in raw.values()
        for key, a in item["assets"].items() if key == "preview")

    by_year: dict[str, list[dict]] = collections.defaultdict(list)
    missing: list[str] = []
    year_mismatch = 0
    for iid in sorted(raw):
        item, year = raw[iid]
        if item["properties"]["datetime"][:4] != year:
            year_mismatch += 1
        cid = cfg.collection_id(year)
        by_year[year].append(transform_item(item, cid, notes[iid], sizes,
                                            tiledb, missing, shared))
    if missing:
        fail(f"{len(missing)} asset hrefs name no object in the bucket"
             f" listing, e.g. {missing[0]}")
    if year_mismatch:
        fail(f"{year_mismatch} items sit in a year folder that differs"
             " from their datetime")
    check_collect_years(by_year)
    total = sum(len(v) for v in by_year.values())
    if total != len(raw):
        fail(f"wrote {total} items from {len(raw)} upstream items")

    orphans = sorted(tiledb - set(raw))
    counts["tiledb arrays"] = len(tiledb)
    counts["tiledb arrays linked"] = len(tiledb & set(raw))
    counts["tiledb arrays with no item"] = len(orphans)
    counts["asset hrefs with no object"] = len(missing)

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(TRACKED, OUT, ignore=shutil.ignore_patterns(".gitkeep"))

    years = sorted(by_year)
    # A collection whose items did not change keeps the `updated` of the
    # version that published them, so its files rebuild byte for byte and a
    # sync re-uploads nothing for it.
    changes = {}
    for year in years:
        cid = cfg.collection_id(year)
        prev = state["collections"].get(cid, {})
        digest = items_digest(by_year[year])
        same = prev.get("items_digest") == digest
        changes[cid] = {"items_digest": digest, "changed": not same,
                        "updated": prev["updated"] if same else updated,
                        "items": len(by_year[year])}
    root_updated = max(c["updated"] for c in changes.values())
    counts["fetched_at"] = root_updated
    for year in years:
        items = by_year[year]
        cid = cfg.collection_id(year)
        cdir = OUT / cid
        for it in items:
            write_json(cdir / it["id"] / f"{it['id']}.json", it)
        coll = build_collection(year, items, changes[cid]["updated"],
                                state["collections"].get(cid, {}).get("versions"))
        write_json(cdir / "collection.json", coll)
        (cdir / "README.md").write_text(
            docs.collection_readme(year, coll, items), encoding="utf-8")
        (cdir / "AGENTS.md").write_text(
            docs.collection_agents(year, coll, items, years), encoding="utf-8")
        cfg.write_styles(cdir / "styles", cid, year)

    root = load(TRACKED / "catalog.json")
    gen = [{"rel": "child", "href": f"./{cfg.collection_id(y)}/collection.json",
            "type": "application/json", "title": cfg.collection_title(y)}
           for y in years]
    root["links"] = [x for x in root["links"] if x["rel"] != "child"]
    root["links"] = merge_links(root["links"], nav_links("catalog.json")) + gen
    root["updated"] = root_updated
    write_json(OUT / "catalog.json", root)
    all_items = [it for y in years for it in by_year[y]]
    (OUT / "README.md").write_text(
        docs.root_readme(root, by_year, counts), encoding="utf-8")

    report = {"counts": counts, "items_per_year": {
        y: len(by_year[y]) for y in years}, "missing_assets": missing,
        "tiledb_orphans": orphans}
    write_json(ROOT / "build" / "build-report.json", report)
    write_json(CHANGES, changes)
    print(json.dumps({"items": len(all_items), **report["items_per_year"],
                      "missing assets": len(missing),
                      "tiledb orphans": len(orphans)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
