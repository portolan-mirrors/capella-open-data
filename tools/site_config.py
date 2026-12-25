"""Fixed values for the build: URLs, providers, license, and styles.

One home for each value. tools/build.py and tools/docs.py import it.
"""
from __future__ import annotations

import json
from pathlib import Path

SLUG = "capella-open-data"
PUBLIC_BASE = f"https://data.source.coop/portolan-mirrors/{SLUG}"
SOURCE_COOP_PAGE = f"https://source.coop/portolan-mirrors/{SLUG}"
REPO_URL = f"https://github.com/portolan-mirrors/{SLUG}"
CONTACT_EMAIL = "nissim@radiant.earth"
BROWSER_PREFIX = "https://browser.portolan-sdi.org/#/external/"

CATALOG_TITLE = "Capella Space Open Data (X-band SAR)"
STAC_VERSION = "1.1.0"

UPSTREAM_STAC_ROOT = (
    "https://capella-open-data.s3.us-west-2.amazonaws.com/stac/catalog.json")
UPSTREAM_STAC_BASE = "https://capella-open-data.s3.us-west-2.amazonaws.com/stac/"
UPSTREAM_DATA_BASE = "https://capella-open-data.s3.us-west-2.amazonaws.com/"
AWS_REGISTRY_PAGE = "https://registry.opendata.aws/capella_opendata/"

LICENSE = "CC-BY-4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
# Capella's licensing terms for this collection, and the credit line they ask for.
LICENSING_PAGE = "https://www.capellaspace.com/legal/data-licensing"
CREDIT = "© Capella Space Corp, All Rights Reserved."

SAR_EXT = "https://stac-extensions.github.io/sar/v1.0.0/schema.json"
SAT_EXT = "https://stac-extensions.github.io/sat/v1.0.0/schema.json"
VIEW_EXT = "https://stac-extensions.github.io/view/v1.0.0/schema.json"
FILE_EXT = "https://stac-extensions.github.io/file/v2.1.0/schema.json"
PROJ_EXT_OLD = "https://stac-extensions.github.io/projection/v1.1.0/schema.json"
PROJ_EXT = "https://stac-extensions.github.io/projection/v2.0.0/schema.json"
WEB_MAP_LINKS_EXT = (
    "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json")
PORTOLAN_SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"

KEYWORDS = ["SAR", "synthetic aperture radar", "X-band", "Capella Space",
            "spotlight", "stripmap", "SLC", "SICD", "CPHD", "InSAR"]

# The upstream collections name Capella Space as licensor, producer and
# processor. The host is this mirror. Exactly one host, listed last
# (PORTO-CORE-046, PORTO-CORE-047).
PROVIDERS = [
    {"name": "Capella Space",
     "roles": ["licensor", "producer", "processor"],
     "url": "https://www.capellaspace.com/"},
    {"name": "Portolan Mirrors on Source Cooperative",
     "roles": ["host"],
     "url": SOURCE_COOP_PAGE,
     "email": CONTACT_EMAIL},
]

# Notes for one year that the data cannot tell a reader. Each one is sourced.
YEARS: dict[str, dict] = {}


def collection_id(year: str) -> str:
    return f"capella-sar-{year}"


def collection_title(year: str) -> str:
    return f"Capella X-band SAR products acquired in {year}"


def browser_url(rel_path: str) -> str:
    url = f"{PUBLIC_BASE}/{rel_path}"
    return BROWSER_PREFIX + url.removeprefix("https://")


# --------------------------------------------------------------------------
# Styles. One source layer of footprint polygons and one of centre points,
# both in footprints.pmtiles (tools/build_indexes.py). The point layer keeps
# small footprints visible at world zoom. Each style colors both layers with
# the same expression, and the fill layer carries the legend.
# --------------------------------------------------------------------------

MODE_VALUES = ["spotlight", "sliding_spotlight", "stripmap"]
ORBIT_VALUES = ["ascending", "descending"]

# A different palette per year, so sibling cards do not read as one dataset.
MODE_PALETTES = {
    "2021": ["#1b9e77", "#d95f02", "#7570b3"],
    "2022": ["#e7298a", "#66a61e", "#e6ab02"],
    "2023": ["#1f78b4", "#ff7f00", "#33a02c"],
    "2024": ["#d7301f", "#2171b5", "#238b45"],
    "2025": ["#6a3d9a", "#b15928", "#1f9fb4"],
    "2026": ["#c51b7d", "#4d9221", "#2c7fb8"],
}
# A year with no palette above, such as the first build of a new year, gets
# one of these by year number, so a refresh never stops on a missing key.
FALLBACK_PALETTES = [
    ["#8c510a", "#01665e", "#c51b7d"],
    ["#b2182b", "#2166ac", "#4d9221"],
    ["#762a83", "#1b7837", "#e08214"],
]
ORBIT_PALETTE = ["#e66101", "#5e3c99"]


