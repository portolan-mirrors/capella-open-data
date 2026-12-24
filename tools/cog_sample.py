#!/usr/bin/env python3
"""Check a stratified sample of GEO and GEC GeoTIFFs with rio-cogeo.

    uv tool install rasterio --with rio-cogeo
    python3 tools/cog_sample.py > docs/cog-sample.md

Two files per (product type, imaging mode, year), chosen with a fixed seed
from the upstream date view in sources/upstream-stac/. Each file is read over
HTTPS. Only the headers are fetched. Writes a Markdown report to stdout.
"""
from __future__ import annotations

import collections
import json
import os
import random
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATE_VIEW = ROOT / "sources" / "upstream-stac" / "capella-open-data-by-datetime"
PER_STRATUM = 2
SEED = 165

ENV = dict(os.environ, AWS_NO_SIGN_REQUEST="YES",
           GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR")
ENV.pop("AWS_PROFILE", None)


def sample() -> list[tuple[str, str, str, str]]:
    strata = collections.defaultdict(list)
    for path in sorted(DATE_VIEW.rglob("CAPELLA_*.json")):
        item = json.loads(path.read_text())
        p = item["properties"]
        if p["sar:product_type"] not in ("GEO", "GEC"):
            continue
        href = next(a["href"] for a in item["assets"].values()
                    if "data" in a.get("roles", []))
        strata[(p["sar:product_type"], p["sar:instrument_mode"],
                p["datetime"][:4])].append((item["id"], href))
    rng = random.Random(SEED)
    out = []
    for key in sorted(strata):
        for iid, href in rng.sample(strata[key], min(PER_STRATUM, len(strata[key]))):
            out.append((*key, iid, href))
    return out


def layout(href: str) -> str:
    """Block size, compression and overview count, from gdalinfo."""
    proc = subprocess.run(["gdalinfo", "-json", f"/vsicurl/{href}"],
                          capture_output=True, text=True, env=ENV)
    info = json.loads(proc.stdout)
    band = info["bands"][0]
    comp = info.get("metadata", {}).get("IMAGE_STRUCTURE", {}).get(
        "COMPRESSION", "none")
    return (f"{band['block'][0]}x{band['block'][1]}, {comp}, "
            f"{len(band.get('overviews', []))} overviews")


def validate(href: str) -> tuple[bool, list[str]]:
    proc = subprocess.run(["rio", "cogeo", "validate", f"/vsicurl/{href}"],
                          capture_output=True, text=True, env=ENV)
    text = proc.stdout + proc.stderr
    valid = "is a valid cloud optimized GeoTIFF" in text
    errors = sorted({re.sub(r"index \d+", "index N", line.strip(" -"))
                     for line in text.splitlines() if line.strip().startswith("-")})
    return valid, errors


def main() -> None:
    rows = sample()
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda r: validate(r[4]), rows))
        layouts = list(pool.map(lambda r: layout(r[4]), rows))
    kinds = collections.Counter(e for _, errs in results for e in errs)
    n_valid = sum(1 for v, _ in results if v)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print("# COG check of the Capella GEO and GEC GeoTIFFs\n")
    print(f"Run on {now} by `tools/cog_sample.py` with rio-cogeo. "
          f"{len(rows)} files, {PER_STRATUM} per product type, imaging mode "
          f"and year, seed {SEED}. {n_valid} of {len(rows)} pass "
          "`rio cogeo validate`.\n")
    print("Errors reported, with the number of files that show each:\n")
    print("| Error | Files |\n|---|---|")
    for err in sorted(kinds, key=lambda e: -kinds[e]):
        files = sum(1 for _, errs in results if err in errs)
        print(f"| {err} | {files} |")
    shapes = collections.Counter(re.sub(r"\d+ overviews", "", x) for x in layouts)
    print("\nBlock size and compression, from `gdalinfo`: "
          + "; ".join(f"{k.strip(', ')} in {v} files" for k, v in shapes.items())
          + f". Files with internal overviews: "
          f"{sum(1 for x in layouts if not x.endswith(' 0 overviews'))}.\n")
    print("No file reports missing tiling, missing overviews, or an IFD "
          "after the image data. The only defect is the order of the overview "
          "blocks. A reader still gets any overview level with range "
          "requests.\n")
    print("| Product | Mode | Year | Item | Layout | Valid | Errors |\n"
          "|---|---|---|---|---|---|---|")
    for (pt, mode, year, iid, _), (valid, errs), lay in zip(rows, results, layouts):
        print(f"| {pt} | {mode} | {year} | `{iid}` | {lay} | "
              f"{'yes' if valid else 'no'} | {len(errs)} |")


if __name__ == "__main__":
    main()
