"""Extract UP GP seat categories and numbers independently of the legacy CSVs."""

import argparse
import io
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import pdfplumber

from local_elections_up import paths
from local_elections_up.parse.gp_files import (
    CATALOG,
    digest,
    digits,
    publish,
    read_source,
)

# The PDFs embed custom fonts without Unicode maps. These are the Poppler
# text-layer tokens for the seat column only, verified against rendered pages.
LABELS = json.loads((CATALOG / "printed_gp_labels.json").read_text())


def glyph_cells(chars, year, y):
    # Poppler sometimes combines the last word of a long name and the
    # beginning of the category. Re-read glyphs at their physical positions.
    start, split, end = (113, 185, 280) if year == 2005 else (85, 159, 259)
    line = [c for c in chars if abs(c["top"] - y) < 4]

    def cell(a, b):
        return "".join(c["text"] for c in line if a <= c["x0"] < b).replace(" ", "")

    # Some names overprint the seat column. The label restarts at the
    # fixed left edge (186 or 160 points) in PDF drawing order.
    candidates = []
    for i, char in enumerate(line):
        if abs(char["x0"] - split - 1) > 0.2:
            continue
        tail = "".join(c["text"] for c in line[i:] if split <= c["x0"] < end).replace(
            " ", ""
        )
        if re.sub("æ+", "æ", tail) in LABELS:
            prefix = "".join(c["text"] for c in line[:i] if start <= c["x0"] < end)
            candidates.append((prefix.replace(" ", ""), tail))
    if len(candidates) == 1:
        return candidates[0]
    return cell(start, split), cell(split, end)


def page_rows(page, year, glyphs):
    old = year == 2005
    # Right-aligned numbers can be one to four digits wide.
    end = 61.4 if old else 55.5
    code_end = 93.6 if old else 76.4
    name_start, seat_start, seat_end = (113, 185, 280) if old else (85, 159, 259)
    bands = defaultdict(list)
    starts = []
    district = []
    for w in page.findall(".//{*}word"):
        x, right, y = (float(w.get(k)) for k in ("xMin", "xMax", "yMin"))
        text = w.text or ""
        if abs(x - 114) < 1 and abs(y - 54) < 2 and re.fullmatch("[0-9]{4}", text):
            district.append(text)
        if abs(right - end) < 1 and digits(text) is not None:
            starts.append((y, int(text)))
        bands[round(y / 8)].append((x, right, text, y))
    for y, serial in sorted(starts):
        band = round(y / 8)
        line = sorted(
            (x, r, t)
            for j in range(band - 1, band + 2)
            for x, r, t, h in bands[j]
            if abs(h - y) < 4
        )
        code = [t for _, r, t in line if abs(r - code_end) < 1]
        name = "".join(t for x, _, t in line if name_start <= x < seat_start)
        raw = "".join(t for x, _, t in line if seat_start <= x < seat_end)
        method = "column"
        key = re.sub("æ+", "æ", raw)
        if key not in LABELS:
            name, raw = glyph_cells(glyphs(), year, y)
            key = re.sub("æ+", "æ", raw)
            method = "glyphs" if key in LABELS else "unknown"
        label, flag = LABELS.get(key, (None, None))
        yield dict(
            district=district[0] if len(district) == 1 else None,
            top=y,
            serial=serial,
            code=digits(code[0]) if len(code) == 1 else None,
            name_encoded=name,
            seat_encoded=raw,
            method=method,
            category=label,
            reserved_woman=flag,
        )


def pdf_rows(data, path, year):
    # Parse one document at a time, with bounded XML memory for the 2005 book.
    with tempfile.TemporaryFile() as xml, pdfplumber.open(io.BytesIO(data)) as pdf:
        subprocess.run(
            ["pdftotext", "-bbox", "-", "-"], input=data, stdout=xml, check=True
        )
        xml.seek(0)
        number = 0
        for _, page in ET.iterparse(xml, events=("end",)):
            if page.tag.endswith("}page"):
                number += 1

                def glyphs(n=number):
                    return pdf.pages[n - 1].chars

                for i, row in enumerate(page_rows(page, year, glyphs), 1):
                    yield dict(
                        year=year, pdf=Path(path).name, page=number, line=i, **row
                    )
                page.clear()
        if not number:
            raise ValueError(f"No PDF pages: {path}")


def build(output):
    if output.exists():
        raise FileExistsError(f"Choose a fresh destination: {output}")
    manifest = CATALOG / "printed_gp.sha256"
    printed = []
    for line in manifest.read_text().splitlines():
        sha, path = line.split()
        if not path.endswith(".pdf"):
            raise ValueError(f"Expected PDF: {path}")
        data = read_source(paths.ROOT, path, sha)
        printed.extend(pdf_rows(data, path, int(path.split("/")[2])))
    if Counter(r["year"] for r in printed) != {2005: 51955, 2010: 51899}:
        raise ValueError("Unexpected PDF row count")
    summary = {
        "inputs": digest(manifest),
        "labels": digest(CATALOG / "printed_gp_labels.json"),
        "poppler": subprocess.run(
            ["pdftotext", "-v"], capture_output=True, text=True, check=True
        ).stderr.splitlines()[0],
    }
    if any(r["district"] is None or r["code"] is None for r in printed):
        raise ValueError("Missing printed identifier")
    if len({(r["pdf"], r["page"], r["serial"]) for r in printed}) != len(printed):
        raise ValueError("Duplicate printed row")
    for year in (2005, 2010):
        summary[str(year)] = Counter(r["method"] for r in printed if r["year"] == year)
    publish(output, "printed.parquet", printed, summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
