# AGENTS.md

## This Repository

The git-backed Portolan mirror of the Capella Space Open Data archive
(portolan-data issue 165). It publishes to
`s3://portolan-mirrors/capella-open-data` and is served at
`https://data.source.coop/portolan-mirrors/capella-open-data/`. Contact:
nissim@radiant.earth.

### The publish boundary

`build/catalog/` is the published catalog (`publish_dir` in
`catalog.publish.yaml`). `tools/build.py` writes it: a copy of `catalog/`
plus the generated items, collections and READMEs. Everything in
`build/catalog/` is published and nothing outside it ever is. Do not add a
path outside `publish_dir` to `tools/publish.py`.

`catalog/` holds what people write by hand: the root `catalog.json`, the root
`AGENTS.md`, the logo, and the thumbnails. Every other published file is
generated. Edit `tools/site_config.py` and `tools/docs.py`, never a file in
`build/`.

### Generated files stay out of git

The item JSON (about 10,000 files), the collection JSON with its item links,
the READMEs, the collection agent guides, `items.parquet` and
`footprints.pmtiles` are generated and gitignored. They come from
`tools/build.py` and `tools/build_indexes.py`. The thumbnails are the
exception: they are committed, because a render needs chiitiler and a person
must look at each image.

### Link in place

The product files stay in Capella's bucket. Never copy them. A product file
asset has the roles `data` and `source` (PORTO-FMT-002, PORTO-FMT-045). The
GeoTIFFs fail a strict COG check (`docs/cog-sample.md`), so do not give them
the cloud-optimized media type.

### Publishing

Two paths publish, and both use `tools/publish.py`, never `portolan push`.
The daily `sync.yml` workflow republishes what changed upstream, with the org
OIDC role (`README.md`, "How this mirror stays current"). A change to the
build, the docs or the thumbnails is published by hand after it merges to
`main`: the steps are in `README.md`, through the `source-coop-proxy` AWS
profile (`credential_process = source-coop creds`), which refreshes during
a long upload, with `PUBLISH_WRITE_PREFIX`/`PUBLISH_ENDPOINT_URL` pointing at
the gateway. `PUBLISH_ENDPOINT_URL` selects the gateway: without it an
upload goes to AWS S3. Static exported credentials can expire mid-upload.
Publishing never deletes. Remove a stale object from the bucket by hand.

`sync/state.json` is written only by `tools/sync.py`. Do not edit it by
hand: its digests decide which years republish, and its version list must
match the archives under `<year>/versions/`, which are never overwritten.

### The conformance allow-list

`ACCEPTED` in `tests/test_conformance.py` is empty. Never add an entry
without a matching row in `docs/conformance.md` giving the rule, where it
fires, why it is accepted, and the issue tracking its removal.

### Published agent guides

Every claim in a published `AGENTS.md` or README is quoted from Capella Space
or the upstream STAC, or computed from the items at build time. Do not write
a count by hand. Put it in `tools/docs.py`, which computes it.
