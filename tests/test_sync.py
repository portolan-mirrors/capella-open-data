#!/usr/bin/env python3
"""Offline checks of tools/sync.py's archive step and the archive assets.

The network is replaced by a dict of URL -> bytes. Covers: the archived
bytes must match the published checksum; labels are dates, with -2 for a
second version on one day; a published archive with other bytes stops the
run; and tools/build.py turns each recorded version into an archive asset.

Run: python3 tests/test_sync.py
"""
import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402
import site_config as cfg  # noqa: E402
import sync  # noqa: E402

errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def mh(b: bytes) -> str:
    return "1220" + hashlib.sha256(b).hexdigest()


CID = "capella-sar-2026"
BASE = f"{cfg.PUBLIC_BASE}/{CID}"
OLD = b"old index bytes"
web: dict[str, bytes] = {}
sync.fetch = lambda url: web.get(url)


def publish(data: bytes, checksum: str | None = None) -> None:
    web[f"{BASE}/items.parquet"] = data
    web[f"{BASE}/collection.json"] = json.dumps(
        {"assets": {"items": {"file:checksum": checksum or mh(data)}}}).encode()


def expect_exit(fn, what: str) -> None:
    try:
        fn()
    except SystemExit:
        return
    errors.append(f"no stop when {what}")


with tempfile.TemporaryDirectory() as tmp:
    sync.ARCHIVE = Path(tmp)
    prev = {"updated": "2026-12-24T17:05:08Z", "items": 701, "versions": []}

    publish(OLD)
    v = sync.archive(CID, prev, "2027-01-03T06:00:00Z")
    check(v["label"] == "2026-12-24", f"label {v['label']}")
    check(v["file:checksum"] == mh(OLD) and v["file:size"] == len(OLD), "recorded checksum")
    check(v["replaced"] == "2027-01-03T06:00:00Z" and v["items"] == 701, "recorded fields")
    staged = Path(tmp) / CID / "versions" / "2026-12-24.parquet"
    check(staged.read_bytes() == OLD, "staged bytes")

    # A second version made the same day gets -2.
    prev2 = dict(prev, versions=[v])
    check(sync.archive(CID, prev2, "x")["label"] == "2026-12-24-2", "second label")

    # The same archive already public with the same bytes: a rerun after a
    # failed publish. It stages again and does not stop.
    web[f"{BASE}/versions/2026-12-24.parquet"] = OLD
    check(sync.archive(CID, prev, "x")["label"] == "2026-12-24", "idempotent rerun")

    # Already public with other bytes: the bucket is ahead of git.
    web[f"{BASE}/versions/2026-12-24.parquet"] = b"something else"
    expect_exit(lambda: sync.archive(CID, prev, "x"), "an archive has other bytes")
    del web[f"{BASE}/versions/2026-12-24.parquet"]

    # The published index does not match its own collection's checksum.
    publish(OLD, checksum=mh(b"not these bytes"))
    expect_exit(lambda: sync.archive(CID, prev, "x"), "the checksum is wrong")

    # Nothing published although the state says there was.
    web.clear()
    expect_exit(lambda: sync.archive(CID, prev, "x"), "nothing is published")

# --- apply_changes: which years get a version, which only republish ---------
archived: list[str] = []
real_archive = sync.archive
sync.archive = lambda cid, prev, upd: archived.append(cid) or {
    "label": prev["updated"][:10], "replaced": upd, "file:size": 1,
    "file:checksum": "1220", "items": prev["items"]}
state = {"upstream_digest": "old", "collections": {
    "y-same": {"items_digest": "s", "updated": "2026-01-01T00:00:00Z", "items": 1,
               "source_updated": "t1", "versions": []},
    "y-meta": {"items_digest": "m", "updated": "2026-01-01T00:00:00Z", "items": 2,
               "source_updated": "t1", "versions": []},
    "y-new-items": {"items_digest": "n", "updated": "2026-01-01T00:00:00Z", "items": 3,
                    "source_updated": "t1", "versions": []}}}
