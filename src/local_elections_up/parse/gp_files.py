"""Verified inputs and atomic output directories for GP processing."""

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_up import paths

CATALOG = paths.ROOT / "data/manual/catalogs"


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


def read_saved(source, name):
    summary = json.loads((source / "summary.json").read_text())
    data = (source / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != summary[name]:
        raise ValueError(f"Source hash changed: {name}")
    return data


def digits(text):
    return int(text) if re.fullmatch("[0-9]+", text) else None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish(output, name, records, summary):
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "gp"
        stage.mkdir()
        table = pa.Table.from_pylist(records)
        file = stage / name
        pq.write_table(table, file, compression="zstd")
        if not pq.read_table(file).equals(table):
            raise ValueError(f"Failed round trip: {file}")
        summary[name] = digest(file)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        stage.rename(output)
    print(json.dumps(summary, indent=2))
