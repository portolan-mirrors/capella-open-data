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


def claim_check(source: str, keys: dict[str, str], values: dict[str, str],
                expected: list[tuple]) -> str:
    """An HTML comment with a query that returns rows only when the table
    beside it is wrong (the catalog grader's claim-check convention).
    tests/test_queries.py runs it too and fails on any row.

    `keys` and `values` map an alias to a SQL expression. The query groups
    `source` by the keys and full-joins the expected rows (keys, then
    values, in order), so a missing, extra or different group is a row."""
    sel = ", ".join(f"{e} AS {a}" for a, e in [*keys.items(), *values.items()])

    def lit(v):
        if v is None:
            return "NULL"
        if isinstance(v, int):
            return str(v)
        # Upstream text must not close the comment or start a new line.
        if "--" in str(v) or "\n" in str(v) or "\r" in str(v):
            raise SystemExit(f"build failed: upstream value {v!r} cannot go in a claim check")
        return "'" + str(v).replace("'", "''") + "'"
    rows = ", ".join("(" + ", ".join(lit(v) for v in row) + ")" for row in expected)
    cols = ", ".join(f"e_{a}" for a in [*keys, *values])
    on = " AND ".join(f"t.{a} = e.e_{a}" for a in keys) or "true"
    diff = " OR ".join(f"t.{a} IS DISTINCT FROM e.e_{a}" for a in values)
    group = " GROUP BY ALL" if keys else ""
    return ("<!-- claim check: rows mean the table above is wrong\n"
            f"WITH t AS (SELECT {sel} FROM {source}{group})\n"
            f"SELECT * FROM t FULL OUTER JOIN (VALUES {rows}) AS e({cols})\n"
            f"ON {on} WHERE {diff};\n-->")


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


def collect_start(members: list[dict]) -> str:
    """The earliest start of the collect's products: start_datetime, or
    datetime where an item has none. tools/build.py titles and orders
    collects with this too."""
    return min(m["properties"].get("start_datetime") or m["properties"]["datetime"]
               for m in members)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def collect_readme(cid: str, collect: str, sub: dict, members: list[dict]) -> str:
    """A short README for one collect's subcatalog: what was acquired and
    which products exist, all from the items."""
    p = members[0]["properties"]
    rows = []
    for m in members:
        mp = m["properties"]
        data = next(a for a in m["assets"].values() if "source" in a.get("roles", []))
        rows.append([f"[`{m['id']}`](./{m['id']}/{m['id']}.json)", mp["sar:product_type"],
                     ",".join(mp["sar:polarizations"]),
                     f"{data.get('file:size', 0) / 1e6:,.1f} MB"])
    facts = [
        ["Start", collect_start(members)],
        ["Imaging mode", p["sar:instrument_mode"].replace("_", " ")],
        ["Collection type", md(p.get("capella:collection_type") or "not given")],
        ["Satellite", md(p["platform"])],
        ["Orbit", md(p.get("sat:orbit_state") or "not given")],
        ["Incidence angle", f"{p['view:incidence_angle']:.1f}°"
         if isinstance(p.get("view:incidence_angle"), (int, float)) else "not given"],
        ["Use cases", md(", ".join(p.get("capella:use_cases", [])) or "none")],
    ]
    for key, label in (("capella:capital", "Capital label"),
                       ("capella:insar_stack", "InSAR stack")):
        if p.get(key):
            facts.append([label, md(p[key])])
    return "\n".join([
        f"# {md(sub['title'])}", "",
        nav_line(f"{cid}/{collect}/catalog.json"), "",
        f"One Capella acquisition, `capella:collect_id` = `{collect}`, and "
        f"the {plural(len(members), 'product')} made from it. Part of the "
        f"[{cfg.collection_title(cid[-4:])}](../README.md) collection.", "",
        table(["Field", "Value"], facts), "",
        table(["Item", "Product", "Polarization", "Product file"], rows), "",
        "The product files stay in Capella's public bucket "
        f"([CC BY 4.0]({cfg.LICENSE_URL})). Credit them as \"{cfg.CREDIT}\" "
        f"and say what you changed ([Capella's terms]({cfg.LICENSING_PAGE})).", ""])


