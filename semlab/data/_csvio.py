"""Low-level csv helpers shared by semcsv and tem: encoding, delimiter, reading the head of a file."""
import csv
import io
from typing import List, Tuple

import pandas as pd

ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
DELIMITERS = (",", ";", "\t")


def detect_encoding(path: str) -> str:
    """The first of ENCODINGS that decodes the first 256 kB of the file."""
    with open(path, "rb") as fh:
        raw = fh.read(262144)
    for enc in ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            # a multi-byte character cut at the end of the block is not an error
            try:
                raw[:-4].decode(enc)
                return enc
            except UnicodeDecodeError:
                continue
    return "latin-1"


def detect_delimiter(header_line: str) -> str:
    """The delimiter that occurs most often in the header line (',' when none does)."""
    counts = [(header_line.count(d), -i, d) for i, d in enumerate(DELIMITERS)]
    best = max(counts)
    return best[2] if best[0] > 0 else ","


def dedupe(names: List[str]) -> List[str]:
    """Make header names unique the way pandas does (a, a.1, a.2)."""
    seen = {}
    out = []
    for n in names:
        if n in seen:
            k = seen[n]
            new = "%s.%d" % (n, k)
            while new in seen:
                k += 1
                new = "%s.%d" % (n, k)
            seen[n] = k + 1
            seen[new] = 1
            out.append(new)
        else:
            seen[n] = 1
            out.append(n)
    return out


def read_head(path: str, n_rows: int = 50) -> Tuple[List[str], str, str, pd.DataFrame]:
    """(columns, delimiter, encoding, preview of at most n_rows rows as strings). Never reads the whole file.

    Raises OSError or ValueError when the file cannot be read or has no header."""
    enc = detect_encoding(path)
    with open(path, "r", encoding=enc, newline="") as fh:
        first = fh.readline()
        if not first.strip():
            raise ValueError("the file is empty")
        delim = detect_delimiter(first)
        lines = [first]
        for _ in range(max(0, int(n_rows))):
            line = fh.readline()
            if not line:
                break
            lines.append(line)
    rows = list(csv.reader(io.StringIO("".join(lines)), delimiter=delim))
    header = dedupe([h for h in rows[0]])
    body = [r for r in rows[1:] if any(cell.strip() for cell in r)]
    width = len(header)
    fixed = []
    for r in body[:n_rows]:
        if len(r) < width:
            r = r + [""] * (width - len(r))
        fixed.append(r[:width])
    preview = pd.DataFrame(fixed, columns=header, dtype=object) if fixed else \
        pd.DataFrame({h: pd.Series([], dtype=object) for h in header})
    return header, delim, enc, preview