def mode_palette(year: str) -> list[str]:
    if year in MODE_PALETTES:
        return MODE_PALETTES[year]
    return FALLBACK_PALETTES[int(year) % len(FALLBACK_PALETTES)]
# step expression: below 25 degrees, 25 to 35, 35 to 45, 45 and above.
INCIDENCE_BANDS = ["#fef0d9", 25, "#fdcc8a", 35, "#fc8d59", 45, "#d7301f"]

STYLES = [
    {"id": "imaging-mode", "title": "Collects by imaging mode",
     "description": "Spotlight, sliding spotlight and stripmap collects in "
                    "different colors."},
    {"id": "orbit-direction", "title": "Collects by orbit direction",
     "description": "Ascending and descending passes. Repeat-pass "
                    "interferometry needs the same direction."},
    {"id": "incidence-angle", "title": "Collects by incidence angle",
     "description": "Incidence angle at scene centre, in 10-degree bands. "
                    "Steeper angles mean less layover and more shadow-free "
                    "ground."},
]


def _match(field: str, values: list[str], colors: list[str]) -> list:
    expr: list = ["match", ["get", field]]
    for v, c in zip(values, colors):
        expr += [v, c]
    return expr + ["#bdbdbd"]


def _step(field: str) -> list:
    return ["step", ["get", field], *INCIDENCE_BANDS]


def style_doc(cid: str, year: str, style_id: str) -> dict:
    if style_id == "imaging-mode":
        color = _match("instrument_mode", MODE_VALUES, mode_palette(year))
    elif style_id == "orbit-direction":
        color = _match("orbit_state", ORBIT_VALUES, ORBIT_PALETTE)
    else:
        color = _step("incidence_angle")
    src = f"pmtiles://{PUBLIC_BASE}/{cid}/footprints.pmtiles"
    st = next(s for s in STYLES if s["id"] == style_id)
    title = st["title"]
    return {
        "version": 8,
        "name": f"{title}, {year}",
        "metadata": {"description": st["description"]},
        "sources": {"collects": {"type": "vector", "url": src,
                                 "attribution": "Capella Space, CC BY 4.0"}},
        "layers": [
            {"id": "collect-fill", "type": "fill", "source": "collects",
             "source-layer": "collects",
             "paint": {"fill-color": color, "fill-opacity": 0.55}},
            {"id": "collect-outline", "type": "line", "source": "collects",
             "source-layer": "collects", "minzoom": 6,
             "paint": {"line-color": "#252525", "line-width": 0.6}},
            {"id": "collect-centre", "type": "circle", "source": "collects",
             "source-layer": "collect_centres", "maxzoom": 7,
             "paint": {"circle-color": color,
                       "circle-radius": ["interpolate", ["linear"], ["zoom"],
                                         0, 5, 7, 7],
                       "circle-stroke-color": "#252525",
                       "circle-stroke-width": 0.8}},
        ],
    }


