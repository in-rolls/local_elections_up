# Data

Published tables are in [`release/`](release/). Start with the [catalog](release/CATALOG.md): every published table with its rows, election years, row unit and validation status. The [dictionary](release/DICTIONARY.md) lists columns and types; [MANIFEST.json](release/MANIFEST.json) and [CHECKSUMS.sha256](release/CHECKSUMS.sha256) pin every table's bytes and the code and inputs that built it.

## Layout

Each election has a folder holding that election's tables, named `<office>_<record kind>.parquet`. Rural panchayat elections are 2005, 2010, 2015 and 2021; urban local-body elections are 2006, 2012, 2017 and 2023. Samiti heads and deputies chosen indirectly in 2006 sit with the 2005 election they followed. Ballia's reservation history lists every cycle from 1995, so its rows appear in each cycle's reservation table, including `1995/` and `2000/`.

| Folder | Contents |
| --- | --- |
| `release/<year>/` | Winner lists, candidate records, elected or reported officials, and seat reservations for that election |
| `release/linkage/` | Products derived across elections: harmonized GP-head records, adjacent and four-election links, wide panels, the historical LGD bridge, and the two Weaver preparations |
| `raw/<year>/` | Source PDFs, zips and the notebook-era CSVs, by the year they describe |
| `manual/catalogs/` | Source registry, label dictionaries and column definitions |
| `manual/crosswalks/` | Reviewed geographic matches and corrections |
| `reference/` | Attributed outside sources (LGD, Weaver, a 2005/2010 reservation-with-Census file) and review images |
| `extracted/` | Saved extraction outputs the build reads |
| `build/` | Enriched GP preparations, transliterations, and the git-ignored build area `build/release/` that the release is published from |
| `collections/` | Harvested SEC, district and media captures, one folder per collection. The parsed tables and source documents the build reads are committed; the remaining captures (about 4.3 GB) are in the `source-evidence-2026-09-19` release, restored by `make fetch-sources` |
| `raw/research_bundles/` | Research bundles of source documents |
| `search_log/` | Research leads; none enters the release unless registered |
| `checks/` | Reconciliation of the office build against the pooled repository |

GP heads have two representations, and both are published because each holds values the other lacks. `gram_panchayat_head_winner_list` (2005, 2010, 2015) is the SEC winner list as received, apart from contact fields, with its English labels. `gram_panchayat_head_declared_winner` (2005–2021) is the office build's observation of the same winners, with record IDs, per-row source hashes, decoded reservation and quality flags. 2021 winners are also marked among `gram_panchayat_head_candidate_record`.

Provenance columns that name `data/build/release/…` point into the build area; the [relocation ledger](manual/catalogs/relocations.json) gives each such file's published location.

The build follows **source bytes → saved extraction → registered transformation → build area → published tables**. `make data` rebuilds the build area and publishes it. A candidate row, a reported winner, a reservation statement and a geographic link have different units; check the catalog before counting or joining them.

## Interpreting the tables

The [catalog](CATALOG.md) is generated from the actual tables. The [dictionary](DICTIONARY.md) lists their columns and types. Office tables in the year folders (every table except the GP-head winner lists and 2021 candidates) are provisional source observations; `assignment_usable=false` means they are not certified reservation assignments. A passed checksum or parser check does not change that status.

Office tables separate candidates, winner-list records, reported/elected officials, and seat reservations. Alternative sources are retained rather than counted as additional seats. The manifest records source collection, year, input and output counts, quality flags, and source-copy consolidation. Exactly duplicated statewide head lists are exported once, with all original filenames retained.

Every office record has a release `record_id`, collection and original observation ID, parent artifact hash and row, and source locator where available. `source_document_hash_basis` distinguishes stored bytes, gzip payloads, and archive members. `source_path_resolution_status=hash_verified` verifies the bytes, not the correctness of the source's claim. `source_document_role=derived_intermediate` identifies weaker lineage. Unknown HTTP provenance remains flagged.

In 2015, eight stated seat labels decode to general/SC/ST/OBC and women/non-women reservation. Candidate category is a separate field. `सविरोध` and `निर्विरोध` describe contested and unopposed winners. In 2021, multiple winner markers set `winner_markers_conflict`; affected office records have `is_winner=null`, and the GP table has `winner_woman=null`. The 2021 candidate table flags all 25 candidates in the disputed group and leaves both `elected_sarpanch_name` and `elected_sarpanch_name_eng` null. The pinned historical preparation repeated the first marked name. Both original markers and candidate names remain available. A winner-marked record is not necessarily a resolved winner.

Phone numbers and unknown-header columns are excluded from analytical releases. Original bytes remain in the evidence archive. Legacy-font encoded fields and uncertain Unicode readings are not interchangeable with reviewed names.

## Harmonized GP-head records


`linkage/gp_head_election_records.parquet` is the standardized source-record table, derived from the per-year GP-head tables.
It has one row per elected gram panchayat seat in 2005, 2010, and 2015 and one
row per declared winner in 2021. It preserves 212,525 source rows; it does not
silently select one row when normalized place names collide.

## Keys and provenance

| Column | Meaning |
| --- | --- |
| `election_gp_key` | Unique release key: the 2021 candidate ID or a source-file row key for earlier waves. |
| `election_year` | Election year. |
| `source_file` | Published source Parquet from which the row was derived. |
| `source_row_number` | One-indexed row number in that source file. For 2021 this is the candidate-file row before winner filtering. |
| `source_record_id` | Source candidate ID in 2021; missing in earlier files. |
| `gp_number_raw` | Source GP code/serial. It is not unique outside its source context and is never used alone as a join key. |

## Names and linking

