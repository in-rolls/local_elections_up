"""Extract UP GP seat categories and numbers independently of the legacy CSVs."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import pdfplumber
import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_up import paths

# The PDFs embed custom fonts without Unicode maps. These are the Poppler
# text-layer tokens for the seat column only, verified against rendered pages.
CATALOG = paths.ROOT / "data/manual/catalogs"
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


def read_source(root, path, expected):
    file = root / path
    data = (
        file.read_bytes()
        if file.is_file()
        else subprocess.check_output(["git", "-C", root, "show", "HEAD:" + path])
    )
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Source hash changed: {path}")
    return data


def digits(text):
    return int(text) if re.fullmatch("[0-9]+", text) else None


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


def extract(root):
    sources = (root / "data/manual/catalogs/printed_gp.sha256").read_text().splitlines()
    printed = []
    legacy = []
    for line in sources:
        sha, path = line.split()
        year = int(path.split("/")[2])
        data = read_source(root, path, sha)
        if path.endswith(".pdf"):
            printed.extend(pdf_rows(data, path, year))
        else:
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
    return printed, legacy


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
        ordered = sorted(rows, key=lambda r: r["order"])
        balanced = len(page) == len(rows) and len({r["order"] for r in rows}) == len(
            rows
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


def build(output):
    if output.exists():
        raise FileExistsError(f"Choose a fresh destination: {output}")
    printed, legacy = extract(paths.ROOT)
    with (CATALOG / "printed_gp_review.csv").open() as f:
        entries = list(csv.DictReader(f))
    review = {(int(t["year"]), int(t["row"])): t for t in entries}
    if len(review) != len(entries):
        raise ValueError("Duplicate review")
    links = link(printed, legacy, review)
    if Counter(r["year"] for r in legacy) != {2005: 51872, 2010: 51861}:
        raise ValueError("Legacy input row count changed")
    if Counter(r["year"] for r in printed) != {2005: 51955, 2010: 51899}:
        raise ValueError("Unexpected PDF row count")
    summary = {
        "inputs": hashlib.sha256(
            (CATALOG / "printed_gp.sha256").read_bytes()
        ).hexdigest(),
        "poppler": subprocess.run(
            ["pdftotext", "-v"], capture_output=True, text=True, check=True
        ).stderr.splitlines()[0],
    }
    if len({r["election_gp_key"] for r in links}) != len(legacy):
        raise ValueError("Duplicate election key")
    if any(r["district"] is None or r["code"] is None for r in printed):
        raise ValueError("Missing printed identifier")
    if len({(r["pdf"], r["page"], r["serial"]) for r in printed}) != len(printed):
        raise ValueError("Duplicate printed row")
    for y in (2005, 2010):
        summary[str(y)] = dict(
            method=Counter(r["method"] for r in printed if r["year"] == y),
            linkage=Counter(r["status"] for r in links if r["election_year"] == y),
        )
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "gp"
        stage.mkdir()
        for name, records in [("printed", printed), ("links", links)]:
            table = pa.Table.from_pylist(records)
            file = stage / f"{name}.parquet"
            pq.write_table(table, file, compression="zstd")
            if not pq.read_table(file).equals(table):
                raise ValueError(f"Failed round trip: {file}")
            summary[file.name] = hashlib.sha256(file.read_bytes()).hexdigest()
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        stage.rename(output)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
