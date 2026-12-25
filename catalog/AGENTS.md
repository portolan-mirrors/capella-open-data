# AGENTS.md: Capella Space Open Data (X-band SAR)

Guidance for agents and scripts that read this catalog. Each claim here is
quoted from Capella Space or the upstream STAC, or measured from the items.

## What this catalog holds

The root is `https://data.source.coop/portolan-mirrors/capella-open-data/catalog.json`.
It has one collection per acquisition year, `capella-sar-<year>`. Each item is
one product of one radar collect. The product files stay in Capella's public
bucket, `s3://capella-open-data` (AWS `us-west-2`, anonymous reads). This
mirror publishes the STAC JSON, one `items.parquet` per collection, footprint
tiles, and the docs.

## How to read it

Query the item indexes, not the item JSON. One query reads every year (the
build lists the years it published):

```sql
SELECT "sar:product_type" AS product, count(*) AS items
FROM read_parquet([
  @ITEM_INDEXES@
], union_by_name = true)
GROUP BY product ORDER BY items DESC;
```

Pass `union_by_name = true`. The `assets` struct differs between years,
because a year with no VV collect has no `VV` field.

Read a reduced-resolution copy of a geocoded product over HTTP range
requests. GDAL picks the internal overview that fits `out_shape`:

```python
import rasterio

href = ("https://capella-open-data.s3.us-west-2.amazonaws.com/data/2026/12/7/"
        "CAPELLA_C18_SM_GEO_HH_20261207221801_20261207221806/"
        "CAPELLA_C18_SM_GEO_HH_20261207221801_20261207221806.tif")
with rasterio.open(href) as src:
    print(src.crs, src.width, src.height, src.overviews(1))
    small = src.read(1, out_shape=(src.height // 32, src.width // 32))
```

## Columns of the item index

One row per item. Property columns keep their STAC names.

@COLUMNS@

## Join keys

- `capella:collect_id` joins the items made from one acquisition. A collect
  has up to six products (SLC, GEO, GEC, SICD, SIDD, CPHD), and a few
  spotlight collects add a CSI product. Many collects have only some of
  them, such as SLC and GEO: the year's README counts products per mode.
  All products of a collect fall in the same year.
- `id` is unique across the catalog. Its parts are
  `CAPELLA_<satellite>_<mode>_<product>_<polarization>_<start>_<end>`. The
  mode code is `SP` (spotlight), `SS` (sliding spotlight) or `SM` (stripmap).
  The build checks that the product and polarization parts match
  `sar:product_type` and `sar:polarizations`.
- The upstream STAC uses the same item ids. Each item has a `derived_from`
  link to its upstream copy.

## Quirks that produce silently wrong answers

- **Count collects, not items.** `count(*)` counts products. Use
  `count(DISTINCT "capella:collect_id")` for acquisitions.
- **The data asset key is the polarization.** HH items have `assets.HH`, VV
  items have `assets.VV`. Use
  `coalesce(assets."HH".href, assets."VV".href)`.
- **Mixed geometry.** GEO, GEC and CSI items give their CRS in `proj:code`.
  Most codes are WGS 84 UTM zones, but not all: some polar scenes use UPS
  South (`EPSG:32761`), a few items say `EPSG:6326` (the WGS 84 datum
  ensemble, which does not say how the raster is projected: read the
  GeoTIFF's own CRS), and a few have no `proj:code`. Each year's
  agent guide lists them. SLC, SICD, SIDD
  and CPHD items have no `proj:code`. Their footprint is approximate. Read
  the product file's own metadata for its geometry.
- **Shared previews.** The products of one collect link the same `preview`
  and `thumbnail` files, named after the GEO product. CSI items have their
  own.
- **Use cases are a list.** `capella:use_cases` holds every upstream use-case
  group that lists the item, so unnest it before you count by use case.
  Upstream spells one group "Disaster Reponse" for some items. The build
  merges it into "Disaster Response". Two upstream InSAR sites in 2025
  are titled "Palisades, CA" and, misspelled,
  "Palasaides, CA". They are separate stacks with different viewing
  geometry, so `capella:insar_stack` keeps both titles as upstream gives
  them. To pair collects for interferometry, also group by
  `sat:orbit_state` and `sar:observation_direction`.
- **Upstream license field.** Upstream says `proprietary`; this catalog
  says `CC-BY-4.0`. The README explains why and gives the credit line.
- **Not strict COGs.** The GEO and GEC GeoTIFFs have 512 by 512 tiles,
  DEFLATE compression, internal overviews, and all headers at the start of
  the file. `rio cogeo validate` rejected every file of a stratified sample taken on
  2026-12-24, only because the overview blocks are not stored smallest first
  ([sample results](https://github.com/portolan-mirrors/capella-open-data/blob/main/docs/cog-sample.md)). Range
  reads work. Their asset type is plain GeoTIFF, and their role is
  `data` with `source`.
- **TileDB.** A TileDB array is a directory prefix, not a file, so it is a
  link (`rel: alternate`, type `application/vnd.tiledb`), not an asset. Open
  it with TileDB at the link's `s3://` URI.
- **CSI.** Some colorized subaperture items keep their files under
  `capella-beta-imagery/` and others under `data/`. Take the path from the
  asset href.
- **The archive grows.** A daily sync adds new collects. Do not hard-code
  counts or the list of years: read the child links of `catalog.json`. The
  `items` asset of each collection is the current index. A `version-<date>`
  asset (role `archive`) is an earlier index that a sync replaced. Use it to
  reproduce an older result.
- **Checksums.** `file:size` comes from the bucket listing. `file:checksum`
  is the sha2-256 multihash of the bytes, computed by streaming each file
  once. `checksums.parquet`, linked from the root catalog (`rel: related`), has one
  row per object under `data/` and `capella-beta-imagery/` in Capella's
  bucket (product files and their sidecars; TileDB arrays aside): `key` (the
  object key under `s3://capella-open-data/`), `etag` (the S3 ETag, without
  quotes), `size` (bytes) and `sha256` (hex digest, without the `1220`
  multihash prefix). Verify a download against it. A file Capella replaced
  after the last sync can differ until the next sync.

## Structure

Each collection holds one subcatalog per collect
(`<collection>/<capella:collect_id>/catalog.json`), and each subcatalog holds
the collect's products as items (`<collect>/<item id>/<item id>.json`). Links
are relative, except `self` on the root, the collections and the
subcatalogs. The item index rows carry absolute links.
Styles read `footprints.pmtiles`, which has two layers: `collects` (one
footprint polygon per collect) and `collect_centres` (one point per collect,
drawn below zoom 7). Their attributes are `collect_id`, `instrument_mode`,
`collection_type`, `orbit_state`, `incidence_angle`, `polarization`,
`platform`, `datetime`, `products`, `use_cases` and `footprint_from`.
