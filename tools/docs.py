"""Generate the published README.md files and the collection AGENTS.md files.

Every number in these documents is computed from the items at build time, so
a rebuild after an upstream change rewrites them. Prose that is not computed
is quoted or cited from Capella Space's own pages.
"""
from __future__ import annotations

import collections

import site_config as cfg

MODE_LABEL = {"spotlight": "Spotlight", "sliding_spotlight": "Sliding spotlight",
              "stripmap": "Stripmap"}
PRODUCT_ORDER = ["SLC", "GEO", "GEC", "SICD", "SIDD", "CPHD", "CSI"]
PRODUCT_LABEL = {
    "SLC": "Single Look Complex, slant range (GeoTIFF)",
    "GEO": "Geocoded Terrain Corrected amplitude (GeoTIFF)",
    "GEC": "Geocoded Ellipsoid Corrected amplitude (GeoTIFF)",
    "SICD": "Sensor Independent Complex Data (NITF)",
    "SIDD": "Sensor Independent Derived Data (NITF)",
    "CPHD": "Compensated Phase History Data",
    "CSI": "Colorized Subaperture Image (GeoTIFF)",
}
CAPELLA_PRODUCTS_DOC = "https://support.capellaspace.com/sar-imagery-products-guide"
CAPELLA_MODES_DOC = "https://support.capellaspace.com/what-are-capellas-collect-modes"
CAPELLA_TYPES_DOC = ("https://support.capellaspace.com/"
                     "what-are-capellas-collection-types")
CONTEST_PAGE = (cfg.UPSTREAM_STAC_BASE
                + "capella-open-data-ieee-data-contest/collection.json")


def nav_line(rel_json: str) -> str:
    return (f"[Open in data browser]({cfg.browser_url(rel_json)}) · "
            f"[Source repository]({cfg.REPO_URL}) · "
            f"[Report a problem]({cfg.REPO_URL}/issues) · "
            f"[Hosting repository]({cfg.SOURCE_COOP_PAGE})")


COMPLEX = ("SLC", "SICD", "CPHD")
DETECTED = ("GEO", "GEC", "SIDD", "CSI")


def md(text: str) -> str:
    """Upstream text made inert in Markdown: one line, no markup, no fences.

    Use-case titles, stack names and capital names come from the upstream
    STAC. Escaping them keeps an upstream edit from adding a link, a table
    cell or a code block (and so a query that tests/test_queries.py would
    run) to the published docs.
    """
    text = " ".join(str(text).split())
    for ch in "\\`*_[]|<>#":
        text = text.replace(ch, "\\" + ch)
    return text


def items_url(cid: str) -> str:
    return f"{cfg.PUBLIC_BASE}/{cid}/items.parquet"


def collects(items: list[dict]) -> set[str]:
    return {i["properties"]["capella:collect_id"] for i in items}


def table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def product_mode_table(items: list[dict]) -> str:
    c = collections.Counter((i["properties"]["sar:product_type"],
                             i["properties"]["sar:instrument_mode"])
                            for i in items)
    modes = [m for m in MODE_LABEL if any(k[1] == m for k in c)]
    rows = []
    for p in PRODUCT_ORDER:
        if any(k[0] == p for k in c):
            rows.append([f"`{p}`"] + [c.get((p, m), 0) for m in modes]
                        + [sum(c.get((p, m), 0) for m in modes)])
    rows.append(["**Collects**"] + [len({i["properties"]["capella:collect_id"]
                                         for i in items
                                         if i["properties"]["sar:instrument_mode"] == m})
                                    for m in modes] + [len(collects(items))])
    return table(["Product"] + [MODE_LABEL[m] for m in modes] + ["Items"], rows)


def use_case_table(items: list[dict]) -> str:
    c = collections.Counter()
    for i in items:
        for u in i["properties"]["capella:use_cases"]:
            c[u] += 1
    return table(["Use case (upstream view)", "Items"],
                 [[md(u), n] for u, n in sorted(c.items(), key=lambda x: -x[1])])


