#!/usr/bin/env python3
"""Offline checks of tools/sync.py's archive step and the archive assets.

The network is replaced by a dict of URL -> bytes. Covers: the archived
bytes must match the published checksum; labels are dates, with -2 for a
second version on one day; a published archive with other bytes stops the
run; and tools/build.py turns each recorded version into an archive asset.

Run: python3 tests/test_sync.py
"""
import hashlib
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

assets = build.version_assets(CID, [v])
a = assets.get("version-2026-12-24", {})
check(a.get("href") == f"{BASE}/versions/2026-12-24.parquet", f"href {a.get('href')}")
check(a.get("roles") == ["archive"], "archive role")
check(a.get("file:checksum") == mh(OLD), "asset checksum")
expect_exit(lambda: build.version_assets(CID, [dict(v, label="../x")]),
            "a label is not a date")

d1 = build.items_digest([{"id": "b", "x": 1}, {"id": "a", "y": [1, 2]}])
d2 = build.items_digest([{"id": "a", "y": [1, 2]}, {"y": 0, "id": "b", "x": 1}][:1]
                        + [{"x": 1, "id": "b"}])
check(d1 == d2, "the items digest ignores item and key order")
check(d1 != build.items_digest([{"id": "a", "y": [2, 1]}, {"id": "b", "x": 1}]),
      "the items digest sees a changed value")

for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print("OK: sync archives versions safely and the build lists them")