def collect_agents(cid: str, collect: str, members: list[dict]) -> str:
    return "\n".join([
        f"# AGENTS.md: collect {collect}", "",
        f"The {plural(len(members), 'item')} here "
        + ("is a product" if len(members) == 1 else "are products")
        + " of one acquisition. Query this collect through the collection's "
        "item index:", "",
        "```sql",
        "SELECT id, \"sar:product_type\", \"sar:polarizations\"",
        f"FROM read_parquet('{items_url(cid)}')",
        f"WHERE \"capella:collect_id\" = '{collect}';",
        "```", "",
        "Read the [collection agent guide](../AGENTS.md) and the [catalog "
        "agent guide](../../AGENTS.md) for the columns, quirks and recipes.", ""])


def has_tiledb(item: dict) -> bool:
    return any(link.get("type") == "application/vnd.tiledb" for link in item["links"])


# Names of the non-UTM codes that occur, from the EPSG registry.
CRS_NAMES = {
    "EPSG:6326": "the WGS 84 datum ensemble, not a usable raster CRS; read "
                 "the GeoTIFF's own CRS",
    "EPSG:4326": "geographic WGS 84, degrees",
    "EPSG:32661": "UPS North",
    "EPSG:32761": "UPS South",
}


def per_collect(items: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = collections.defaultdict(list)
    for i in items:
        out[i["properties"]["capella:collect_id"]].append(i)
    return out


def month_table(items: list[dict]) -> str:
    by = collections.defaultdict(lambda: [set(), 0])
    for i in items:
        m = i["properties"]["datetime"][:7]
        by[m][0].add(i["properties"]["capella:collect_id"])
        by[m][1] += 1
    return table(["Month", "Collects", "Items"],
                 [[m, len(c), n] for m, (c, n) in sorted(by.items())])


def month_rows(items: list[dict]) -> list[tuple]:
    by = collections.defaultdict(lambda: [set(), 0])
    for i in items:
        m = i["properties"]["datetime"][:7]
        by[m][0].add(i["properties"]["capella:collect_id"])
        by[m][1] += 1
    return [(m, len(c), n) for m, (c, n) in sorted(by.items())]


def by_key(items: list[dict], key: str) -> dict[str, set]:
    by = collections.defaultdict(set)
    for i in items:
        by[i["properties"][key]].add(i["properties"]["capella:collect_id"])
    return dict(sorted(by.items()))


def platform_table(items: list[dict]) -> str:
    by = collections.defaultdict(set)
    for i in items:
        by[i["properties"]["platform"]].add(i["properties"]["capella:collect_id"])
    rows = sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return table(["Satellite", "Collects"], [[md(p), len(c)] for p, c in rows])


def named_places(items: list[dict], key: str) -> list[tuple[str, int]]:
    by = collections.defaultdict(set)
    for i in items:
        v = i["properties"].get(key)
        if v:
            by[v].add(i["properties"]["capella:collect_id"])
    return sorted(((k, len(v)) for k, v in by.items()), key=lambda kv: (-kv[1], kv[0]))


def largest_scenes(items: list[dict], n: int = 5) -> str:
    geo = [i for i in items if i["properties"]["sar:product_type"] == "GEO"
           and i["properties"].get("capella:image_length")
           and i["properties"].get("capella:image_width")]
    geo.sort(key=lambda i: -(i["properties"]["capella:image_length"]
                             * i["properties"]["capella:image_width"]))
    rows = []
    for i in geo[:n]:
        p = i["properties"]
        rows.append([f"`{i['id']}`", md(p.get("capella:collection_type") or ""),
                     f"{p['capella:image_length'] / 1000:.1f} km",
                     f"{p['capella:image_width'] / 1000:.1f} km",
                     p["datetime"][:10]])
    return table(["Item", "Collection type", "Length", "Width", "Date"], rows)


def collection_readme(year: str, coll: dict, items: list[dict]) -> str:
    """The year's README: what this year holds. Shared text lives in the
    catalog README, so the six collection READMEs differ in substance."""
    cid = coll["id"]
    s = coll["extent"]["temporal"]["interval"][0]
    contest = per_collect([i for i in items
                           if i["properties"]["capella:ieee_data_contest_2026"]])
    stacks = named_places(items, "capella:insar_stack")
    capitals = named_places(items, "capella:capital")
    lines = [
        f"# {coll['title']}",
        "",
        nav_line(f"{cid}/collection.json"),
        "",
        coll["description"],
        "",
        f"The producer is [Capella Space](https://www.capellaspace.com/). The "
        f"data is licensed [CC BY 4.0]({cfg.LICENSE_URL}). The "
        "[catalog README](../README.md) explains the products, the asset "
        "layout, the license and the known limitations that apply to every "
        "year. The [agent guide](AGENTS.md) lists this year's quirks.",
        "",
        f"## {year} at a glance",
        "",
        f"The first collect starts at {s[0]} and the last ends at {s[1]}.",
        "",
        product_mode_table(items),
        claim_check(
            f"read_parquet('{items_url(cid)}')",
            {"product": '"sar:product_type"', "mode": '"sar:instrument_mode"'},
            {"items": "count(*)::INT"},
            [(p, m, n) for (p, m), n in sorted(collections.Counter(
                (i["properties"]["sar:product_type"],
                 i["properties"]["sar:instrument_mode"]) for i in items).items())]),
        claim_check(
            f"read_parquet('{items_url(cid)}')", {},
            {"items": "count(*)::INT", "collects": 'count(DISTINCT "capella:collect_id")::INT'},
            [(len(items), len(collects(items)))]),
        "",
        "Collects per month:",
        "",
        month_table(items),
        claim_check(f"read_parquet('{items_url(cid)}')",
                    {"month": "strftime(datetime AT TIME ZONE 'UTC', '%Y-%m')"},
                    {"collects": 'count(DISTINCT "capella:collect_id")::INT',
                     "items": "count(*)::INT"},
                    month_rows(items)),
        "",
        "Collects per satellite:",
        "",
        platform_table(items),
        claim_check(f"read_parquet('{items_url(cid)}')", {"platform": "platform"},
                    {"collects": 'count(DISTINCT "capella:collect_id")::INT'},
                    [(p, len(c)) for p, c in by_key(items, "platform").items()]),
        "",
        f"The five largest GEO scenes of {year} by ground area, from "
        "`capella:image_length` and `capella:image_width` (taken as metres: "
        "see [Known limitations](../README.md#known-limitations)).",
        "",
        largest_scenes(items),
        "",
        "Items per upstream use case (`capella:use_cases`; an item can have "
        "two):",
        "",
        use_case_table(items),
        claim_check(f"(SELECT unnest(\"capella:use_cases\") AS u FROM read_parquet('{items_url(cid)}'))",
                    {"use_case": "u"}, {"items": "count(*)::INT"},
                    sorted(collections.Counter(
                        u for i in items for u in i["properties"]["capella:use_cases"]).items())),
        "",
    ]
    if stacks:
        lines += [f"## InSAR stacks in {year}", "",
                  "Repeat collects over one site, from the upstream InSAR use "
                  "case (`capella:insar_stack`):", "",
                  table(["Stack", "Collects"], [[md(k), n] for k, n in stacks]),
                  claim_check(f"read_parquet('{items_url(cid)}') WHERE \"capella:insar_stack\" IS NOT NULL",
                              {"stack": '"capella:insar_stack"'},
                              {"collects": 'count(DISTINCT "capella:collect_id")::INT'}, stacks),
                  ""]
    if contest:
        lines += ["## IEEE GRSS 2026 data contest", "",
                  f"{len(contest):,} collects of {year} are in the "
                  "[upstream contest collection](" + CONTEST_PAGE + ") "
                  "(`capella:ieee_data_contest_2026`; the [root README]"
                  "(../README.md#how-the-upstream-views-were-merged) says "
                  "who runs the contest).", ""]
    if capitals:
        top = capitals[:10]
        lines += [f"## The upstream capital view in {year}", "",
                  f"Upstream's capital view labels {len(capitals):,} places this "
                  "year (`capella:capital`). The labels are upstream's, and "
                  "this mirror does not check them against a list of "
                  "capitals. One label can cover two places of the same name; "
                  "tell those apart by footprint. The most collected labels:", "",
                  table(["Label", "Collects"], [[md(k), n] for k, n in top]),
                  claim_check(f"read_parquet('{items_url(cid)}') WHERE \"capella:capital\" IS NOT NULL",
                              {"label": '"capella:capital"'},
                              {"collects": 'count(DISTINCT "capella:collect_id")::INT'}, capitals),
                  "",
                  "Every label, with its collects:", "",
                  "```sql",
                  "SELECT \"capella:capital\" AS label,",
                  "       count(DISTINCT \"capella:collect_id\") AS collects",
                  f"FROM read_parquet('{items_url(cid)}')",
                  "WHERE \"capella:capital\" IS NOT NULL",
                  "GROUP BY label ORDER BY collects DESC, label;",
                  "```", ""]
    lines += [
        "## Quickstart",
        "",
        f"Collects per month of {year}, from the item index:",
        "",
        "```sql",
        "SELECT strftime(datetime AT TIME ZONE 'UTC', '%Y-%m') AS month,",
        "       count(DISTINCT \"capella:collect_id\") AS collects",
        f"FROM read_parquet('{items_url(cid)}')",
        "GROUP BY month ORDER BY month;",
        "```",
        "",
        "## Provenance",
        "",
        f"Built from the [upstream static STAC]({cfg.UPSTREAM_STAC_ROOT}) at "
        f"{coll['updated']} by the scripts in the [source repository]("
        + cfg.REPO_URL + ").",
        "",
    ]
    return "\n".join(lines)


def collection_agents(year: str, coll: dict, items: list[dict],
                      siblings: list[str]) -> str:
    """The year's agent guide: only what differs in this year. The shared
    rules and recipes are in the catalog agent guide."""
    cid = coll["id"]
    url = items_url(cid)
    geo = [i for i in items if i["properties"]["sar:product_type"] in ("GEO", "GEC")]
    codes = collections.Counter(i["properties"].get("proj:code") for i in geo)
    no_code = sorted(i["id"] for i in geo if not i["properties"].get("proj:code"))
    codes.pop(None, None)

    def is_utm(c: str) -> bool:
        return c.startswith(("EPSG:326", "EPSG:327")) and c not in ("EPSG:32661", "EPSG:32761")
    utm = sum(n for c, n in codes.items() if is_utm(c))
    odd = sorted(i["id"] for i in geo
                 if i["properties"].get("proj:code") and not is_utm(i["properties"]["proj:code"]))
    vv = sum(1 for i in items if "VV" in i["assets"])
    tiledb = sum(1 for i in items if has_tiledb(i))
    cphd3 = sorted(i["id"] for i in items if "capella:cphd_shape" in i["properties"])
    csi = sorted(i["id"] for i in items if i["properties"]["sar:product_type"] == "CSI")
    biggest = max(per_collect(items).items(), key=lambda kv: (len(kv[1]), kv[0]))
    lines = [
        f"# AGENTS.md: {coll['title']}",
        "",
        f"Index: `{url}`. Read the [catalog agent guide](../AGENTS.md) "
        "first: it has the column names, the join keys and the recipes. This "
        f"file lists what is particular to {year}.",
        "",
        "Related collections: the other years, "
        + ", ".join(f"[{y}](../{cfg.collection_id(y)}/AGENTS.md)"
                    for y in siblings if y != year)
        + ". They share the schema, and `capella:collect_id` never spans two "
        "years. Each item links its upstream copy with `rel: derived_from`.",
        "",
        f"## Coordinate systems in {year}",
        "",
        f"- {len(geo):,} GEO and GEC items. {utm:,} use one of "
        f"{plural(sum(1 for c in codes if is_utm(c)), 'WGS 84 UTM zone')}. "
        "List the codes with their counts:",
        "",
        "  ```sql",
        "  SELECT \"proj:code\", count(*) AS items",
        f"  FROM read_parquet('{url}')",
        "  WHERE \"sar:product_type\" IN ('GEO', 'GEC')",
        "  GROUP BY ALL ORDER BY items DESC;",
        "  ```",
        "",
    ]
    other = [(c, n) for c, n in codes.most_common() if not is_utm(c)]
    if other:
        lines.append("- Not UTM: " + ", ".join(
            f"`{c}` ({n}{', ' + CRS_NAMES[c] if c in CRS_NAMES else ''})" for c, n in other)
            + ". Items: " + ", ".join(f"`{x}`" for x in odd) + ".")
    if no_code:
        lines.append("- No `proj:code`; read the CRS from the GeoTIFF: "
                     + ", ".join(f"`{x}`" for x in no_code) + ".")
    lines += ["", f"## Assets in {year}", ""]
    if vv:
        lines.append(f"- {vv:,} items are VV, so their data asset is `VV`. Use "
                     "`coalesce(assets.\"HH\".href, assets.\"VV\".href)`.")
    else:
        lines.append("- Every item is HH. This index has no `assets.\"VV\"` "
                     "field, so a query that names it fails here. Use "
                     "`union_by_name = true` when you read it with other years.")
    if tiledb:
        lines.append(f"- {tiledb:,} items link a TileDB array (`rel: alternate`, "
                     "type `application/vnd.tiledb`).")
    else:
        lines.append("- No item links a TileDB array.")
    if cphd3:
        lines.append("- These CPHD items give a three-part shape, kept as "
                     "`capella:cphd_shape` instead of `proj:shape`: "
                     + ", ".join(f"`{x}`" for x in cphd3) + ".")
    if csi:
        lines.append("- Colorized subaperture (CSI) items: "
                     + ", ".join(f"`{x}`" for x in csi) + ".")
    lines += [
        "",
        "## Recipe",
        "",
        f"One of the collects with the most products in {year}, product by "
        "product:",
        "",
        "```sql",
        "SELECT id, \"sar:product_type\", \"sar:polarizations\"",
        f"FROM read_parquet('{url}')",
        f"WHERE \"capella:collect_id\" = '{biggest[0]}'",
        "ORDER BY \"sar:product_type\";",
        "```",
        "",
    ]
    return "\n".join(lines)


def mode_rows(items: list[dict]) -> list[tuple]:
    by = collections.defaultdict(lambda: [set(), 0])
    for i in items:
        p = i["properties"]
        by[p["sar:instrument_mode"]][0].add(p["capella:collect_id"])
        by[p["sar:instrument_mode"]][1] += 1
    return [(m, len(c), n) for m, (c, n) in by.items()]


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
    # The use-case view's links, after merging duplicate titles ("Disaster
    # Reponse" into "Disaster Response"): what the index can show.
    memberships = sum(len(i["properties"]["capella:use_cases"])
                      for its in by_year.values() for i in its)

    def links_cell(k, v):
        raw = v.get("item links", "n/a")
        if "use-case" in k and raw != memberships:
            return f"{raw} ({memberships} after merging duplicate titles)"
        return raw
    views = table(["Upstream view", "Item links", "Unique ids"], [
        [k, links_cell(k, v), v["unique ids"]]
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
        claim_check(
            "read_parquet([" + ", ".join(f"'{items_url(cfg.collection_id(y))}'"
                                         for y in years) + "], union_by_name = true)",
            {"mode": '"sar:instrument_mode"'},
            {"collects": 'count(DISTINCT "capella:collect_id")::INT',
             "items": "count(*)::INT"},
            sorted(mode_rows(all_items))),
        "",
        "Read the [catalog agent guide](AGENTS.md) before you write your own "
        "queries.",
        "",
        "## What the data shows",
        "",
        "Capella's satellites carry an X-band synthetic aperture radar. Radar "
        "sees through cloud and at night. The archive targets cities, ports, "
        "mines, volcanoes and disaster sites, not wall-to-wall coverage, so "
        "the footprints are small and scattered. One collect yields several "
        "products:",
        "",
        table(["Product", "What it is", "Map-projected"], [
            [f"`{p}`", PRODUCT_LABEL[p], "yes"
             if p in ("GEO", "GEC", "CSI") else "no"] for p in PRODUCT_ORDER]),
        "",
        "For a map-projected product, take the CRS from `proj:code` when it "
        "is a projected code. For `EPSG:6326` (a datum code) or no code, read "
        "the file's own CRS.",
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
        "## Assets",
        "",
        table(["Asset", "Where", "What"], [
            ["`HH` or `VV`", "Capella bucket", "The product file, keyed by "
             "polarization. Roles `data` and `source`. `file:checksum` is the "
             "sha2-256 multihash, computed by streaming the file once."],
            ["`metadata`", "Capella bucket", "Capella's extended metadata JSON "
             "(SLC, GEO, GEC and CSI items)."],
            ["`preview`", "Capella bucket", "A reduced-resolution amplitude "
             "COG. The products of one collect usually link the same file."],
            ["`thumbnail`", "Capella bucket", "A PNG quicklook."],
            ["TileDB link", "Capella bucket", "A TileDB array of the product, on "
             "some SLC, GEO and GEC items."],
            ["`items.parquet`", "this mirror", "Per collection: stac-geoparquet "
             "index, one row per item."],
            ["`footprints.pmtiles`", "this mirror", "Per collection: one "
             "footprint polygon and one centre point per collect, for the "
             "three map styles (imaging mode, orbit direction, incidence "
             "angle)."],
        ]),
        "",
        "## Known limitations",
        "",
        "- The GEO and GEC GeoTIFFs are tiled, compressed, and have internal "
        "overviews. `rio cogeo validate` still rejects them, because the "
        "overview blocks are not stored smallest first ([sample check]("
        + cfg.REPO_URL + "/blob/main/docs/cog-sample.md)). A strict COG "
        "reader can refuse them. They are linked as upstream source files.",
        "- SLC, SICD, SIDD and CPHD items have no `proj:code`. Their item "
        "geometry is an approximate ground footprint.",
        "- The bucket serves CORS to any origin, but beyond the safelisted "
        "headers it exposes only `ETag` and `x-amz-meta-custom-header`. A browser script cannot read "
        "`Content-Range`, which some range readers use to learn a file's size.",
        "- `file:checksum` on a product file is the digest the mirror "
        "computed when it last saw the file. Capella can replace a file in "
        "place; the next daily sync hashes it again.",
        "- `capella:image_length` and `capella:image_width` have no unit "
        "upstream. Metres fit the 20, 50 and 100 km stripmap lengths on the "
        "[collection types page](" + CAPELLA_TYPES_DOC + "), so the year "
        "READMEs read them as metres.",
        "- The archive is not a time series of fixed sites. The InSAR and "
        "contest stacks are the repeat coverage that upstream labels. To "
        "look for more, compare the footprints of different "
        "`capella:collect_id` values. The products of one collect can have "
        "different footprints, so take one product per collect first, as "
        "`footprints.pmtiles` does (GEO when there is one).",
        "",
        "## How the upstream views were merged",
        "",
        "The upstream STAC offers the same items in six views. Only the date "
        "view holds item files. The others link into it. The build reads the "
        "date view and checks it against the other views. It fails when the "
        "sets differ. Counts from this build:",
        "",
        views,
        claim_check(
            "(SELECT view, CASE WHEN view LIKE '%capital%' THEN cap WHEN view LIKE "
            "'%contest%' THEN con WHEN view LIKE '%use-case%' THEN uc ELSE n END AS ids, "
            "CASE WHEN view LIKE '%use-case%' THEN ucl WHEN view LIKE '%capital%' OR "
            "view LIKE '%contest%' THEN NULL ELSE rows END AS links FROM (SELECT "
            "count(*) AS rows, "
            "count(DISTINCT id) AS n, "
            "count(DISTINCT id) FILTER (WHERE \"capella:capital\" IS NOT NULL) AS cap, "
            "count(DISTINCT id) FILTER (WHERE \"capella:ieee_data_contest_2026\") AS con, "
            "count(DISTINCT id) FILTER (WHERE len(\"capella:use_cases\") > 0) AS uc, "
            "sum(len(\"capella:use_cases\")) AS ucl "
            "FROM read_parquet([" + ", ".join(f"'{items_url(cfg.collection_id(y))}'" for y in years)
            + "], union_by_name = true)) CROSS JOIN (VALUES "
            + ", ".join(f"('{k}')" for k, v in counts.items() if isinstance(v, dict))
            + ") AS v(view))",
            {"view": "view"}, {"ids": "any_value(ids)::INT", "links": "any_value(links)::INT"},
            [(k, v["unique ids"], memberships if "use-case" in k else v.get("item links"))
             for k, v in counts.items() if isinstance(v, dict)]),
        "",
        "The contest view is the [upstream contest collection](" + CONTEST_PAGE
        + "). The IEEE GRSS Image Analysis and Data Fusion technical committee "
        "organizes the contest with Capella Space. "
        "The use-case view links more items than it holds, because "
        "an item can sit in more than one use case. The capital and contest "
        "views cover a subset.",
        "",
        f"{counts['tiledb arrays linked']:,} of the "
        f"{counts['tiledb arrays']:,} TileDB arrays in the bucket match an item"
        f" and appear as its TileDB link (`rel: alternate`). The other "
        f"{counts['tiledb arrays with no item']:,} have no STAC item upstream, "
        "so this catalog does not list them.",
        "",
        "## License",
        "",
        "[CC BY 4.0](" + cfg.LICENSE_URL + "), per the [AWS registry entry]("
        + cfg.AWS_REGISTRY_PAGE + ") and [Capella's licensing terms]("
        + cfg.LICENSING_PAGE + "). Those terms ask you to credit \""
        + cfg.CREDIT + "\" and to say if you made changes. The upstream "
        "collections say `proprietary` in their `license` field. Every "
        "collection here says `CC-BY-4.0`.",
        "",
        "## How this mirror stays current",
        "",
        "A scheduled job checks Capella's bucket every day. When its listing "
        "changed, the job rebuilds the catalog and republishes only the years "
        "that changed. Each collection's `updated` is the time of the sync "
        "that last changed its items. `capella:source_updated` is the newest "
        "`LastModified` of its product files in Capella's bucket, and each "
        "item's `updated` is the newest `LastModified` of its own files. "
        "When the items change, the outgoing index stays published under "
        "`versions/` and is listed as a `version-<date>` asset with the role "
        "`archive`. A product file replaced with different bytes changes its "
        "item's `file:checksum`, so it counts as an item change and the "
        "outgoing index is archived. When Capella re-uploads product files "
        "with the same bytes, so that nothing in the items but `updated` "
        "changes, the year is republished with the new "
        "`capella:source_updated` and item `updated` values, and the "
        "replaced index, which differs only in `updated`, is not archived. The thumbnails are rendered by a "
        "maintainer and can lag a sync by a few collects. The [source "
        "repository](" + cfg.REPO_URL + ") explains the job.",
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