def collection_description(year: str, items: list[dict], meta: dict) -> str:
    n_col = len(collects(items))
    contest = sum(1 for i in items if i["properties"]["capella:ieee_data_contest_2026"])
    present = {i["properties"]["sar:product_type"] for i in items}
    cplx = [p for p in COMPLEX if p in present]
    det = [p for p in DETECTED if p in present]
    kinds = []
    if cplx:
        kinds.append("complex " + " or ".join(cplx))
    if det:
        kinds.append("detected " + " or ".join(det))
    text = (
        f"{len(items):,} SAR products from {n_col:,} collects that the "
        f"[Capella Space](https://www.capellaspace.com/) X-band constellation "
        f"acquired in {year}, from the "
        f"[Capella Space Open Data]({cfg.AWS_REGISTRY_PAGE}) archive. Each item "
        f"is one product of one collect: {', or '.join(kinds)}. The files stay in "
        "Capella's public AWS bucket, and this catalog links to them in place. ")
    if contest:
        text += (f"{contest:,} of the items belong to the IEEE GRSS 2026 data "
                 "contest stacks. ")
    text += "Read the [agent guide](AGENTS.md) before you query the item index."
    return text


def collection_readme(year: str, coll: dict, items: list[dict]) -> str:
    cid = coll["id"]
    s = coll["extent"]["temporal"]["interval"][0]
    contest = [i for i in items if i["properties"]["capella:ieee_data_contest_2026"]]
    stacks = sorted({i["properties"]["capella:insar_stack"] for i in items
                     if "capella:insar_stack" in i["properties"]})
    capitals = sorted({i["properties"]["capella:capital"] for i in items
                       if "capella:capital" in i["properties"]})
    tiledb = sum(1 for i in items if "tiledb" in i["assets"])
    platforms = sorted({i["properties"]["platform"] for i in items})
    lines = [
        f"# {coll['title']}",
        "",
        nav_line(f"{cid}/collection.json"),
        "",
        coll["description"],
        "",
        "## What the data shows",
        "",
        "Capella's satellites carry an X-band synthetic aperture radar. Radar "
        "sees through cloud and at night, so each collect images its target "
        "whatever the weather. The archive targets cities, ports, mines, "
        "volcanoes and disaster sites rather than wall-to-wall coverage, so "
        "the footprints are small and scattered.",
        "",
        f"The first collect of {year} starts at {s[0]} and the last ends at "
        f"{s[1]}. {len(platforms)} satellites contributed: "
        f"{', '.join(md(p) for p in platforms)}.",
        "",
        "Products per imaging mode. One collect yields several products, so "
        "the item count is larger than the collect count.",
        "",
        product_mode_table(items),
        "",
        "The [SAR Imagery Products Guide](" + CAPELLA_PRODUCTS_DOC + ") "
        "defines each product type. Capella's [collect modes page]("
        + CAPELLA_MODES_DOC + ") explains the modes: in spotlight the beam "
        "\"is focused on a point on the Earth for an extended period\", "
        "sliding spotlight \"increases the image length of high-resolution "
        "spotlight acquisitions\", and stripmap gives \"a SAR image longer "
        "than both spotlight and sliding spotlight\". The finer tasking "
        "class, such as `spotlight_ultra` or `stripmap_20`, is in "
        "`capella:collection_type`. The [collection types page]("
        + CAPELLA_TYPES_DOC + ") describes them.",
        "",
        "Upstream sorts each item into one or more use cases. This mirror "
        "keeps them in the `capella:use_cases` property:",
        "",
        use_case_table(items),
        "",
    ]
    if stacks:
        lines += [f"InSAR stacks with items in {year}, from the upstream "
                  "InSAR use case (`capella:insar_stack`): "
                  + ", ".join(md(x) for x in stacks) + ".", ""]
    if contest:
        lines += [f"{len(contest):,} items belong to the IEEE GRSS 2026 Data "
                  "Analysis Contest stacks (`capella:ieee_data_contest_2026`). "
                  "The [upstream contest collection](" + CONTEST_PAGE + ") "
                  "describes the contest, which the IEEE GRSS Image Analysis "
                  "and Data Fusion technical committee organizes with "
                  "Capella Space.", ""]
    if capitals:
        lines += [f"{len(capitals)} national capitals have items in {year} "
                  "(`capella:capital`).", ""]
    lines += [
        "## Files",
        "",
        table(["Asset", "Where", "What"], [
            ["`HH` or `VV`", "Capella bucket", "The product file. Type and "
             "format depend on `sar:product_type`."],
            ["`metadata`", "Capella bucket", "Capella's extended metadata JSON "
             "(not for SICD, SIDD and CPHD, which carry it in the file)."],
            ["`preview`", "Capella bucket", "A reduced-resolution amplitude "
             "COG. The products of one collect usually link the same file; "
             "the asset description says how many."],
            ["`thumbnail`", "Capella bucket", "A PNG quicklook."],
            ["`tiledb`", "Capella bucket", f"A TileDB array of the product. "
             f"{tiledb:,} items in {year} have one."],
            ["`items.parquet`", "this mirror", "stac-geoparquet index, one row "
             "per item."],
            ["`footprints.pmtiles`", "this mirror", "One footprint polygon and "
             "one centre point per collect, for the map styles."],
        ]),
        "",
        "## Quickstart",
        "",
        "Count collects per imaging mode with DuckDB:",
        "",
        "```sql",
        "SELECT \"sar:instrument_mode\" AS mode,",
        "       count(DISTINCT \"capella:collect_id\") AS collects,",
        "       count(*) AS items",
        f"FROM read_parquet('{items_url(cid)}')",
        "GROUP BY mode ORDER BY collects DESC;",
        "```",
        "",
        "The [agent guide](AGENTS.md) has more recipes, the join keys, and "
        "the quirks.",
        "",
        "## License",
        "",
        "[CC BY 4.0](" + cfg.LICENSE_URL + "), as the [AWS registry entry]("
        + cfg.AWS_REGISTRY_PAGE + ") states. Credit Capella Space. The "
        "upstream STAC says `proprietary` in its `license` field and links "
        "CC BY 4.0. This mirror sets `CC-BY-4.0`.",
        "",
        "## Provenance",
        "",
        f"Built from the [upstream static STAC]({cfg.UPSTREAM_STAC_ROOT}) at "
        f"{coll['updated']}. The build keeps the date view, the only view "
        "that holds item files, and checks its ids against the other five "
        "views. It adds the SAR and file extensions, `file:size` from the "
        "bucket listing, the TileDB assets, and the view memberships. Asset "
        "hrefs point at the Capella bucket. See the [source repository]("
        + cfg.REPO_URL + ") for the build.",
        "",
        "## Known limitations",
        "",
        "- The GeoTIFFs are tiled, compressed, and have internal overviews, "
        "with all image headers at the start of the file. `rio cogeo "
        "validate` still rejects them, because the overview blocks are not "
        "stored smallest first. Range reads work. A strict COG reader can "
        "refuse them.",
        "- The SLC, SICD, SIDD and CPHD items have no `proj:code`. Their "
        "item geometry is an approximate ground footprint. Read the "
        "product's own metadata for its geometry.",
        "- The bucket serves CORS to any origin, but it does not expose "
        "`Content-Range` or `Content-Length` to browser scripts.",
        "",
    ]
    return "\n".join(lines)