The `*_hindi` and `*_eng_raw` columns preserve source values. The canonical
`district_name_eng`, `block_name_eng`, and `gp_name_eng` fields apply only the
reviewed crosswalks under `data/manual/crosswalks/active/`. The `*_std_raw` fields
normalize source names; the `*_std` fields normalize canonical names. Both use
ASCII lowercase text with punctuation removed and whitespace collapsed.

`district_name_alias_used`, `block_xwalk_used`, `block_name_alias_used`, and
`name_override_used` expose every correction on the released row.
`lgd_block_code` is populated for every 2021 block using a one-to-one reviewed
crosswalk. The crosswalk requires a unique best official block within a reviewed
district, at least two exact normalized GP-name overlaps, and an overlap margin
of at least two over the runner-up. The two mappings with fewer than four
overlaps were inspected manually.

`lgd_gp_code`, `lgd_gp_name`, `lgd_gp_link_method`, and `lgd_gp_link_score`
record the accepted 2021 election-to-LGD GP linkage. Exact normalized names are
accepted deterministically within reviewed blocks. Nonexact names use preclink's
Jaro-Winkler scoring and one-to-one Hungarian assignment within block, with a
candidate margin of at least 0.05. Only scores above 0.90 enter the active
crosswalk. A stratified clerical sample found 75 of 75 accepted-threshold links
to be matches; six uncertain cases occurred in the lower-score band, which
remains in the audit queue. `lgd_gp_linked` never treats an unlinked row as a
zero or as a match.

`normalized_name_key` joins district, block, and GP normalized names within an
election year. `normalized_name_key_n` reports its multiplicity.
`link_eligible` is true only when all three components exist and the key occurs
once. A false value is a review flag, not a dropped observation. Every flagged
row is published in
`manual/crosswalks/audit/up_gp_elections_link_exceptions.csv`.

## Election variables

| Column | Meaning |
| --- | --- |
| `reserved_raw`, `reserved_raw_english` | Source seat-reservation labels. |
| `reserved_caste` | `general`, `obc`, `sc`, `st`, or `unknown`. |
| `reserved_woman` | 1 for a women-reserved seat, 0 for a known non-women-reserved seat, and missing for unknown source labels. |
| `pradhan_name_hindi`, `pradhan_name_eng_raw` | Elected pradhan's name. |
| `winner_woman_raw` | Cleaned source sex label. |
| `winner_woman` | 1 for `महिला`, 0 for `पुरुष`, and missing for every other value. |
| `result_status_hindi` | Contested/unopposed in 2015 and winner in 2021; unavailable in 2005 and 2010. |

Run `make data-gp` to rebuild this table and its audits. Run `make check` to lint,
check row counts and source-record relationships, and verify every published Parquet
checksum.

## Historical LGD bridge

`linkage/gp_lgd_bridge.parquet` supplies the geographic projection formerly prepared
by `quota_raj`, without SHRUG or Census outcomes. Its source vintage, input
hashes and matching-method attribution are recorded in
`data/reference/lgd/SOURCES.json`. The base mapping uses 2005–2010 linked records
with known reservation in both waves. Each projection retains the reference
panel's known-reservation eligibility; these exclusions are explicit and do
not change the underlying published election panels.

Join on **`panel` and `anchor_key`**. `anchor_key` is the stable `key_2010` for
panels containing 2010, and `key_2015` for `2015_2021`. The source `key_YEAR`
columns and `source_panel_row` are also retained. `mapping_anchor_key` identifies
the 2010 record supplying a matched LGD assignment. Geographic propagation
follows the reference's English district/block/GP names; ambiguous names remain
unmatched, and an unmatched GP carries missing block and GP match fields. The
bridge is unique on `panel` and `anchor_key`, not on `lgd_gp_code`.

| Panel | Rows | Matched to LGD |
|---|---:|---:|
| 2005–2010 | 41,890 | 32,612 |
| 2010–2015 | 39,529 | 27,748 |
| 2015–2021 | 46,514 | 18,018 |
| 2005–2010–2015–2021 | 29,253 | 24,188 |

The matcher restricts GP candidates to reviewed LGD blocks, excludes urban
labels, and uses exact matches followed by unique Jaro matches at distance
at most 0.20. It rejects tied best candidates and resolves destination collisions
within each historical election district/block label. A `unique` value in
`match_confidence` describes that candidate comparison; it does not assert that
an LGD code appears once in the bridge. The retained reference map has ten LGD GP
codes assigned to two 2005–2010 anchors each, all where the reviewed `Seekhar` and
`Seeti` historical labels map to LGD block 1993 (`Shikhar`). Later panels can
retain only one of those historical anchors. Numbers present on both sides must
agree, including Devanagari digits; Hindi vowel marks remain intact. Missing
numeral information retains the reference behavior and does not itself reject a
match.

`make data-lgd` verifies the pinned inputs and rebuilds
the bridge, release metadata and sensitivity tables. `make data-lgd` also
rebuilds the upstream election panels. Tests run with
`make verify`.

The full-linked-panel alternative changes 763 shared **panel-anchor rows**
(752 distinct election anchor keys): 740 gain a match and 23 lose one. No
previously matched destination is reassigned. Changes by panel are 8, 472, 278
and 5 in the order above. These alternatives remain in the sensitivity audit;
adopting broader coverage requires a linkage decision, rather than treating
it as an unchanged data handoff.

Two source-supported inherited identities have `mapping_review_id` populated;
they project to five panel-anchor rows and use `gp_match_type = "reviewed"`.
All reported distances use the current vowel-preserving comparison. The old
scores are retained only as evidence in the review crosswalk. See
`data/reference/lgd/README.md`; source names remain unchanged.
