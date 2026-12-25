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

The imagery stays in Capella's public bucket (32.5 TB of product files on 2026-12-24, TileDB arrays aside). The catalog links to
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
| `sync/state.json` | yes | The sync record: the upstream listing digest, and per year the items digest, `updated` and the archived index versions |
| `sources/` | no | The upstream STAC and the bucket listing, from `tools/fetch_upstream.sh` |
| `build/catalog/` | no | The published catalog: everything above, plus about 10,000 items, the collections, the generated READMEs, the indexes |

Item JSON and collection JSON are generated, so they are not in git. Every
build regenerates them from the upstream STAC.

## Rebuild and publish

```bash
PY=~/.local/share/uv/tools/portolan-cli/bin/python
tools/fetch_upstream.sh                      # sources/: upstream STAC, listing, checksum table
$PY tools/checksums.py                       # sha256 of new or replaced product files
$PY tools/build.py                           # build/catalog/: STAC and docs
$PY tools/build_indexes.py                   # items.parquet, footprints.pmtiles, checksums
$PY tests/run_all.py                         # gates: tests, links, rashid, STAC schemas
```

`tools/build.py` and `tools/checksums.py` need pyarrow, and
`tools/build_indexes.py` needs stac-geoparquet, pyarrow and tippecanoe. The
portolan-cli tool environment has the Python packages.

`file:checksum` on each product asset comes from `checksums.parquet`: the
sha256 of every object under `data/` and `capella-beta-imagery/` (TileDB
arrays aside), with its key, ETag and size. It is published at the catalog
root, and `tools/fetch_upstream.sh` starts from the published copy.
`tools/checksums.py` streams through sha256 only the objects whose ETag or
size changed. The first run, on 2026-12-24, streamed the whole archive (20,703 objects,
32.5 TB) in 596 minutes with 16 streams in us-west-2, at 0.91 GB/s.

After a style change, re-render the thumbnails with `tools/thumbnails.sh`
and look at each image. Then run `tools/build.py` and
`tools/build_indexes.py` again, so the thumbnail checksums match the new
bytes, and run the gates again. Commit the images.

`tools/build.py` reads `sync/state.json`. A year whose items match the
recorded digest keeps its recorded `updated`, so it rebuilds byte for byte.
After a change to the docs or the styles, publish it by hand.
`tools/publish.py` refuses a build that does not match `sync/state.json` as
it is now: a missing build report, a year whose items or
`capella:source_updated` differ, or a year in one and not the other. So a
build made before pulling a newer sync commit cannot roll the bucket back.
When items change (new imagery, or a build change that alters items), let
the sync workflow publish: run it with `force`. It archives the outgoing
indexes, uploads them, publishes, verifies and commits the state, in that
order. `tools/publish.py` also refuses while a staged archive under
`build/archive/` is not in the bucket. CI writes to
the real bucket (`write_prefix` in `catalog.publish.yaml`) with the org OIDC
role. A maintainer writes through the Source Cooperative gateway with an AWS
profile whose `credential_process` is the `source-coop` CLI, so a long
upload refreshes its credentials instead of expiring part-way:

```ini
# ~/.aws/config
[profile source-coop-proxy]
credential_process = source-coop creds
endpoint_url = https://data.source.coop
region = us-west-2
```

Prefer the profile to exporting `source-coop creds` into the shell: those
are static credentials and can expire part-way through a long upload.
`PUBLISH_ENDPOINT_URL` is what routes the tools to the gateway; without it,
or an endpoint in the active profile, an upload goes to AWS S3. Unset any
static AWS variables first, so they cannot shadow the profile. The dry run uses the same interpreter, endpoint
and credentials as the upload, so it lists what the upload will change:

```bash
(
  unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
  export AWS_PROFILE=source-coop-proxy
  export PUBLISH_WRITE_PREFIX=s3://portolan-mirrors/capella-open-data
  export PUBLISH_ENDPOINT_URL=https://data.source.coop
  $PY tools/publish.py              # dry run
  $PY tools/publish.py --confirm    # upload
)
```

The subshell keeps the gateway profile out of later commands, such as the
next anonymous fetch from Capella's bucket.

## How this mirror stays current

Capella adds collects to the archive as it tasks them and states no
schedule. The 2026 items reach December, and the newest product file was
modified days before this mirror was built. So `.github/workflows/sync.yml`
runs daily at 06:40 UTC, with no person or agent in the loop:

1. **Probe.** `tools/sync.py probe` lists `stac/`, `data/` and
   `capella-beta-imagery/` anonymously (about 35 LIST requests for about
   34,000 objects) and hashes every key, ETag, size and LastModified. When the hash equals
   `upstream_digest` in `sync/state.json`, the run ends. It downloads nothing.
