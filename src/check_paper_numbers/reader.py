"""Read .xlsx and .csv files into {sheet: {(row, column): (kind, value)}}."""
from __future__ import annotations

import io
import math
import re
import zipfile
import csv as _csv
from pathlib import PurePosixPath
from typing import Dict
from xml.etree import ElementTree as ET

from .core import CannotCheck, column_number, parse_published

Workbook = Dict[str, dict]
MAX_PART = 400_000_000
_NUMBER = re.compile(r"^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$")
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_REL_STRICT = "{http://purl.oclc.org/ooxml/officeDocument/relationships}id"


class UnreadableFile(ValueError):
    """The spreadsheet cannot be read."""


def _text_cell(text: str):
    if not text.strip():
        return ("blank", "")
    try:
        parse_published(text)
        return ("numtext", text)
    except CannotCheck:
        return ("text", text)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _plain_text(node) -> str:
    """Join the text runs of a string, without phonetic hints."""
    if _local(node.tag) == "rPh":
        return ""
    if _local(node.tag) == "t":
        return node.text or ""
    return "".join(_plain_text(child) for child in node)


def _part(archive: zipfile.ZipFile, name: str) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > MAX_PART:
        raise UnreadableFile(f"{name} is too large")
    data = archive.read(info)
    if b"<!DOCTYPE" in data[:2000]:
        raise UnreadableFile(f"{name} contains a document type declaration")
    return data


def read_xlsx(data: bytes) -> Workbook:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        names = {n.lower(): n for n in archive.namelist()}

        def part(name):
            return _part(archive, names[name.lower()])

        strings = []
        if "xl/sharedstrings.xml" in names:
            for node in ET.fromstring(part("xl/sharedStrings.xml")):
                if _local(node.tag) == "si":
                    strings.append(_plain_text(node))
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(part("xl/_rels/workbook.xml.rels"))}
        book: Workbook = {}
        for node in ET.fromstring(part("xl/workbook.xml")).iter():
            if _local(node.tag) != "sheet":
                continue
            target = targets.get(node.get(_REL) or node.get(_REL_STRICT)) or ""
            path = target.lstrip("/") if target.startswith("/") else str(PurePosixPath("xl") / target)
            if path.lower() not in names or "worksheet" not in path.lower():
                continue
            book[node.get("name")] = _sheet(part(path), strings)
    except UnreadableFile:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError, IndexError, ValueError, RuntimeError, NotImplementedError) as exc:
        raise UnreadableFile("this file is not a readable .xlsx workbook") from exc
    if not book:
        raise UnreadableFile("no worksheet found")
    return book


def _sheet(xml: bytes, strings) -> dict:
    table, row, col = {}, 0, 0
    for event, node in ET.iterparse(io.BytesIO(xml), events=("start", "end")):
        name = _local(node.tag)
        if event == "start":
            if name == "row":
                row, col = int(node.get("r") or row + 1), 0
            continue
        if name == "row":
            node.clear()
        if name != "c":
            continue
        ref = re.match(r"^([A-Z]+)(\d+)$", node.get("r") or "")
        r, c = (int(ref.group(2)), column_number(ref.group(1))) if ref else (row, col + 1)
        col = c
        kind, value, formula, inline = node.get("t") or "n", None, False, None
        for child in node:
            tag = _local(child.tag)
            if tag == "v":
                value = child.text or ""
            elif tag == "f":
                formula = True
            elif tag == "is":
                inline = _plain_text(child)
        if kind == "inlineStr":
            cell = _text_cell(inline or "")
        elif value is None or value == "":
            cell = ("uncached", "") if formula and kind != "str" else ("blank", "")
        elif kind == "s":
            cell = _text_cell(strings[int(value)])
        elif kind == "e":
            cell = ("error", value)
        elif kind == "n":
            number = float(value)
            if not math.isfinite(number):
                raise ValueError(value)
            cell = ("number", number)
        else:  # str, b, d
            cell = _text_cell(value) if kind == "str" else ("text", value)
        if cell[0] != "blank":
            table[(r, c)] = cell
    return table


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def delimiter_of(text: str) -> str:
    counts, quoted = {",": 0, ";": 0, "\t": 0}, False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        elif ch == "\n" and not quoted:
            if any(counts.values()):
                break
        elif not quoted and ch in counts:
            counts[ch] += 1
    return max(counts, key=lambda k: counts[k])


def read_csv(data: bytes, decimal: str = ".") -> Workbook:
    text = decode(data).replace("\r\n", "\n").replace("\r", "\n")
    table = {}
    limit = _csv.field_size_limit(10_000_000)
    try:
        for r, cells in enumerate(_csv.reader(io.StringIO(text), delimiter=delimiter_of(text)), 1):
            for c, raw in enumerate(cells, 1):
                t = raw.strip()
                if not t:
                    continue
                plain = t.replace(",", ".") if decimal == "," and "." not in t else t
                if _NUMBER.match(plain) and math.isfinite(float(plain)):
                    table[(r, c)] = ("number", float(plain))
                else:
                    table[(r, c)] = _text_cell(t)
    except _csv.Error as exc:
        raise UnreadableFile("this file is not a readable .csv table") from exc
    finally:
        _csv.field_size_limit(limit)
    return {"CSV": table}


def load(path, decimal: str = ".") -> Workbook:
    """Read a workbook. `decimal` is the decimal mark used inside a CSV."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] == b"PK\x03\x04":
        return read_xlsx(data)
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise UnreadableFile("old .xls or password-protected file: save it as .xlsx first")
    return read_csv(data, decimal)
