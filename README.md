# Capella Space Open Data: a Portolan mirror

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/capella-open-data/catalog.json) ·
[Source repository](https://github.com/portolan-mirrors/capella-open-data) ·
[Report a problem](https://github.com/portolan-mirrors/capella-open-data/issues) ·
[Hosting repository](https://source.coop/portolan-mirrors/capella-open-data)

This repository builds a [Portolan](https://www.portolan-sdi.org/) catalog of
the [Capella Space Open Data](https://registry.opendata.aws/capella_opendata/)
archive: X-band SAR collects in spotlight, sliding spotlight and stripmap
modes, as SLC, GEO, GEC, SICD, SIDD and CPHD products. The catalog publishes
to [Source Cooperative](https://source.coop/portolan-mirrors/capella-open-data)
at `https://data.source.coop/portolan-mirrors/capella-open-data/catalog.json`.

The imagery (32.6 TB) stays in Capella's public bucket. The catalog links to
it in place. This mirror hosts the STAC JSON, one stac-geoparquet item index
per collection, footprint tiles, styles, thumbnails and docs. The data is
licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) by Capella
Space. Contact: [nissim@radiant.earth](mailto:nissim@radiant.earth).

## What the build does

The upstream STAC offers the same items in six views (date, product type,
instrument mode, use case, capital, IEEE 2026 contest). Only the date view
holds item files. `tools/build.py` keeps one copy of each item from the date
view. The product-type and instrument-mode views must hold the same ids, and
the use-case view must cover every id. The capital and contest views hold a
subset, and every id in them must be in the date view. The build fails when a
check fails. It groups the items into one collection per acquisition year. It keeps
the other views as item properties (`capella:use_cases`,
`capella:insar_stack`, `capella:capital`, `capella:ieee_data_contest_2026`).
It sets every collection's license to `CC-BY-4.0`. Upstream says
`proprietary`.

## Layout

| Path | Tracked | What |
|---|---|---|
| `catalog/` | yes | Root `catalog.json`, the root `AGENTS.md`, the logo, the collection thumbnails |
| `tools/` | yes | The build: fetch, STAC, docs, indexes, thumbnails, COG check, publish |
| `docs/` | yes | [Conformance notes](docs/conformance.md) and the [COG sample check](docs/cog-sample.md) |
| `sources/` | no | The upstream STAC and the bucket listing, from `tools/fetch_upstream.sh` |
| `build/catalog/` | no | The published catalog: everything above, plus about 10,000 items, the collections, the generated READMEs, the indexes |

Item JSON and collection JSON are generated, so they are not in git. Every
build regenerates them from the upstream STAC.

## Rebuild and publish

```bash
tools/fetch_upstream.sh                      # sources/: upstream STAC, bucket listing
python3 tools/build.py                       # build/catalog/: STAC and docs
PY=~/.local/share/uv/tools/portolan-cli/bin/python
$PY tools/build_indexes.py                   # items.parquet, footprints.pmtiles, checksums
$PY tests/run_all.py                         # gates: tests, links, rashid, STAC schemas
```

`tools/build_indexes.py` needs stac-geoparquet and pyarrow (both in the
portolan-cli tool environment) and tippecanoe.

After a style change, re-render the thumbnails with `tools/thumbnails.sh`
and look at each image. Then run `tools/build.py` and
`tools/build_indexes.py` again, so the thumbnail checksums match the new
bytes, and run the gates again. Commit the images.

Publishing is by hand (see [AGENTS.md](AGENTS.md)). Source Cooperative
credentials come from the `source-coop` CLI. The dry run uses the same
interpreter, endpoint and credentials as the upload, so it lists what the
upload will change:

```bash
(
  eval "$(~/.cargo/bin/source-coop creds --format env)"
  export AWS_ENDPOINT_URL=https://data.source.coop
  env -u AWS_PROFILE $PY tools/publish.py              # dry run
  env -u AWS_PROFILE $PY tools/publish.py --confirm    # upload
)
```

The subshell keeps the Source Cooperative endpoint and credentials out of
later commands, such as the next anonymous fetch from Capella's bucket.

## Checks

- `ci.yml` builds the catalog from the upstream STAC on every pull request
  and runs rashid, stac-node-validator and the link check.
- `docs-check.yml` reads the published docs from the bucket and runs every
  SQL block in them against the published item indexes, weekly and after
  each push to `main`. It keeps one
  issue open while a query fails.
- `links.yml` runs the Portolan link checker.
