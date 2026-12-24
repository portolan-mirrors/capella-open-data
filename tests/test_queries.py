#!/usr/bin/env python3
"""Run every SQL block in the catalog's README.md and AGENTS.md files.

    python3 tests/test_queries.py          # the docs in publish_dir (a build)
    python3 tests/test_queries.py --live   # the docs as published

Each ```sql fence runs in DuckDB against the published item indexes. A block
fails when it errors or returns no rows, and the run fails when it finds no
SQL at all. Each claim-check comment (`<!-- claim check: ... -->`, written
by tools/docs.py beside a generated table) fails when it returns any row,
so a published table that no longer matches the data fails the check. The network and a published catalog are needed, so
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

# CommonMark fences: up to three spaces of indent, then three or more
# backticks or tildes. The info string's first word names the language. The
# fence closes on a line of the same character, at least as long, with
# nothing after it. Text inside a sentence or a table cell cannot open one.
OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)[^`]*$")


def extract_sql(text: str) -> list[str]:
    """The bodies of the SQL fences in a Markdown document, in order."""
    out: list[str] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        m = OPEN.match(lines[i])
        if not m:
            i += 1
            continue
        fence, lang = m.group(1), m.group(2).lower()
        indent = len(lines[i]) - len(lines[i].lstrip(" "))
        close = re.compile(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}[ \t]*$")
        body = []
        i += 1
        while i < len(lines) and not close.match(lines[i]):
            line = lines[i]
            body.append(line[min(indent, len(line) - len(line.lstrip(" "))):])
            i += 1
        i += 1  # the closing fence, or the end of the document
        if lang == "sql":
            out.append("\n".join(body) + "\n")
    return out


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read().decode("utf-8")


def live_docs(base: str) -> list[tuple[str, str]]:
    """(name, text) for the README.md and AGENTS.md of the root, each
    collection, and the first collect subcatalog of each collection.

    The collect guides are generated from one template, so one per
    collection checks the template without 2,000 remote queries."""
    out = []
    root = json.loads(fetch(f"{base}/catalog.json"))
    nodes = [("", root)]
    for link in root["links"]:
        if link["rel"] == "child":
            href = link["href"].removeprefix("./")
            prefix = href.rsplit("/", 1)[0] + "/"
            coll = json.loads(fetch(f"{base}/{href}"))
            nodes.append((prefix, coll))
            first = next((x for x in coll["links"] if x["rel"] == "child"), None)
            if first:
                sub = prefix + first["href"].removeprefix("./")
                nodes.append((sub.rsplit("/", 1)[0] + "/",
                              json.loads(fetch(f"{base}/{sub}"))))
    for prefix, node in nodes:
        for link in node["links"]:
            if link["rel"] in ("describedby", "agents"):
                name = prefix + link["href"].removeprefix("./")
                out.append((name, fetch(f"{base}/{name}")))
    return out


def local_docs(base: Path) -> list[tuple[str, str]]:
    """The same documents as live_docs, from the build."""
    dirs = [base] + sorted(p.parent for p in base.glob("*/collection.json"))
    for coll in list(dirs[1:]):
        subs = sorted(p.parent for p in coll.glob("*/catalog.json"))
        dirs += subs[:1]
    docs = [d / name for d in dirs for name in ("README.md", "AGENTS.md")
            if (d / name).exists()]
    return [(str(d.relative_to(base)), d.read_text()) for d in docs]


CLAIM = re.compile(r"<!--\s*claim check:[^\n]*\n(.*?)-->", re.S)


def extract_claims(text: str) -> list[str]:
    """Claim-check queries: HTML comments that return rows only when the
    claim beside them is wrong."""
    return CLAIM.findall(text.replace("\r\n", "\n"))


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

    try:
        import duckdb
    except ImportError:
        raise SystemExit("duckdb is not installed; run: python -m pip install duckdb")
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    failures = ran = examples = 0
    for name, text in docs:
        for n, sql in enumerate(extract_sql(text), start=1):
            ran += 1
            examples += 1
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
        for n, sql in enumerate(extract_claims(text), start=1):
            ran += 1
            where = f"{name} claim {n}"
            try:
                rows = con.execute(sql).fetchall()
            except duckdb.Error as exc:
                failures += 1
                print(f"error  {where}: " + str(exc).splitlines()[0])
                continue
            if rows:
                failures += 1
                print(f"error  {where}: the claim is wrong; {len(rows)} rows "
                      f"disprove it, e.g. {rows[0]}")
            else:
                print(f"ok     {where}: holds")
    print(f"\n{ran} queries in {len(docs)} documents, {failures} failed")
    # The claim checks do not count here: docs that lost every example
    # still fail.
    if examples == 0:
        print("error  no SQL blocks found; the docs lost their examples")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
