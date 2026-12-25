#!/usr/bin/env bash
# Download the Capella Open Data static STAC (about 60 MB of JSON) and a
# listing of every object under data/ and capella-beta-imagery/ (about
# 23,000 lines). tools/build.py
# takes file sizes and the TileDB array names from the listing, and checks
# that each asset href names an object that exists. The bucket is public, so the reads are
# anonymous. Output goes to sources/, which git ignores.
#
#   tools/fetch_upstream.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/sources"
BUCKET="s3://capella-open-data"
mkdir -p "$OUT"

# AWS_PROFILE can point at an account that has no access to this bucket.
# --no-sign-request does not use it, but unset it so no config is read.
# AWS_ENDPOINT_URL may still point at Source Cooperative after a publish.
unset AWS_PROFILE AWS_ENDPOINT_URL

aws s3 sync --no-sign-request --only-show-errors --delete \
  "$BUCKET/stac/" "$OUT/upstream-stac/"

# Most products are under data/. The colorized subaperture (CSI) items point
# at capella-beta-imagery/.
# TZ=UTC: aws s3 ls prints LastModified in local time, and tools/build.py
# reads it as UTC.
export TZ=UTC
for prefix in data capella-beta-imagery; do
  aws s3 ls --no-sign-request --recursive "$BUCKET/$prefix/"
done > "$OUT/data-listing.txt.tmp"
mv "$OUT/data-listing.txt.tmp" "$OUT/data-listing.txt"

# The sha256 of every product file, as last published. tools/checksums.py
# hashes only what is new or replaced since. A local table is kept: it may
# be newer than the published one.
# Only a 404 means there is no published table. Any other failure stops
# here, so a gateway outage cannot start a full rehash.
if [ ! -f "$OUT/checksums.parquet" ]; then
  code=$(curl -sS --retry 3 -o "$OUT/checksums.parquet.tmp" -w '%{http_code}' \
    "https://data.source.coop/portolan-mirrors/capella-open-data/checksums.parquet") || code=000
  case "$code" in
    200) mv "$OUT/checksums.parquet.tmp" "$OUT/checksums.parquet" ;;
    404) rm -f "$OUT/checksums.parquet.tmp"
         echo "no published checksums.parquet yet" ;;
    *)   rm -f "$OUT/checksums.parquet.tmp"
         echo "fetching checksums.parquet failed (HTTP $code)" >&2; exit 1 ;;
  esac
fi

date -u +%Y-%m-%dT%H:%M:%SZ > "$OUT/fetched_at.txt"
echo "fetched $(find "$OUT/upstream-stac" -type f | wc -l) STAC files at $(cat "$OUT/fetched_at.txt")"
