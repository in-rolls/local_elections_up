"""Link saved PDF rows to legacy CSV records without reopening PDFs."""

import argparse
import csv
import hashlib
import io
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from local_elections_up import paths
from local_elections_up.parse.gp_files import (
    CATALOG,
    digest,
    digits,
    publish,
    read_saved,
    read_source,
)


def legacy_rows(manifest):
    legacy = []
    for line in manifest.read_text().splitlines():
        sha, path = line.split()
        if not path.endswith(".csv"):
            raise ValueError(f"Expected CSV: {path}")
        year = int(path.split("/")[2])
        data = read_source(paths.ROOT, path, sha)
        for i, row in enumerate(
            csv.DictReader(io.StringIO(data.decode("utf-8-sig"))), 1
        ):
            legacy.append(
                dict(
                    year=year,
                    row=i,
                    pdf=row.get("original_filename", "g_pradhan.pdf"),
                    page=int(row["page"]) + (year == 2010),
                    order=digits(row["order"]),
                    stored_serial=digits(row["sr_no"]),
                    stored_code=digits(row["gp_code"]),
                    combined=row.get("sr_gp_combo", ""),
                )
            )
    return legacy


def link(printed, legacy, review):
    """Keep printed locations separate from the one-based legacy row ID."""
    groups = defaultdict(list)
    originals = defaultdict(list)
    for p in printed:
        groups[p["pdf"], p["page"]].append(p)
    for r in legacy:
        originals[r["pdf"], r["page"]].append(r)
    candidates = {}
    for key, rows in originals.items():
        page = groups[key]
        by_serial = {p["serial"]: p for p in page}
        if len(by_serial) != len(page):
            raise ValueError(f"Ambiguous printed serial on {key}")
        ordered = sorted(rows, key=lambda r: r["order"] or 0)
        balanced = (
            all(r["order"] is not None for r in rows)
            and len(page) == len(rows)
            and len({r["order"] for r in rows}) == len(rows)
        )
        for i, r in enumerate(ordered):
            rid = r["year"], r["row"]
            if rid in review:
                item = review[rid]
                p = by_serial[int(item["serial"])]
                if (
                    item["pdf"] != key[0]
                    or int(item["page"]) != key[1]
                    or int(item["code"]) != p["code"]
                    or int(item["reserved_woman"]) != p["reserved_woman"]
                ):
                    raise ValueError(f"Reviewed source changed for {rid}")
                candidates[rid] = (p, "reviewed")
                continue
            if not balanced:
                continue
            p = page[i]
            if (
                p["reserved_woman"] is None
                or not p["name_encoded"]
                or p["code"] is None
            ):
                continue
            same = (r["stored_serial"], r["stored_code"]) == (p["serial"], p["code"])
            if r["year"] == 2010:
                tokens = r["combined"].split()
                if not tokens or digits(tokens[0]) != p["serial"]:
                    continue
                second = digits(tokens[1]) if len(tokens) > 1 else None
                if second is not None and second != p["code"]:
                    continue
                if not same and second != p["code"]:
                    continue
            elif not same:
                continue
            candidates[rid] = (p, "aligned" if same else "combined")
    used = Counter((p["pdf"], p["page"], p["serial"]) for p, _ in candidates.values())
    output = []
    for r in legacy:
        rid = r["year"], r["row"]
        p, status = candidates.get(rid, ({}, "review"))
        if p and used[p["pdf"], p["page"], p["serial"]] != 1:
            if status == "reviewed":
                raise ValueError(f"Duplicate reviewed target for {rid}")
            p, status = {}, "review"
        output.append(
            dict(
                election_year=r["year"],
                source_row_number=r["row"],
                election_gp_key=f"up{r['year']}__row{r['row']}",
                pdf=r["pdf"],
                page=r["page"],
                stored_serial=r["stored_serial"],
                stored_code=r["stored_code"],
                printed_serial=p.get("serial"),
                printed_code=p.get("code"),
                printed_category=p.get("category"),
                printed_reserved_woman=p.get("reserved_woman"),
                status=status,
            )
        )
    if not review.keys() <= candidates.keys():
        raise ValueError("Missing reviewed record")
    return output


def build(source, output):
    if output.exists():
        raise FileExistsError(f"Choose a fresh destination: {output}")
    data = read_saved(source, "printed.parquet")
    printed = pq.read_table(io.BytesIO(data)).to_pylist()
    manifest = CATALOG / "legacy_gp.sha256"
    legacy = legacy_rows(manifest)
    with (CATALOG / "printed_gp_review.csv").open() as f:
        entries = list(csv.DictReader(f))
    review = {(int(t["year"]), int(t["row"])): t for t in entries}
    if len(review) != len(entries):
        raise ValueError("Duplicate review")
    links = link(printed, legacy, review)
    if Counter(r["year"] for r in legacy) != {2005: 51872, 2010: 51861}:
        raise ValueError("Legacy input row count changed")
    if len({r["election_gp_key"] for r in links}) != len(legacy):
        raise ValueError("Duplicate election key")
    summary = {
        "printed.parquet": hashlib.sha256(data).hexdigest(),
        "inputs": digest(manifest),
        "review": digest(CATALOG / "printed_gp_review.csv"),
    }
    for year in (2005, 2010):
        summary[str(year)] = Counter(
            r["status"] for r in links if r["election_year"] == year
        )
    publish(output, "links.parquet", links, summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.output)


if __name__ == "__main__":
    main()
