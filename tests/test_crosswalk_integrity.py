"""Crosswalk key integrity and cross-wave geography harmonization checks."""

import pandas as pd

from local_elections_up import paths

ACTIVE = paths.ROOT / "data/manual/crosswalks/active"
LGD = paths.ROOT / "data/reference/lgd/lgd_up_block_gp.csv"
LINKAGE = paths.ROOT / "data/release/linkage"


def test_lgd_reference_gp_codes_are_unique():
    lgd = pd.read_csv(LGD)
    assert lgd["gp_code"].notna().all()
    assert lgd["gp_code"].is_unique


def test_block_crosswalks_are_unique_and_valid_in_lgd():
    lgd_blocks = set(pd.read_csv(LGD)["block_code"].astype(str))

    historical = pd.read_csv(ACTIVE / "up_block_xwalk.csv")
    assert not historical.duplicated(["elex_district", "elex_block"]).any()
    assert historical["lgd_block_code"].astype(str).isin(lgd_blocks).all()

    xwalk_2021 = pd.read_csv(
        ACTIVE / "up_2021_block_xwalk.csv", dtype="string", keep_default_na=False
    )
    approved = xwalk_2021.loc[xwalk_2021["status"].eq("approved")]
    assert not approved.duplicated(
        ["election_year", "election_district_std_raw", "election_block_std_raw"]
    ).any()
    assert not approved.duplicated(["election_year", "lgd_block_code"]).any()
    assert approved["lgd_block_code"].astype(str).isin(lgd_blocks).all()


def test_alias_tables_have_unique_keys_and_nonempty_targets():
    districts = pd.read_csv(
        ACTIVE / "up_district_name_aliases.csv", dtype="string", keep_default_na=False
    )
    approved_d = districts.loc[districts["status"].eq("approved")]
    assert approved_d["district_name_eng_raw"].is_unique
    assert (approved_d["district_name_eng_canonical"].str.strip() != "").all()

    blocks = pd.read_csv(
        ACTIVE / "up_block_name_aliases.csv", dtype="string", keep_default_na=False
    )
    approved_b = blocks.loc[blocks["status"].eq("approved")]
    assert not approved_b.duplicated(
        ["district_name_canonical", "block_name_eng_raw"]
    ).any()
    assert (approved_b["block_name_eng_canonical"].str.strip() != "").all()


def test_published_panels_have_harmonized_canonical_geography():
    deprecated_districts = {"Ramabai Nagar", "Allahabad", "Faizabad", "Rae bareli"}
    for y1, y2 in ((2005, 2010), (2010, 2015), (2015, 2021)):
        panel = pd.read_parquet(LINKAGE / f"gp_panel_{y1}_{y2}.parquet")
        for year in (y1, y2):
            districts = set(panel[f"district_name_canonical_{year}"].dropna())
            assert deprecated_districts.isdisjoint(districts)
        assert (
            panel[f"district_name_canonical_{y1}"]
            .eq(panel[f"district_name_canonical_{y2}"])
            .all()
        )
        assert (
            panel[f"block_name_canonical_{y1}"]
            .eq(panel[f"block_name_canonical_{y2}"])
            .all()
        )
