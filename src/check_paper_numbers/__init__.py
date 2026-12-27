"""Check the numbers in a paper against the Excel workbook or CSV behind them."""
from .core import (CANNOT_CHECK, MATCH, NO_MATCH, OPERATIONS, CannotCheck, Claim, Result,
                   check, extract_numbers, message, parse_published)
from .reader import UnreadableFile, load, read_csv, read_xlsx

__version__ = "0.1.1"
__all__ = ["CANNOT_CHECK", "MATCH", "NO_MATCH", "OPERATIONS", "CannotCheck", "Claim", "Result", "UnreadableFile",
           "check", "extract_numbers", "load", "message", "parse_published", "read_csv", "read_xlsx"]
