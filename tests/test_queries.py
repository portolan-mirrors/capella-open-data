#!/usr/bin/env python3
"""Run every SQL block in the published Markdown against the published data.

Reads the ```sql fences in each README.md and AGENTS.md under publish_dir and
runs them with DuckDB. A block fails when it errors or returns no rows. The
queries read the public URLs, so this check needs the network and a
published catalog, so tests/run_all.py does not run it. CI runs it on a
schedule and after each change to main (.github/workflows/docs-check.yml).

Run: python3 tests/test_queries.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from publish import load_config  # noqa: E402

try:
    import duckdb
except ImportError:
    raise SystemExit("duckdb is not installed; run: python -m pip install duckdb")

FENCE = re.compile(r"```sql\n(.*?)```", re.S)

config = load_config()
base = ROOT / config["publish_dir"]
docs = sorted(base.rglob("README.md")) + sorted(base.rglob("AGENTS.md"))
docs = [d for d in docs if d.parent == base or d.parent.parent == base]
if not docs:
    raise SystemExit(f"no README.md or AGENTS.md under {config['publish_dir']}/;"
                     " run tools/build.py first")

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
failures = 0
ran = 0
for doc in docs:
    for n, sql in enumerate(FENCE.findall(doc.read_text()), start=1):
        ran += 1
        where = f"{doc.relative_to(base)} block {n}"
        try:
            rows = con.execute(sql).fetchall()
        except duckdb.Error as exc:
            failures += 1
            print(f"error  {where}: {exc}".splitlines()[0])
            continue
        if not rows:
            failures += 1
            print(f"error  {where}: returned no rows")
        else:
            print(f"ok     {where}: {len(rows)} rows")

print(f"\n{ran} queries, {failures} failed")
raise SystemExit(1 if failures else 0)