def collection_agents(year: str, coll: dict, items: list[dict]) -> str:
    cid = coll["id"]
    url = items_url(cid)
    geo = [i for i in items if i["properties"]["sar:product_type"] in ("GEO", "GEC")]
    codes = collections.Counter(i["properties"].get("proj:code") for i in geo)
    no_code = codes.pop(None, 0)
    utm = sum(n for c, n in codes.items()
              if c.startswith(("EPSG:326", "EPSG:327")) and c not in ("EPSG:32661", "EPSG:32761"))
    other = {c: n for c, n in codes.items()
             if not (c.startswith(("EPSG:326", "EPSG:327"))
                     and c not in ("EPSG:32661", "EPSG:32761"))}
    top = ", ".join(f"`{c}` ({n})" for c, n in codes.most_common(3))
    crs_note = (f"- {len(geo):,} GEO and GEC items in {year}. {utm:,} are in a "
                f"WGS 84 UTM zone (`EPSG:326xx` or `EPSG:327xx`). The most "
                f"common codes are {top}.")
    if other:
        crs_note += " Other codes: " + ", ".join(
            f"`{c}` ({n})" for c, n in sorted(other.items())) + "."
    if no_code:
        crs_note += (f" {no_code} have no `proj:code`; read the CRS from the "
                     "GeoTIFF itself.")
    crs_note += " A query across scenes must not assume one CRS."
    has_vv = any("VV" in i["assets"] for i in items)
    if has_vv:
        href = 'coalesce(assets."HH".href, assets."VV".href)'
        size = 'coalesce(assets."HH"."file:size", assets."VV"."file:size")'
    else:
        href = 'assets."HH".href'
        size = 'assets."HH"."file:size"'
    sample = next(i for i in items if i["properties"]["sar:product_type"] == "GEO")
    lines = [
        f"# AGENTS.md: {coll['title']}",
        "",
        f"The item index is `{url}`. It has one row per item, in "
        "stac-geoparquet layout. Item properties are top-level columns with "
        "their STAC names, so quote them: `\"sar:instrument_mode\"`. Assets are "
        "a struct column: `assets.\"HH\".href`. The shared rules for all years "
        "are in the [catalog agent guide](../AGENTS.md).",
        "",
        "## Recipes for this year",
        "",
        "Collects per imaging mode (the issue's done-when query, for one "
        "year):",
        "",
        "```sql",
        "SELECT \"sar:instrument_mode\" AS mode,",
        "       count(DISTINCT \"capella:collect_id\") AS collects",
        f"FROM read_parquet('{url}')",
        "GROUP BY mode ORDER BY mode;",
        "```",
        "",
        "All products of one collect. A collect id joins the items made from "
        "one acquisition:",
        "",
        "```sql",
        "SELECT id, \"sar:product_type\", \"sar:polarizations\"",
        f"FROM read_parquet('{url}')",
        "WHERE \"capella:collect_id\" = (",
        f"  SELECT \"capella:collect_id\" FROM read_parquet('{url}')",
        f"  WHERE id = '{sample['id']}')",
        "ORDER BY \"sar:product_type\";",
        "```",
        "",
        "The five largest GEO GeoTIFFs, with their CRS:",
        "",
        "```sql",
        f"SELECT id, \"proj:code\", {href} AS href,",
        f"       {size} AS bytes",
        f"FROM read_parquet('{url}')",
        "WHERE \"sar:product_type\" = 'GEO'",
        "ORDER BY bytes DESC LIMIT 5;",
        "```",
        "",
        "## This year's data",
        "",
        crs_note,
    ]
    n_vv = sum(1 for i in items if "VV" in i["assets"])
    if n_vv:
        lines.append(f"- {n_vv:,} items of {year} are VV. They have a `VV` "
                     "asset and no `HH` asset. Select "
                     "`coalesce(assets.\"HH\".href, assets.\"VV\".href)` "
                     "for both.")
    else:
        lines.append(f"- Every item of {year} is HH, so the index has no "
                     "`assets.\"VV\"` field. A query that names it fails here.")
    if any("tiledb" in i["assets"] for i in items):
        lines.append("- The `tiledb` asset href is a directory prefix, not a "
                     "file. Open it with TileDB through its `s3://` URI, "
                     "which the asset description gives.")
    lines += [
        "",
    ]
    return "\n".join(lines)


