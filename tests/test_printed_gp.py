"""Regression checks for seat categories and printed number gaps."""

import unittest
import xml.etree.ElementTree as ET

from local_elections_up.parse.printed_gp import LABELS, link, page_rows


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
