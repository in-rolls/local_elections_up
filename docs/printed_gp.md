# Reading GP head results from the 2005 and 2010 PDFs

A Gram Panchayat (GP) can have a local code that differs from its position
in a block. In [gpp_1101.pdf](../data/raw/2010/pradhan/gpp_1101.pdf),
page 34, serial 780 has code **45**. The sequence skips 37 and 42, so counting
rows gives **43**. The earlier CSV retained 45. Commit
[4c672b3](https://github.com/in-rolls/local_elections_up/commit/4c672b3)
replaced codes with consecutive positions. The 2005 serial discrepancies
already occur in the earliest CSV examined. Their precise origin remains open.

Seat reservation is a separate field. In
[gpp_1102.pdf](../data/raw/2010/pradhan/gpp_1102.pdf), page 4, serial 93,
महिला (woman) is the GP name. The seat says अनारक्षित (unreserved).
A search across the row would get the flag wrong. Conversely, the
[2005 book](../data/raw/2005/g_pradhan.pdf) on page 42 lists serials 71
and 73 as अनुसूचित जाति - महिला (Scheduled Caste, woman). Both release
flags are zero. Long names can also run into the seat column.

## Reproduce the comparison

Install Poppler with pdftotext on PATH. This run used 26.03.0.
From the repository root, use a fresh output directory.

```sh
make sync
.venv/bin/python -m unittest discover -s tests -p test_printed_gp.py
make printed-gp
make match-printed-gp
make check-printed-gp
```

1. **Read the PDFs.** `make printed-gp` uses only the [73 PDFs](../data/manual/catalogs/printed_gp.sha256)
   and the seat vocabulary. It writes `printed.parquet` and a summary in
   `data/extracted/gp_pdf_rows/` (override with `PRINTED_OUT`). Stop here
   for a transcription independent of historical records and manual links.
2. **Match records.** `make match-printed-gp` verifies the saved table against
   its summary, reads [two CSVs](../data/manual/catalogs/legacy_gp.sha256)
   and the manual mappings, and writes `links.parquet` and a separate summary
   in `data/extracted/gp_pdf_links/` (override with `MATCH_OUT`). To try a
   different matching rule, reuse the same `PRINTED_OUT` and choose a fresh
   `MATCH_OUT`. This step never opens a PDF.
3. **Compare with the release.** `make check-printed-gp` uses the same
   `MATCH_OUT`, verifies the links and pinned release hashes, and requires
   a one-to-one match on election key, year and source row. It checks that
   97,405 flags are comparable and compares the CSV byte for byte with the
   [review list](printed_gp_flags.csv) before publishing `flags.csv`.
   A new release or changed coverage requires review of that baseline.

Each stage runs explicitly. A sparse checkout reads missing tracked inputs
from Git at HEAD, which may fetch blobs. Saved stage outputs must exist locally.

## What to use

The published tables stay unchanged.

* `printed.parquet` contains 51,955 rows in 2005 and 51,899 in 2010.
  Identify a printed row by PDF, one-based page and serial. The parser
  reads the seat at its column boundary using a [fixed vocabulary](../data/manual/catalogs/printed_gp_labels.json).
  It recovered 300 labels from individual character positions when word
  boundaries failed. Twelve labels in 2005 and 17 in 2010 remain unknown.
  The encoded name is PDF text, unsuitable for direct name matching.
* `links.parquet` preserves all 103,733 CSV records. Join on
  `election_gp_key` within these two years with a one-to-one check.
  The one-based CSV row supplies the key. Keep stored and printed numbers
  separate. Read the category together with `printed_reserved_woman` since
  an SC, ST or OBC seat can also be reserved for women.
* `summary.json` records hashes, Poppler version and counts by method.
  `flags.csv` contains differences where both flags are known.

| Link status | 2005 | 2010 | Evidence |
|---|---:|---:|---|
| aligned | 49,027 | 47,039 | Page counts, position, serial and code agree |
| combined | 0 | 2,041 | Page counts and position agree and the original combined field confirms both printed numbers |
| reviewed | 26 | 17 | A [manual mapping](../data/manual/catalogs/printed_gp_review.csv) identifies the serial and checks the code and flag |
| review | 2,819 | 2,764 | Link withheld, printed fields left blank |

Automatic matching requires a complete, unique order within the page.
The 2010 CSV counts pages from zero. The parser adds one and checks
the combined field for conflicting numbers even on aligned links.
No two links can use the same printed row. The 43 manual mappings
include 42 number discrepancies and two flag discrepancies, with one
overlap (2005, page 723, serial 637). They served to develop the rules
and cannot measure accuracy on new cases.

Of 98,150 links, 745 lack a release flag. Among 97,405 comparable flags,
88 change from zero to one and 31 from one to zero. Of these 119 differences,
118 are in 2005. Five PDF rows were visually checked against the release
(2005 pages 42 serials 71 and 73, 723 serial 637, 901 serial 335,
and 2010 page 4 serial 93 above). The remaining 114 need review.
Matching numbers can still conceal an incorrect identity. The comparison
cannot estimate an error rate for the unlinked records.
