"""Regression checks for seat categories and printed number gaps."""

import unittest
import xml.etree.ElementTree as ET

from local_elections_up.parse.match_printed_gp import link
from local_elections_up.parse.printed_gp import LABELS, page_rows


def record():
    return dict(
        year=2010,
        row=1,
        pdf="gpp_1101.pdf",
        page=34,
        order=22958,
        stored_serial=780,
        stored_code=43,
        combined="780 45",
    )


def target():
    return dict(
        pdf="gpp_1101.pdf",
        page=34,
        serial=780,
        code=45,
        name_encoded="town",
        reserved_woman=False,
        category="obc",
    )


class PrintedGPTest(unittest.TestCase):
    def test_missing_codes_are_not_closed_up(self):
        x = link([target()], [record()], {})[0]
        self.assertEqual(x["printed_code"], 45)
        self.assertEqual(x["stored_code"], 43)
        self.assertIs(x["printed_reserved_woman"], False)

    def test_disagreement_requires_review(self):
        for bad in ("779 45", "780 43", "780"):
            x = link([target()], [dict(record(), combined=bad)], {})[0]
            self.assertEqual(x["status"], "review")
            self.assertIsNone(x["printed_code"])
            self.assertIsNone(x["printed_reserved_woman"])

    def test_page_count_drift(self):
        rows = [dict(target(), serial=779), target()]
        self.assertEqual(link(rows, [record()], {})[0]["status"], "review")

    def test_review_is_checked_against_pdf(self):
        checked = {
            (2010, 1): dict(
                pdf="gpp_1101.pdf", page=34, serial=780, code=45, reserved_woman=1
            )
        }
        with self.assertRaises(ValueError):
            link([target()], [record()], checked)

    def test_winner_sex_does_not_enter_seat_column(self):
        page = ET.Element("page")

        def add(x, right, text):
            ET.SubElement(
                page, "word", xMin=str(x), xMax=str(right), yMin="140"
            ).text = text

        add(40, 55.5, "397")
        add(66, 76.4, "37")
        add(86, 103, "Basti")
        add(160, 205, next(k for k, v in LABELS.items() if v == ["obc", False]))
        add(420, 460, next(k for k, v in LABELS.items() if v == ["women", True]))
        (row,) = page_rows(page, 2010, lambda: [])
        self.assertIs(row["reserved_woman"], False)

    def test_unknown_label_is_missing(self):
        page = ET.fromstring(
            '<page><word xMin="40" xMax="55.5" yMin="140">1</word></page>'
        )
        (row,) = page_rows(page, 2010, lambda: [])
        self.assertIsNone(row["reserved_woman"])

    def test_name_overprinting_a_seat(self):
        from local_elections_up.parse.printed_gp import glyph_cells

        label = next(k for k, v in LABELS.items() if v == ["sc", True])
        chars = [
            dict(text="town", top=100, x0=114),
            dict(text="X", top=100, x0=186.1),
            dict(text=label[0], top=100, x0=186),
            dict(text=label[1:], top=100, x0=190),
            dict(text="winner", top=100, x0=282),
        ]
        self.assertEqual(glyph_cells(chars, 2005, 100), ("townX", label))

    def test_2005_shift_cannot_be_fixed_by_position(self):
        old = dict(record(), year=2005)
        self.assertEqual(link([target()], [old], {})[0]["status"], "review")

    def test_missing_page_order_is_not_evidence(self):
        row = dict(record(), order=None)
        self.assertEqual(link([target()], [row], {})[0]["status"], "review")

    def test_cannot_drop_an_agreement_from_the_denominator(self):
        import pandas as pd

        from local_elections_up.parse.compare_printed_gp import KEY, differences

        links = pd.DataFrame(link([target()], [record()], {}))
        release = links[KEY].assign(reserved_woman=0)
        links["printed_reserved_woman"] = None
        with self.assertRaisesRegex(ValueError, "status"):
            differences(links, release)

    def test_withheld_flag_cannot_enter_comparison(self):
        import pandas as pd

        from local_elections_up.parse.compare_printed_gp import KEY, differences

        links = pd.DataFrame(link([target()], [record()], {}))
        release = links[KEY].assign(reserved_woman=1)
        links.loc[0, "status"] = "review"
        with self.assertRaisesRegex(ValueError, "status"):
            differences(links, release)

    def test_comparison_counts_agreements_and_rejects_lost_links(self):
        import pandas as pd

        from local_elections_up.parse.compare_printed_gp import KEY, differences

        links = pd.DataFrame(link([target()], [record()], {}))
        release = links[KEY].assign(reserved_woman=0)
        self.assertTrue(differences(links, release, expected_count=1).empty)
        withheld = pd.DataFrame(link([], [record()], {}))
        with self.assertRaisesRegex(ValueError, "comparison count"):
            differences(withheld, release, expected_count=1)
        with self.assertRaisesRegex(ValueError, "different source rows"):
            differences(links, release.assign(source_row_number=2))

    def test_corrupt_saved_rows_fail_before_matching(self):
        import tempfile
        from pathlib import Path

        from local_elections_up.parse.match_printed_gp import build

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / "summary.json").write_text('{"printed.parquet":"invalid"}')
            (source / "printed.parquet").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Source hash changed"):
                build(source, source / "matches")
            self.assertFalse((source / "matches").exists())

    def test_missing_saved_rows_never_fall_back_to_git(self):
        import tempfile
        from pathlib import Path

        from local_elections_up.parse.gp_files import read_saved

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            (source / "summary.json").write_text('{"printed.parquet":"invalid"}')
            with self.assertRaises(FileNotFoundError):
                read_saved(source, "printed.parquet")