changes = {
    "y-same": {"changed": False, "meta_changed": False, "items_digest": "s",
               "updated": "2026-01-01T00:00:00Z", "items": 1, "source_updated": "t1"},
    "y-meta": {"changed": False, "meta_changed": True, "items_digest": "m",
               "updated": "2026-01-01T00:00:00Z", "items": 2, "source_updated": "t2"},
    "y-new-items": {"changed": True, "meta_changed": False, "items_digest": "n2",
                    "updated": "2027-01-02T00:00:00Z", "items": 4, "source_updated": "t2"},
    "y-first": {"changed": True, "meta_changed": False, "items_digest": "f",
                "updated": "2027-01-02T00:00:00Z", "items": 5, "source_updated": "t2"},
}
pub, moved = sync.apply_changes(state, changes, "new")
c = state["collections"]
check(pub and moved, "a changed year publishes and moves the state")
check(archived == ["y-new-items"], f"only a published, changed year is archived: {archived}")
check(c["y-new-items"]["items_digest"] == "n2" and len(c["y-new-items"]["versions"]) == 1,
      "the changed year records its new digest and the archived version")
check(c["y-first"]["versions"] == [] and c["y-first"]["items"] == 5, "a new year has no archive")
check(c["y-meta"]["source_updated"] == "t2" and c["y-meta"]["versions"] == []
      and c["y-meta"]["updated"] == "2026-01-01T00:00:00Z",
      "a metadata-only year republishes without a version or a new updated")
check(c["y-same"] == {"items_digest": "s", "updated": "2026-01-01T00:00:00Z", "items": 1,
                      "source_updated": "t1", "versions": []}, "an unchanged year is untouched")
check(state["upstream_digest"] == "new", "the digest advances")

archived.clear()
state2 = {"upstream_digest": "a", "collections": {"y-same": dict(c["y-same"])}}
pub, moved = sync.apply_changes(state2, {"y-same": changes["y-same"]}, "b")
check(not pub and moved and not archived, "a moved listing with no item change commits only")
pub, moved = sync.apply_changes(state2, {"y-same": changes["y-same"]}, "b")
check(not pub and not moved, "nothing changed: nothing to publish or commit")
sync.archive = real_archive


# --- the probe digest: every page counts --------------------------------------
class Pager:
    def __init__(self, pages):
        self.pages = pages

    def paginate(self, Bucket, Prefix):
        return [{"Contents": [o for o in page if o["Key"].startswith(Prefix)]}
                for page in self.pages]


class FakeS3:
    def __init__(self, pages):
        self.pages = pages

    def get_paginator(self, name):
        return Pager(self.pages)


def obj(key, etag="e", mod="2026-01-01"):
    import datetime
    return {"Key": key, "ETag": etag, "Size": 1,
            "LastModified": datetime.datetime.fromisoformat(mod)}


def digest_of(pages):
    import boto3
    real = boto3.session.Session.client
    boto3.session.Session.client = lambda self, *a, **k: FakeS3(pages)
    try:
        return sync.upstream_digest()
    finally:
        boto3.session.Session.client = real


if importlib.util.find_spec("boto3") is None:
    print("note: boto3 is not installed; skipping the probe digest checks")
else:
    base_pages = [[obj("stac/a.json")], [obj("stac/b.json")], [obj("data/x.tif")]]
    d0, n0 = digest_of(base_pages)
    check(n0 == 3, f"all pages listed: {n0}")
    d1, _ = digest_of([[obj("stac/a.json")], [obj("stac/b.json", etag="f")], [obj("data/x.tif")]])
    check(d0 != d1, "a changed ETag on a later page changes the digest")
    d2, _ = digest_of([[obj("stac/a.json")], [obj("stac/b.json")],
                       [obj("data/x.tif", mod="2026-02-01")]])
    check(d0 != d2, "a new LastModified with the same ETag changes the digest")
    expect_exit(lambda: digest_of([]), "the listing is empty")

assets = build.version_assets(CID, [v])
a = assets.get("version-2026-12-24", {})
check(a.get("href") == f"{BASE}/versions/2026-12-24.parquet", f"href {a.get('href')}")
check(a.get("roles") == ["archive"], "archive role")
check(a.get("file:checksum") == mh(OLD), "asset checksum")
expect_exit(lambda: build.version_assets(CID, [dict(v, label="../x")]),
            "a label is not a date")

d1 = build.items_digest([{"id": "b", "x": 1}, {"id": "a", "y": [1, 2]}])
d2 = build.items_digest([{"id": "a", "y": [1, 2]}, {"id": "b", "x": 1}])
check(d1 == d2, "the items digest ignores item order")
check(d1 != build.items_digest([{"id": "a", "y": [1, 2]}, {"x": 1, "id": "b"}]),
      "a key reorder changes the published bytes, so it changes the digest")
check(d1 != build.items_digest([{"id": "a", "y": [2, 1]}, {"id": "b", "x": 1}]),
      "the items digest sees a changed value")

for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print("OK: sync archives versions safely and the build lists them")
