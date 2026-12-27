# check-paper-numbers

**Check whether the numbers in a research paper match the Excel workbook or CSV behind them.**

You give the published number, the cells it comes from and the calculation. The tool recomputes the value, applies the rounding printed in the paper and answers `match`, `no match` or `cannot check`. It is free, runs on your computer and needs no account.

- **In the browser, nothing to install:** open the tool on florn.ai, in [English](https://florn.ai/tools/check-paper-numbers?utm_source=github) or [French](https://florn.ai/fr/outils/verifier-les-chiffres-d-un-article?utm_source=github), or on [Hugging Face](https://huggingface.co/spaces/FLORNAI/check-paper-numbers). The file stays in your browser.
- **On the command line:** below.

## Quick start

```bash
pip install check-paper-numbers
check-paper-numbers --example
```

```text
MATCH         Ccne1+, mean printed in the paper: published 45,027, recomputed 45027 (mean of C4:G4)
MATCH         Vgll3+, mean printed in the paper: published 68,194, recomputed 68194 (mean of C5:G5)
NO MATCH      Ccne1+, typing error added for this example: published 45,026, recomputed 45027 (mean of C4:G4)
              the published number looks truncated instead of rounded

2 match, 1 no match, 0 cannot check
```

The first two numbers come from Figure 3a of [Broz et al., Nature Communications, 2024](https://doi.org/10.1038/s41467-024-46504-4) (CC BY 4.0). We added the third one, a typing error, to show a mismatch.

## Check your own paper

List the published numbers in a CSV file:

```csv
label,published,sheet,cells,operation,of
"Figure 3a, group 1","45,027",Figure 3,C4:G4,mean,
"Text, page 4",12.5%,Table 2,B7,percent,B12
```

```bash
check-paper-numbers source-data.xlsx numbers.csv --out results.csv
```

| Column | Content |
|---|---|
| `published` | The number as printed, with its decimals: `45,027`, `0.50`, `12.5%`, `1.2e-5` |
| `cells` | `C4`, `C4:G4`, `C:C`, or several separated by commas. `'Figure 3'!C4:G4` also works |
| `operation` | `value` (default), `mean`, `sum`, `median`, `sd`, `sem`, `min`, `max`, `count`, `percent`, `percent_change`, `ratio` |
| `of` | Second range, for `percent`, `percent_change` and `ratio` |
| `sheet` | Sheet name, needed when the workbook has several |
| `label`, `scale`, `decimals` | Optional: your note, a multiplier such as `100`, a number of decimals that replaces the printed one |

To start from a passage copied from the PDF, save it as a text file and let the tool list its numbers. You then fill in the cells:

```bash
check-paper-numbers --numbers-in passage.txt > numbers.csv
```

For papers or files that use a decimal comma, add `--decimal ,` (paper) or `--data-decimal ,` (CSV data).

## How it decides

- **Rounding.** The printed decimals set the precision: 45,026.72 matches 45,027, not 45,026. When a result falls exactly halfway, both roundings are accepted and the output says so.
- **Hints.** On a mismatch, it reports what the numbers suggest: a truncated value, a fraction instead of a percentage, a changed sign, or a standard error printed as a standard deviation.
- **Cannot check.** It says why: an Excel error, a formula never calculated, text in place of numbers, a missing sheet, or more printed digits than spreadsheet arithmetic can settle.
- **Exit codes.** `0` everything matches, `1` at least one mismatch, `3` no mismatch but something could not be checked, `2` usage error.

## What it does not do

- It does not read PDF files or guess which cells stand behind a number.
- It does not judge the study design, the statistical test or the conclusions. A match means that these cells, with this calculation, give the printed number.
- It does not know about excluded rows. Give the exact cells that were used.
- It reads `.xlsx`, `.xlsm` and `.csv`, not the old `.xls` format.

## Use it from Python

```python
from check_paper_numbers import Claim, check, load

book = load("source-data.xlsx")
result = check(book, Claim(published="45,027", sheet="Figure 3", cells="C4:G4", operation="mean"))
print(result.status, result.computed)
```

## Tests

```bash
PYTHONPATH=src python -m unittest tests/test_check.py
PYTHONPATH=src python tests/parity.py
```

The second command compares the Python package with the browser version and with openpyxl on random workbooks. It needs Node.js and openpyxl. `python web/build.py` rebuilds the pages.

## Who makes it

[FLORN AI](https://florn.ai/?utm_source=github). FLORN can also [check a claim in a PDF report against its spreadsheet](https://florn.ai/use-cases/check-a-paper-before-submission?utm_source=github) and keep a record of the evidence. This tool is separate and simpler. It does not contain FLORN and does not deliver its verdicts. Our guide explains the method by hand: [how to check a PDF against an Excel workbook](https://florn.ai/guides/verify-paper-spreadsheet?utm_source=github).

Found a wrong answer? Please open an issue with the published number, the cells and the values. Code under the [MIT License](https://github.com/FLORN-AI/check-paper-numbers/blob/main/LICENSE).