def mode_result(items: list[dict]) -> str:
    by = collections.defaultdict(lambda: [set(), 0])
    for i in items:
        p = i["properties"]
        by[p["sar:instrument_mode"]][0].add(p["capella:collect_id"])
        by[p["sar:instrument_mode"]][1] += 1
    rows = sorted(([m, len(c), n] for m, (c, n) in by.items()),
                  key=lambda r: -r[1])
    return table(["mode", "collects", "items"],
                 [[r[0], f"{r[1]:,}", f"{r[2]:,}"] for r in rows])


def root_readme(root: dict, by_year: dict, counts: dict) -> str:
    years = sorted(by_year)
    all_items = [i for y in years for i in by_year[y]]
    rows = []
    for y in years:
        cid = cfg.collection_id(y)
        rows.append([f"[{cfg.collection_title(y)}]("
                     f"{cfg.browser_url(cid + '/collection.json')})",
                     f"{len(by_year[y]):,}", f"{len(collects(by_year[y])):,}",
                     f"[README]({cid}/README.md) · [AGENTS.md]({cid}/AGENTS.md)"])
    urls = ",\n  ".join(f"'{items_url(cfg.collection_id(y))}'" for y in years)
    views = table(["Upstream view", "Item links", "Unique ids"], [
        [k, v.get("item links", "n/a"), v["unique ids"]]
        for k, v in counts.items() if isinstance(v, dict)])
    lines = [
        f"# {root['title']}",
        "",
        nav_line("catalog.json"),
        "",
        root["description"],
        "",
        "## Collections",
        "",
        "One collection per acquisition year. Each collection lists every "
        "product of that year's collects once.",
        "",
        table(["Collection", "Items", "Collects", "Docs"], rows),
        "",
        f"In all: {len(all_items):,} items from "
        f"{len(collects(all_items)):,} collects.",
        "",
        "## Collects by imaging mode",
        "",
        f"This query reads the {len(years)} item indexes at once:",
        "",
        "```sql",
        "SELECT \"sar:instrument_mode\" AS mode,",
        "       count(DISTINCT \"capella:collect_id\") AS collects,",
        "       count(*) AS items",
        f"FROM read_parquet([\n  {urls}\n], union_by_name = true)",
        "GROUP BY mode ORDER BY collects DESC;",
        "```",
        "",
        "The result for this build, computed from the same items:",
        "",
        mode_result(all_items),
        "",
        "Read the [catalog agent guide](AGENTS.md) before you write your own "
        "queries.",
        "",
        "## How the upstream views were merged",
        "",
        "The upstream STAC offers the same items in six views. Only the date "
        "view holds item files. The others link into it. The build reads the "
        "date view and checks it against the other views. It fails when the "
        "sets differ. Counts from this build:",
        "",
        views,
        "",
        "The use-case view links more items than it holds, because "
        "an item can sit in more than one use case. The capital and contest "
        "views cover a subset.",
        "",
        f"{counts['tiledb arrays linked']:,} of the "
        f"{counts['tiledb arrays']:,} TileDB arrays in the bucket match an item"
        f" and appear as its `tiledb` asset. The other "
        f"{counts['tiledb arrays with no item']:,} have no STAC item upstream, "
        "so this catalog does not list them.",
        "",
        "## License",
        "",
        "[CC BY 4.0](" + cfg.LICENSE_URL + "), per the [AWS registry entry]("
        + cfg.AWS_REGISTRY_PAGE + "). Credit Capella Space. The upstream "
        "collections say `proprietary` in their `license` field. Every "
        "collection here says `CC-BY-4.0`.",
        "",
        "## Provenance and contact",
        "",
        f"Mirrored from the [Capella Space Open Data STAC]({cfg.UPSTREAM_STAC_ROOT})"
        f" at {counts['fetched_at']}. The imagery stays in Capella's bucket. "
        "This mirror hosts the STAC metadata, the item indexes, the footprint "
        "tiles and the docs. The metadata is built by the scripts in the "
        f"[source repository]({cfg.REPO_URL}). Contact: "
        f"[{cfg.CONTACT_EMAIL}](mailto:{cfg.CONTACT_EMAIL}).",
        "",
    ]
    return "\n".join(lines)
