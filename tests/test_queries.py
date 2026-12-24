#!/usr/bin/env python3
"""Run every SQL block in the catalog's README.md and AGENTS.md files.

    python3 tests/test_queries.py          # the docs in publish_dir (a build)
    python3 tests/test_queries.py --live   # the docs as published

Each ```sql fence runs in DuckDB against the published item indexes. A block
fails when it errors or returns no rows, and the run fails when it finds no
SQL at all. The network and a published catalog are needed, so
tests/run_all.py does not run this. .github/workflows/docs-check.yml runs the
--live form on a schedule; that form reads the published docs from
public_base, so it checks what readers see.
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from publish import load_config  # noqa: E402

try:
    import duckdb
except ImportError:
    raise SystemExit("duckdb is not installed; run: python -m pip install duckdb")

# A fence opens on its own line with ``` and an sql info string in any case,
# and closes on a line of ``` alone. Text inside a table cell or a sentence
# cannot open one.
FENCE = re.compile(r"^```[ \t]*sql[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M | re.I)


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read().decode("utf-8")


def live_docs(base: str) -> list[tuple[str, str]]:
    """(name, text) for the root and each child's README.md and AGENTS.md."""
    out = []
    root = json.loads(fetch(f"{base}/catalog.json"))
    nodes = [("", root)]
    for link in root["links"]:
        if link["rel"] == "child":
            href = link["href"].removeprefix("./")
            nodes.append((href.rsplit("/", 1)[0] + "/",
                          json.loads(fetch(f"{base}/{href}"))))
    for prefix, node in nodes:
        for link in node["links"]:
            if link["rel"] in ("describedby", "agents"):
                name = prefix + link["href"].removeprefix("./")
                out.append((name, fetch(f"{base}/{name}")))
    return out


def local_docs(base: Path) -> list[tuple[str, str]]:
    docs = sorted(base.glob("README.md")) + sorted(base.glob("*/README.md"))
    docs += sorted(base.glob("AGENTS.md")) + sorted(base.glob("*/AGENTS.md"))
    return [(str(d.relative_to(base)), d.read_text()) for d in docs]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true",
                    help="read the docs from public_base, not publish_dir")
    args = ap.parse_args()
    config = load_config()
    if args.live:
        docs = live_docs(config["public_base"].rstrip("/"))
    else:
        docs = local_docs(ROOT / config["publish_dir"])
    if not docs:
        raise SystemExit("no README.md or AGENTS.md found")

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    failures = ran = 0
    for name, text in docs:
        for n, sql in enumerate(FENCE.findall(text), start=1):
            ran += 1
            where = f"{name} block {n}"
            try:
                rows = con.execute(sql).fetchall()
            except duckdb.Error as exc:
                failures += 1
                print(f"error  {where}: " + str(exc).splitlines()[0])
                continue
            if not rows:
                failures += 1
                print(f"error  {where}: returned no rows")
            else:
                print(f"ok     {where}: {len(rows)} rows")
    print(f"\n{ran} queries in {len(docs)} documents, {failures} failed")
    if ran == 0:
        print("error  no SQL blocks found; the docs lost their examples")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
