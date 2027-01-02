"""Recompute published numbers from spreadsheet cells. No dependency."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Dict, List, Optional, Tuple

MATCH, NO_MATCH, CANNOT_CHECK = "match", "no match", "cannot check"

ONE_RANGE = ("value", "mean", "sum", "median", "sd", "sem", "min", "max", "count")
TWO_RANGES = ("percent", "percent_change", "ratio")
OPERATIONS = ONE_RANGE + TWO_RANGES

OPERATION_NAMES = {
    "value": "value", "mean": "mean", "sum": "sum", "median": "median",
    "sd": "sample standard deviation", "sem": "standard error of the mean",
    "min": "minimum", "max": "maximum", "count": "count of numbers",
    "percent": "percentage", "percent_change": "percentage change", "ratio": "ratio",
}

MESSAGES = {
    "NOT_A_NUMBER": '"{text}" is not a number with "{decimal}" as the decimal mark',
    "INEQUALITY": '"{text}" is a bound or an approximation, not an exact number',
    "SHEET_NEEDED": "several sheets in this workbook: name one ({sheets})",
    "NO_SHEET": 'no sheet named "{sheet}"',
    "BAD_CELLS": 'cannot read the cell reference "{cells}"',
    "BAD_OP": 'unknown operation "{op}"',
    "BAD_NUMBER_FIELD": '"{text}" is not valid in the column "{column}"',
    "NEED_OF": "this operation needs a second range, in the column \"of\"",
    "NO_NUMBERS": "no number in {cells}",
    "ERROR_CELL": "{ref} contains an error ({text})",
    "UNCACHED": "{ref} holds a formula that was never calculated: open the file in Excel, save it, and try again",
    "ONE_CELL": "{n} numbers in {cells}: give a single cell, or choose mean, sum or another operation",
    "TWO_VALUES": "at least two numbers are needed",
    "ZERO_BASE": "the reference value is zero",
    "TOO_PRECISE": "too many printed digits: spreadsheet arithmetic cannot settle the last one",
    "OUT_OF_RANGE": "a number here is too large or too small for spreadsheet arithmetic",
    "TOO_LARGE": "the range {cells} is too large",
    "TIE": "the result falls exactly halfway: both roundings are accepted",
    "TRUNCATED": "the published number looks truncated instead of rounded",
    "LAST_DIGIT": "the gap is at most one unit in the last printed digit",
    "TIMES_100": "it matches after multiplying by 100: the cells may hold a fraction (set scale to 100)",
    "DIV_100": "it matches after dividing by 100 (set scale to 0.01)",
    "SIGN": "it matches with the opposite sign",
    "OTHER_OP": "the {name} of the same cells gives this number",
    "TEXT_IGNORED": "{n} text cell(s) ignored",
    "NUMTEXT": "{n} number(s) stored as text and ignored, as Excel does",
    "BLANKS": "{n} blank cell(s) in the range",
}


class CannotCheck(Exception):
    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code, self.params = code, params


@dataclass
class Claim:
    published: str
    cells: str
    operation: str = "value"
    label: str = ""
    sheet: str = ""
    of: str = ""
    scale: str = ""
    decimals: str = ""


@dataclass
class Result:
    claim: Claim
    status: str
    computed: Optional[float] = None
    rounded: str = ""
    n: int = 0
    notes: List[Tuple[str, dict]] = field(default_factory=list)

    def note_text(self) -> str:
        return "; ".join(message(code, params) for code, params in self.notes)


def message(code: str, params: dict) -> str:
    values = dict(params)
    if "op" in values:
        values["name"] = OPERATION_NAMES.get(values["op"], values["op"])
    return MESSAGES[code].format(**values)


# ---------------------------------------------------------------- published numbers

SPACES = " \u00a0\u2009\u202f"
MAX_EXPONENT = 307  # beyond, a double overflows or loses digits
_SCI = re.compile(r"^(.*?)\s*(?:[eE]|[×x*·]\s*10\s*\^?)\s*([-+]?\d{1,3})$")


def parse_published(text: str, decimal: str = ".") -> Tuple[float, int]:
    """Return (value, printed decimals). Decimals may be negative for 1.2e5."""
    raw = str(text).strip()
    t = raw.replace("\u2212", "-").replace("\u2013", "-")
    if t[:1] in "<>≤≥~≈" and t:
        raise CannotCheck("INEQUALITY", text=raw)
    if t.endswith("%"):
        t = t[:-1].rstrip(SPACES)
    exponent = 0
    m = _SCI.match(t)
    if m:
        t, exponent = m.group(1), int(m.group(2))
    point = re.escape(decimal)
    group = r"[" + SPACES + r"'\u2019" + (r"," if decimal == "." else r".") + r"]"
    m = re.match(rf"^([-+]?)(\d+|\d{{1,3}}(?:{group}\d{{3}})+)(?:{point}(\d+))?$", t)
    if not m:
        m2 = re.match(rf"^([-+]?)(){point}(\d+)$", t)
        if not m2:
            raise CannotCheck("NOT_A_NUMBER", text=raw, decimal=decimal)
        m = m2
    sign, whole, frac = m.group(1), re.sub(r"\D", "", m.group(2)) or "0", m.group(3) or ""
    value = float(f"{sign}{whole}.{frac or '0'}e{exponent}")
    decimals = len(frac) - exponent
    if not math.isfinite(value) or abs(decimals) > MAX_EXPONENT:
        raise CannotCheck("OUT_OF_RANGE")
    return value, decimals


# ---------------------------------------------------------------- cell references

_REF = re.compile(r"^\$?([A-Za-z]{1,3})(?:\$?([1-9]\d{0,6}))?(?::\$?([A-Za-z]{1,3})(?:\$?([1-9]\d{0,6}))?)?$")
MAX_CELLS = 2_000_000


def column_number(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n


def column_letters(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def split_references(text: str) -> List[Tuple[str, str]]:
    """'Figure 3'!C4:G4, H4 -> [("Figure 3", "C4:G4"), ("", "H4")]"""
    out, pos = [], 0
    item = re.compile(r"\s*(?:(?:'((?:[^']|'')+)'|([^\s,;'!]+))!)?([^\s,;!']+)\s*(?:[,;]|\s|$)")
    s = str(text).strip()
    while pos < len(s):
        m = item.match(s, pos)
        if not m:
            raise CannotCheck("BAD_CELLS", cells=s)
        sheet = (m.group(1) or "").replace("''", "'") or (m.group(2) or "")
        out.append((sheet, m.group(3)))
        pos = m.end()
    if not out:
        raise CannotCheck("BAD_CELLS", cells=s)
    return out


def collect(workbook, sheet: str, cells: str) -> Tuple[List[float], dict]:
    numbers: List[float] = []
    ignored = {"text": 0, "numtext": 0, "blank": 0}
    for own_sheet, ref in split_references(cells):
        table = find_sheet(workbook, own_sheet or sheet)
        m = _REF.match(ref)
        if not m:
            raise CannotCheck("BAD_CELLS", cells=ref)
        c1, r1, c2, r2 = m.group(1), m.group(2), m.group(3), m.group(4)
        if (c2 is None and r1 is None) or (c2 is not None and (r1 is None) != (r2 is None)):
            raise CannotCheck("BAD_CELLS", cells=ref)
        a = column_number(c1)
        b = column_number(c2) if c2 else a
        a, b = min(a, b), max(a, b)
        if r1 is None:
            keys = sorted(k for k in table if a <= k[1] <= b)
        else:
            top, bottom = int(r1), int(r2 or r1)
            top, bottom = min(top, bottom), max(top, bottom)
            if (bottom - top + 1) * (b - a + 1) > MAX_CELLS:
                raise CannotCheck("TOO_LARGE", cells=ref)
            keys = [(r, c) for r in range(top, bottom + 1) for c in range(a, b + 1)]
        for r, c in keys:
            kind, value = table.get((r, c), ("blank", ""))
            if kind == "number":
                numbers.append(value)
            elif kind in ("error", "uncached"):
                code = "ERROR_CELL" if kind == "error" else "UNCACHED"
                params = {"ref": f"{column_letters(c)}{r}"}
                if kind == "error":
                    params["text"] = value
                raise CannotCheck(code, **params)
            else:
                ignored[kind] += 1
    if not numbers:
        raise CannotCheck("NO_NUMBERS", cells=str(cells).strip())
    return numbers, ignored


def find_sheet(workbook: Dict[str, dict], name: str) -> dict:
    wanted = str(name or "").strip()
    if not wanted:
        if len(workbook) == 1:
            return next(iter(workbook.values()))
        raise CannotCheck("SHEET_NEEDED", sheets=", ".join(workbook))
    for key, table in workbook.items():
        if key.strip().lower() == wanted.lower():
            return table
    raise CannotCheck("NO_SHEET", sheet=wanted)


# ---------------------------------------------------------------- calculations

def calculate(op: str, x: List[float], y: Optional[List[float]] = None) -> float:
    n = len(x)
    if op == "value":
        if n != 1:
            raise CannotCheck("ONE_CELL", n=n, cells="")
        return x[0]
    if op == "count":
        return float(n)
    if op == "sum":
        return math.fsum(x)
    if op == "mean":
        return math.fsum(x) / n
    if op == "min":
        return min(x)
    if op == "max":
        return max(x)
    if op == "median":
        s = sorted(x)
        return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    if op in ("sd", "sem"):
        if n < 2:
            raise CannotCheck("TWO_VALUES")
        mean = math.fsum(x) / n
        if 0 < max(abs(v - mean) for v in x) < 1e-150:  # its square would vanish
            raise CannotCheck("OUT_OF_RANGE")
        sd = math.sqrt(math.fsum((v - mean) ** 2 for v in x) / (n - 1))
        return sd if op == "sd" else sd / math.sqrt(n)
    a, b = math.fsum(x), math.fsum(y or [])
    if b == 0:
        raise CannotCheck("ZERO_BASE")
    if op == "ratio":
        return a / b
    if op == "percent":
        return 100 * a / b
    return 100 * (a - b) / b


def rounding_noise(op: str, x: List[float], y: Optional[List[float]] = None) -> float:
    """Scale of the floating-point error in calculate(). It depends on the cells, not on the result."""
    n = len(x)
    if op in TWO_RANGES:
        a, b, other = math.fsum(x), math.fsum(y), math.fsum(map(abs, y))
        size = (math.fsum(map(abs, x)) + other + abs(a / b) * other) / abs(b) * (1 if op == "ratio" else 100)
    elif op in ("sd", "sem"):
        size = max(map(abs, x)) / (math.sqrt(n) if op == "sem" else 1)
    elif op in ("sum", "mean"):
        size = math.fsum(map(abs, x)) / (n if op == "mean" else 1)
    else:
        size = n if op == "count" else max(map(abs, x))
    return size * 2.0 ** -52


def evaluate(op: str, x: List[float], y: Optional[List[float]], scale: float) -> Tuple[float, float]:
    """The scaled result and its noise."""
    try:
        computed, noise = calculate(op, x, y) * scale, rounding_noise(op, x, y) * abs(scale)
    except OverflowError:
        raise CannotCheck("OUT_OF_RANGE") from None
    if not math.isfinite(computed) or not math.isfinite(noise):
        raise CannotCheck("OUT_OF_RANGE")
    return computed, noise


def compare(computed: float, published: float, decimals: int, noise: float, exact: bool = False) -> str:
    """"yes", "tie", "no", or "unknown" when arithmetic error could change the answer.

    The printed digits alone set the precision. Arithmetic error only serves to recognise a
    result that falls halfway, and only while it stays below 1% of the last printed digit.
    """
    unit = 10.0 ** -decimals
    beyond = abs(computed - published) - unit / 2
    if 16 * noise <= 0.01 * unit:
        return "tie" if abs(beyond) <= max(16 * noise, 1e-9 * unit) else "yes" if beyond < 0 else "no"
    if abs(beyond) <= (1 if exact else 4) * noise:
        return "unknown"
    return "yes" if beyond < 0 else "no"


def agrees(*args) -> bool:
    return compare(*args) in ("yes", "tie")


def round_like(value: float, decimals: int) -> str:
    text = _round_like(value, decimals)
    return text if re.search(r"[1-9]", text) else text.lstrip("-")


def _round_like(value: float, decimals: int) -> str:
    with localcontext() as context:
        context.prec = 1500
        d = Decimal(value)
        if decimals < 0:
            unit = Decimal(10) ** -decimals
            return format((d / unit).quantize(Decimal(1), ROUND_HALF_UP) * unit, "f")
        if abs(value) >= 1e20:
            return repr(value)
        if decimals > 20:
            if 0 < abs(value) < 1e-6:
                return _scientific(value, decimals)
            decimals = 15
        return format(d.quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP), "f")


def _scientific(value: float, decimals: int) -> str:
    """A tiny value, such as a p-value, with the printed number of digits (15 at most)."""
    short = Decimal(repr(value))
    digits = min(short.adjusted() + decimals, 14)
    if digits < 0:
        q = short.quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
        return format(q, "e") if q else "0"
    return format(Decimal(value).quantize(Decimal(1).scaleb(short.adjusted() - digits), ROUND_HALF_UP), f".{digits}e")


def _number_field(text: str, column: str, default: float) -> float:
    t = str(text or "").strip()
    if not t:
        return default
    try:
        value = float(t)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or (column == "decimals" and (value != int(value) or abs(value) > 15)) or (column == "scale" and value == 0):
        raise CannotCheck("BAD_NUMBER_FIELD", text=t, column=column)
    return value


def check(workbook, claim: Claim, decimal: str = ".") -> Result:
    """Compare one published number with the value recomputed from its cells."""
    try:
        op = (claim.operation or "value").strip().lower().replace(" ", "_").replace("-", "_")
        if op not in OPERATIONS:
            raise CannotCheck("BAD_OP", op=op)
        published, decimals = parse_published(claim.published, decimal)
        decimals = int(_number_field(claim.decimals, "decimals", decimals))
        scale = _number_field(claim.scale, "scale", 1.0)
        x, ignored = collect(workbook, claim.sheet, claim.cells)
        y = None
        if op in TWO_RANGES:
            if not str(claim.of or "").strip():
                raise CannotCheck("NEED_OF")
            y, more = collect(workbook, claim.sheet, claim.of)
            ignored = {k: ignored[k] + more[k] for k in ignored}
        if op == "value" and len(x) != 1:
            raise CannotCheck("ONE_CELL", n=len(x), cells=str(claim.cells).strip())
        computed, noise = evaluate(op, x, y, scale)
        answer = compare(computed, published, decimals, noise, op in ("value", "min", "max", "count") and scale == 1)
        if answer == "unknown":
            raise CannotCheck("TOO_PRECISE")
    except CannotCheck as stop:
        return Result(claim, CANNOT_CHECK, notes=[(stop.code, stop.params)])

    notes: List[Tuple[str, dict]] = []
    unit = 10.0 ** -decimals
    gap = abs(computed - published)
    ok = answer in ("yes", "tie")
    if ok:
        if answer == "tie":
            notes.append(("TIE", {}))
    else:
        steps = computed / unit
        cut = math.trunc(steps + math.copysign(1e-9, steps)) * unit if math.isfinite(steps) else steps
        if abs(cut - published) <= 0.01 * unit:
            notes.append(("TRUNCATED", {}))
        elif gap <= unit + min(16 * noise, 0.01 * unit) + 1e-9 * unit:
            notes.append(("LAST_DIGIT", {}))
        if computed != 0 and published != 0:
            if agrees(computed * 100, published, decimals, noise * 100):
                notes.append(("TIMES_100", {}))
            if agrees(computed / 100, published, decimals, noise / 100):
                notes.append(("DIV_100", {}))
            if agrees(-computed, published, decimals, noise):
                notes.append(("SIGN", {}))
        if op in ONE_RANGE:
            for other in ("mean", "median", "sd", "sem", "sum"):
                if other == op or len(x) < 2:
                    continue
                try:
                    value, its_noise = evaluate(other, x, None, scale)
                except CannotCheck:
                    continue
                if agrees(value, published, decimals, its_noise):
                    notes.append(("OTHER_OP", {"op": other}))
    for key, code in (("text", "TEXT_IGNORED"), ("numtext", "NUMTEXT"), ("blank", "BLANKS")):
        if ignored[key]:
            notes.append((code, {"n": ignored[key]}))
    return Result(claim, MATCH if ok else NO_MATCH, computed, round_like(computed, decimals), len(x), notes)


# ---------------------------------------------------------------- numbers in a passage

def extract_numbers(passage: str, decimal: str = ".") -> List[Tuple[str, str]]:
    """List the numbers in a pasted passage with a few words of context."""
    text = re.sub(r"\s+", " ", str(passage)).strip()
    group = "[, ]" if decimal == "." else "[. ]"
    point = re.escape(decimal)
    # A bound may touch its label (p<...). Require a caret or sign after ×10 to avoid reading ×100 as ×10^0.
    start = r"(?:(?:[<>]=?|[≤≥~≈]) ?|(?<![\w.,/]))"
    whole = rf"(?:\d{{1,3}}(?:{group}\d{{3}})+(?!\d)|\d+)"
    mantissa = rf"[-+−–]?(?:{whole}(?:{point}\d+)?|{point}\d+)"
    exponent = r"(?: ?(?:[eE]|[×x*·] ?10(?: ?\^|(?= ?[-+−–]))) ?[-+−–]?\d+)?"
    pattern = re.compile(rf"{start}{mantissa}{exponent}(?: ?%)?(?![\w/]|[.,]\d)")
    out = []
    for m in pattern.finditer(text):
        before = text[max(0, m.start() - 40):m.start()]
        if len(before) == 40 and " " in before:
            before = before.split(" ", 1)[1]
        out.append((m.group(0).strip(), before.strip()))
    return out