2. **Prepare.** `tools/sync.py prepare` fetches the STAC, the listing and
   the published checksum table, hashes the new and replaced product files,
   and builds. The build hashes each year's items and compares the hash with the
   state, so it knows which years changed. For each changed year it
   downloads the published `items.parquet`, checks it against the published
   `file:checksum`, and stages it as `<year>/versions/<date>.parquet`. It
   writes the new state and builds again, with the new `updated` and a
   `version-<date>` archive asset for each staged index. A year whose items
   are the same but whose product files were replaced in place is a
   metadata-only change. Its `capella:source_updated` and its items'
   `updated` move, and it is republished without a new version: the
   replaced index differs from the new one only in `updated`. Unchanged
   years rebuild byte for byte.
3. **Gate.** `tests/run_all.py`, the same gates as `ci.yml`.
4. **Publish.** The job assumes the org role
   `arn:aws:iam::939788573396:role/source-coop-portolan-mirrors` through
   GitHub OIDC. It needs no repository secret. `tools/upload_data.py` uploads
   the archives first. Then `tools/publish.py` uploads only the files whose
   bytes changed, data before metadata. Archives are never overwritten.
5. **Check.** `tests/test_queries.py --live` runs every documented query
   against the bucket.
6. **Commit.** A second job, with write access to the repository and no
   cloud credentials, commits `sync/state.json` to `main`.

A failed run opens the issue "Scheduled sync failed", or comments on it. Run
the workflow by hand with `force` to rebuild without an upstream change, or
with `dry_run` to see which years changed. Locally:

```bash
env -u AWS_PROFILE $PY tools/sync.py probe
env -u AWS_PROFILE $PY tools/sync.py prepare --dry-run
```

Things the sync does not do:

- It does not adapt the build to a new upstream shape. A new product type,
  a malformed id, or a product type or imaging-mode view that disagrees with
  the date view fails the build, so the run fails and opens the issue. A new
  upstream view is ignored until a maintainer adds it to `tools/build.py`.
- If a year that the state records disappears upstream, the build fails, and
  so does every run, until a maintainer decides what it means. The published
  year stays in the bucket.
- It does not render thumbnails, which need chiitiler and a person to look
  at them. A year the sync discovers is published without a thumbnail asset
  until a maintainer renders one (`tools/thumbnails.sh`) and commits it.
  Re-render a year's thumbnail by hand when it gains many collects.
- A failed run never commits. If it failed before `tools/publish.py` ran
  (in the gates or the archive upload), the bucket still holds the old
  indexes: rerun the workflow. `tools/publish.py` refuses to replace any
  index until every archive the state records is in the bucket, so if the
  run failed later, its archives are there and the bucket can be ahead of
  git. The run saved the state it published from as the `sync-state`
  artifact. Copy it to `sync/state.json` and run `tools/sync.py verify`. A
  network error there is not a verdict; run it again. When it passes, commit
  the file, then run the workflow with `force` and `republish`, which
  uploads only the bytes that differ. If it reports an archive whose bytes
  differ, something else wrote to the bucket: find it before going on.
  A `republish` run with an unchanged state saves only `sync-build`: its
  state is the committed `sync/state.json` of the run's revision.
- A publish that failed part-way (some data uploaded, the metadata not)
  leaves an index whose collection still names the old checksum. Finish
  that publish before anything else, from the run's own build: download
  the `sync-build` artifact into `build/`, and the run's state into
  `sync/state.json` (the `sync-state` artifact, or for an unchanged-state
  republish the committed file at the run's revision), run `tools/sync.py verify`, then `tools/publish.py
  --confirm` with the gateway variables (above). The guard accepts that
  build because it was made from that state. Commit the state after. A
  fresh rebuild would not do: if the upstream changed meanwhile, the next
  prepare stops at the archive check on the half-published year.
- The first full hash of the archive is a bootstrap, done by hand on a
  machine in us-west-2 (`tools/checksums.py --workers 16`), and published
  with the catalog. The workflow passes `--max-tb 2`, so a runner that finds
  no published table fails instead of starting a ten-hour hash.
- GitHub disables a schedule after 60 days without repository activity. A
  sync commits only when the upstream listing moved, so a long upstream
  pause can lapse the schedule. Re-enable it from the Actions tab.

## Checks

- `ci.yml` builds the catalog from the upstream STAC on every pull request
  and runs rashid, stac-node-validator and the link check.
- `docs-check.yml` reads the published docs from the bucket and runs every
  SQL block in them against the published item indexes, weekly and after
  each push to `main`. It keeps one
  issue open while a query fails.
- `links.yml` runs the Portolan link checker.
- `sync.yml` keeps the mirror current (above).
