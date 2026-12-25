#!/usr/bin/env python3
"""Keep the mirror current with Capella's bucket. Run by .github/workflows/sync.yml.

    python3 tools/sync.py probe              # did the bucket change? (cheap)
    python3 tools/sync.py prepare            # rebuild; stage archives; new state
    python3 tools/sync.py prepare --dry-run  # rebuild and say what changed

**probe** lists the three upstream prefixes (stac/, data/ and
capella-beta-imagery/, about 35,000 objects, so about 35 anonymous LIST
requests) and hashes every key, ETag, size and LastModified. It compares the hash with
`upstream_digest` in sync/state.json. Equal means nothing upstream changed,
and the run stops there. It downloads nothing.

**prepare** runs tools/fetch_upstream.sh, tools/checksums.py (which streams
only new or replaced product files through sha256) and tools/build.py. The build hashes
each collection's items and compares the hash with the state, so it knows
which years changed (build/sync-collections.json). For each changed year that
was published before, prepare archives the outgoing item index:

1. It downloads the published items.parquet and collection.json, and checks
   the bytes against the collection's `file:checksum`. A mismatch means
   something other than this job wrote to the bucket, and the run stops.
2. It names the version after the UTC date of the outgoing version's
   `updated` (a second version on one day gets `-2`). If
   `<collection>/versions/<label>.parquet` is already public with other
   bytes, the run stops: the bucket is ahead of git. Archives are never
   overwritten.
3. It stages the file under build/archive/ (data_dir), for
   tools/upload_data.py, and records the version in the state.

A year whose items are the same but whose product files were replaced in
place (capella:source_updated moved) is republished without a new version:
its items' `updated` moves, which items_digest leaves out, so the replaced
index differs from the new one only in that column.

Then it writes sync/state.json and builds again, so each changed collection
gets its new `updated`, its archive assets and new indexes. Unchanged years
rebuild byte for byte, so tools/publish.py uploads nothing for them.

Nothing here needs credentials. The workflow signs in after prepare and the
gates, then uploads the archives, then publishes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import site_config as cfg  # noqa: E402

STATE = ROOT / "sync" / "state.json"
CHANGES = ROOT / "build" / "sync-collections.json"
ARCHIVE = ROOT / "build" / "archive"
REPORT = ROOT / "build" / "sync-report.json"
BUCKET = "capella-open-data"
PREFIXES = ("stac/", "data/", "capella-beta-imagery/")


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"upstream_digest": None, "collections": {}}


def write_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def output(**values) -> None:
    """Report to the workflow (GITHUB_OUTPUT) and to the console."""
    path = os.environ.get("GITHUB_OUTPUT")
    for k, v in values.items():
        print(f"{k}={v}")
        if path:
            with open(path, "a") as fh:
                fh.write(f"{k}={v}\n")


def upstream_digest() -> tuple[str, int]:
    """sha256 over every key, ETag, size and LastModified under PREFIXES."""
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    # Anonymous, on AWS itself: never the Source Cooperative endpoint.
    s3 = boto3.session.Session().client(
        "s3", region_name="us-west-2", endpoint_url="https://s3.us-west-2.amazonaws.com",
        config=Config(signature_version=UNSIGNED, retries={"max_attempts": 10, "mode": "standard"}))
    rows = []
    for prefix in PREFIXES:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
            for o in page.get("Contents", []):
                # LastModified too: a replacement can keep its ETag.
                rows.append(f"{o['Key']}\t{o['ETag']}\t{o['Size']}\t"
                            f"{o['LastModified'].isoformat()}")
    if not rows:
        sys.exit("the upstream listing is empty; refusing to treat that as a change")
    rows.sort()
    return hashlib.sha256("\n".join(rows).encode()).hexdigest(), len(rows)


def probe(args) -> int:
    state = load_state()
    digest, n = upstream_digest()
    due = args.force or digest != state.get("upstream_digest")
    print(f"{n} upstream objects, digest {digest[:12]}, "
          f"recorded {str(state.get('upstream_digest'))[:12]}")
    output(due=str(due).lower())
    return 0


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def fetch(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=120) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def multihash(data: bytes) -> str:
    return "1220" + hashlib.sha256(data).hexdigest()


def archive(cid: str, prev: dict, new_updated: str) -> dict:
    """Stage the published item index of `cid` as an earlier version."""
    base = f"{cfg.PUBLIC_BASE}/{cid}"
    coll_bytes = fetch(f"{base}/collection.json")
    data = fetch(f"{base}/items.parquet")
    if coll_bytes is None or data is None:
        sys.exit(f"{cid}: the state records a published version, but the "
                 "bucket has no collection.json or items.parquet")
    want = json.loads(coll_bytes)["assets"]["items"].get("file:checksum")
    if multihash(data) != want:
        sys.exit(f"{cid}: the published items.parquet does not match the "
                 "file:checksum in the published collection.json. Something "
                 "other than this job wrote to the bucket. Find it first.")
    labels = {v["label"] for v in prev.get("versions", [])}
    label = prev["updated"][:10]
    n = 1
    while label in labels:
        n += 1
        label = f"{prev['updated'][:10]}-{n}"
    existing = fetch(f"{base}/versions/{label}.parquet")
    if existing is not None and multihash(existing) != multihash(data):
        sys.exit(f"{cid}: versions/{label}.parquet is already published with "
                 "other bytes. The bucket is ahead of git: commit the state "
                 "of the run that published it, then rerun.")
    out = ARCHIVE / cid / "versions" / f"{label}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {"label": label, "replaced": new_updated, "file:size": len(data),
            "file:checksum": multihash(data), "items": prev.get("items")}


def prepare(args) -> int:
    py = sys.executable
    # List before the fetch. If the bucket changes in between, the recorded
    # digest is older than the fetched files, and the next probe sees a
    # change and rebuilds again. The other order could miss one.
    digest, _ = upstream_digest()
    run(["bash", "tools/fetch_upstream.sh"])
    # Hash the new and replaced product files, so their items carry
    # file:checksum. Unchanged objects reuse the published table.
    # --max-tb: a runner must never start the 32.5 TB first hash, which
    # takes about ten hours. That bootstrap is done by hand (README.md).
    run([py, "tools/checksums.py", "--max-tb", "2"])
    run([py, "tools/build.py"])
    changes = json.loads(CHANGES.read_text())
    state = load_state()
    changed = sorted(c for c, v in changes.items() if v["changed"])
    meta = sorted(c for c, v in changes.items() if v.get("meta_changed"))
    report = {"changed": changed, "metadata_only": meta,
              "unchanged": sorted(set(changes) - set(changed) - set(meta))}
    print(f"changed collections: {', '.join(changed) or 'none'}; "
          f"metadata only: {', '.join(meta) or 'none'}")
    if args.dry_run:
        REPORT.write_text(json.dumps(report, indent=2) + "\n")
        output(changed="false", state_changed="false")
        return 0

    publish, state_changed = apply_changes(state, changes, digest)
    # The checksum table is published too. New rows (an object that arrived
    # before its item, a sidecar re-uploaded) must reach the bucket even when
    # no item changed, or every fresh runner hashes them again.
    table = ROOT / "sources" / "checksums.parquet"
    tdigest = hashlib.sha256(table.read_bytes()).hexdigest() if table.exists() else None
    if tdigest != state.get("checksums_digest"):
        state["checksums_digest"] = tdigest
        publish = state_changed = True
    write_state(state)

    # Again, now with the new state: archive assets, and `updated` from it.
    run([py, "tools/build.py"])
    again = json.loads(CHANGES.read_text())
    if any(v["changed"] or v.get("meta_changed") for v in again.values()):
        sys.exit("the rebuild still sees changes; the state was not applied")
    run([py, "tools/build_indexes.py"])
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    # changed: publish. state_changed: commit sync/state.json, also when
    # the listing moved but no published item did.
    output(changed=str(publish).lower(), state_changed=str(state_changed).lower())
    return 0


def apply_changes(state: dict, changes: dict, digest: str) -> tuple[bool, bool]:
    """Fold a build's per-collection changes into the state, in place.

    A collection whose items changed gets a new version: its outgoing index
    is archived (when one was published) and its digest, `updated` and item
    count are replaced. A collection whose items are the same but whose
    product files were replaced in place gets only its new source_updated.
    Returns (publish, state_changed)."""
    publish = False
    for cid, ch in sorted(changes.items()):
        prev = state["collections"].get(cid)
        if ch["changed"]:
            versions = list(prev.get("versions", [])) if prev else []
            if prev and prev.get("items_digest"):
                versions.append(archive(cid, prev, ch["updated"]))
                print(f"{cid}: archived the outgoing index as {versions[-1]['label']}")
            state["collections"][cid] = {
                "items_digest": ch["items_digest"], "updated": ch["updated"],
                "items": ch["items"], "source_updated": ch.get("source_updated"),
                "versions": versions}
            publish = True
        elif ch.get("meta_changed"):
            prev["source_updated"] = ch.get("source_updated")
            publish = True
    state_changed = publish or state.get("upstream_digest") != digest
    state["upstream_digest"] = digest
    return publish, state_changed


def verify(args) -> int:
    """Check that every archive the state records is public, byte for byte.

    The workflow runs this after publishing and before the state is
    committed, so git never records an archive the bucket lacks."""
    state = load_state()
    bad = []
    for cid, c in sorted(state["collections"].items()):
        for v in c.get("versions", []):
            url = f"{cfg.PUBLIC_BASE}/{cid}/versions/{v['label']}.parquet"
            data = fetch(url)
            if data is None or multihash(data) != v["file:checksum"]:
                bad.append(url)
    for url in bad:
        print(f"error  {url} is missing or differs from the state")
    if not bad:
        print("OK: every recorded archive is published")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe", help="compare the upstream listing with the state")
    p.add_argument("--force", action="store_true", help="report due regardless")
    p.set_defaults(func=probe)
    p = sub.add_parser("prepare", help="rebuild, archive, write the new state")
    p.add_argument("--dry-run", action="store_true",
                   help="rebuild and report the changed collections only")
    p.set_defaults(func=prepare)
    p = sub.add_parser("verify", help="check the recorded archives are published")
    p.set_defaults(func=verify)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
