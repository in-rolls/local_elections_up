"""Locate differing women's seat flags in the pinned release."""

import argparse
import io
import sys
from pathlib import Path

import pandas as pd

from local_elections_up import paths
from local_elections_up.parse.gp_files import read_saved, read_source

RELEASE = "data/release/linkage/gp_head_election_records.parquet"
SHA256 = "bb8a0f22e7e8fd54592e158cca55dee2f8e2926f74473a4fd6687b5207442773"
KEY = ["election_gp_key", "election_year", "source_row_number"]


def differences(links, release, expected_count=None):
    old = release[release.election_year.isin([2005, 2010])]
    for frame in (links, old):
        if not frame.election_gp_key.is_unique or frame[KEY].isna().any().any():
            raise ValueError("Duplicate or missing record identity")
    rows = links.merge(old, on=KEY, validate="1:1", how="outer", indicator=True)
    if not rows["_merge"].eq("both").all():
        raise ValueError("Release and PDF links cover different source rows")
    flags = ["reserved_woman", "printed_reserved_woman"]
    if not rows.status.isin(["aligned", "combined", "reviewed", "review"]).all():
        raise ValueError("Unknown link status")
    if not rows.status.eq("review").equals(rows.printed_reserved_woman.isna()):
        raise ValueError("Link status conflicts with printed flag")
    if not (rows[flags].isna() | rows[flags].isin([0, 1])).all().all():
        raise ValueError("Nonbinary reservation flag")
    known = rows.dropna(subset=flags)
    if expected_count is not None and len(known) != expected_count:
        raise ValueError(f"Unexpected comparison count: {len(known)}")
    changed = known[known.reserved_woman.ne(known.printed_reserved_woman)]
    print(f"{len(changed)} differences in {len(known)} comparisons", file=sys.stderr)
    numbers = ["printed_serial", "printed_code"]
    columns = [*KEY, "pdf", "page", *numbers, "printed_category", *flags, "status"]
    return (
        changed[columns]
        .astype(dict.fromkeys(numbers + flags, int))
        .sort_values(KEY[1:])
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    data = read_source(paths.ROOT, RELEASE, SHA256)
    release = pd.read_parquet(io.BytesIO(data), columns=[*KEY, "reserved_woman"])
    source = args.source
    raw = read_saved(source, "links.parquet")
    changes = differences(pd.read_parquet(io.BytesIO(raw)), release, 97405)
    changes.to_csv(sys.stdout, index=False)


if __name__ == "__main__":
    main()
