"""The historical carried names must not decide a disputed 2021 election."""

import pandas as pd

from local_elections_up import paths


def test_candidate_winner_conflicts():
    path = paths.ROOT / "data/release/2021/gram_panchayat_head_candidate_record.parquet"
    names = ["elected_sarpanch_name", "elected_sarpanch_name_eng"]
    data = pd.read_parquet(
        path, columns=["key", "result", "candidate", "winner_markers_conflict", *names]
    )
    winners = data.loc[data.result.eq("विजेता")]
    disputed = data.key.isin(winners.key[winners.key.duplicated()])
    assert disputed.sum() == 25
    assert data.winner_markers_conflict.equals(disputed)
    assert data.loc[disputed, names].isna().all().all()
    sole = winners.drop_duplicates("key", keep=False).set_index("key").candidate
    assert data.elected_sarpanch_name.equals(data.key.map(sole))