def write_styles(directory: Path, cid: str, year: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for st in STYLES:
        doc = style_doc(cid, year, st["id"])
        (directory / f"{st['id']}.json").write_text(
            json.dumps(doc, indent=2) + "\n", encoding="utf-8")


# The item index columns, for the column table in the root AGENTS.md
# (tools/build.py fills its @COLUMNS@ placeholder). A field that upstream
# adds later is listed as not yet described, not dropped.
# Coded columns: the AGENTS.md column table lists the values that occur, with
# their item counts, computed at build time (tools/build.py value_note).
CODED_COLUMNS = {"capella:collection_type", "capella:product_category",
                 "capella:orbital_plane", "capella:image_formation_algorithm",
                 "sar:instrument_mode", "sar:product_type"}

COLUMN_NOTES = {
    "type": "Always `Feature`.",
    "stac_version": "STAC version of the item.",
    "stac_extensions": "Extension schema URIs the item declares.",
    "id": "Capella product id: `CAPELLA_<sat>_<mode>_<product>_<pol>_<start>_<end>`.",
    "geometry": "Footprint, WKB. Approximate for products in radar geometry.",
    "bbox": "Bounding box of the footprint.",
    "links": "Links, absolute in this index: self, root, collection, parent, upstream item (`derived_from`), license, TileDB (`alternate`).",
    "assets": "Struct of assets: `HH` or `VV` (the product file), `metadata`, `preview`, `thumbnail`. Fields differ by year; read with `union_by_name = true`.",
    "collection": "The collection id, `capella-sar-<year>`.",
    "datetime": "Acquisition time, UTC.",
    "start_datetime": "Start of the acquisition, UTC.",
    "end_datetime": "End of the acquisition, UTC.",
    "platform": "Satellite, such as `capella-14`.",
    "constellation": "Always `capella`.",
    "instruments": "Sensor list, as upstream writes it.",
    "sar:frequency_band": "Radar band: `X`.",
    "sar:center_frequency": "Centre frequency, GHz.",
    "sar:instrument_mode": "Imaging mode: `spotlight`, `sliding_spotlight` or `stripmap`.",
    "sar:polarizations": "Polarization list, `[HH]` or `[VV]`.",
    "sar:product_type": "Product: SLC, GEO, GEC, SICD, SIDD, CPHD or CSI.",
    "sar:pixel_spacing_range": "Pixel spacing in range, metres.",
    "sar:pixel_spacing_azimuth": "Pixel spacing in azimuth, metres.",
    "sar:looks_range": "Looks in range.",
    "sar:looks_azimuth": "Looks in azimuth.",
    "sar:looks_equivalent_number": "Equivalent number of looks.",
    "sar:resolution_range": "Slant-range resolution, metres.",
    "sar:resolution_azimuth": "Azimuth resolution, metres.",
    "sar:observation_direction": "Look direction: `left` or `right`.",
    "sat:orbit_state": "`ascending` or `descending`.",
    "sat:relative_orbit": "Relative orbit number, where upstream gives it.",
    "sat:absolute_orbit": "Absolute orbit number, where upstream gives it.",
    "view:incidence_angle": "Incidence angle at scene centre, degrees.",
    "view:azimuth": "Viewing azimuth, degrees.",
    "proj:code": "CRS of map-projected products (`EPSG:<n>`). Null for radar-geometry products and for a few GEO items.",
    "proj:centroid": "Scene centre, lon/lat.",
    "proj:transform": "Affine transform of map-projected products.",
    "proj:shape": "Raster rows and columns.",
    "processing:software": "Processor name and version, as a struct.",
    "locale:time": "Local time of the acquisition, upstream field.",
    "locale:datetime": "Local date and time with offset, upstream field.",
    "locale:timezone": "Time zone of the scene, upstream field.",
    "updated": "This mirror: the newest `LastModified` of the item's product files in Capella's bucket (UTC). It moves when Capella replaces a file in place.",
    "capella:collect_id": "Acquisition id (UUID). Join key: every product of one collect shares it. Count collects with `count(DISTINCT ...)`.",
    "capella:collection_type": "Tasking class. The values ending in `_legacy` occur only in the upstream STAC; Capella's product pages do not define them.",
    "capella:product_category": "Upstream product category; the upstream STAC does not define the values.",
    "capella:resolution_ground_range": "Ground-range resolution, metres.",
    "capella:squint_angle": "Squint angle, degrees.",
    "capella:look_angle": "Look angle, degrees.",
    "capella:layover_angle": "Layover angle, degrees.",
    "capella:orbital_plane": "Orbital plane of the satellite, an upstream field; the upstream STAC defines neither the values nor a unit.",
    "capella:image_length": "Scene length; upstream gives no unit (metres fits the stated stripmap lengths).",
    "capella:image_width": "Scene width; upstream gives no unit.",
    "capella:image_formation_algorithm": "Image formation algorithm: `pfa` is the polar format algorithm, `backprojection` is time-domain backprojection.",
    "capella:rgt_id": "Upstream field, undocumented in the STAC.",
    "capella:rgt_deviation": "Upstream field, undocumented in the STAC.",
    "capella:cphd_shape": "Three-part shape of a CPHD product (moved here from `proj:shape`).",
    "capella:use_cases": "This mirror: every upstream use-case view that lists the item.",
    "capella:insar_stack": "This mirror: the upstream InSAR site that lists the item.",
    "capella:capital": "This mirror: the upstream capital-view label that lists the item.",
    "capella:ieee_data_contest_2026": "This mirror: true when the upstream IEEE GRSS 2026 contest collection lists the item.",
}
TOP_COLUMNS = ["type", "stac_version", "stac_extensions", "id", "geometry",
               "bbox", "links", "assets", "collection"]
