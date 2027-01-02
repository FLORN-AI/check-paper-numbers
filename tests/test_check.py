import contextlib, csv, io, json, tempfile, unittest, zipfile
from pathlib import Path

from check_paper_numbers import CannotCheck, Claim, UnreadableFile, check, extract_numbers, load, parse_published, read_csv, read_xlsx
from check_paper_numbers.cli import main

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def xlsx(sheets, strings=""):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", f"<workbook {NS}><sheets>" + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)) + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", f"<sst {NS}>{strings}</sst>")
        for i, body in enumerate(sheets.values(), 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", f"<worksheet {NS}><sheetData>{body}</sheetData></worksheet>")
    return out.getvalue()


BOOK = read_xlsx(xlsx({"Data": '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>10</v></c><c r="C1"><v>20</v></c><c r="D1"><v>40</v></c></row>'
                               '<row r="2"><c r="B2"><v>0.105</v></c><c r="C2" t="e"><v>#DIV/0!</v></c><c r="D2"><f>B1*2</f></c><c r="E2" t="s"><v>1</v></c><c r="F2" t="inlineStr"><is><t>n</t></is></c><c r="G2"><f>1+1</f><v>2</v></c></row>'},
                       "<si><t>Group</t><rPh><t>x</t></rPh></si><si><r><t>12</t></r><r><t>.5</t></r></si>"))


def run(published, cells, operation="value", **more):
    decimal = more.pop("decimal", ".")
    r = check(BOOK, Claim(published=published, cells=cells, operation=operation, **more), decimal)
    return r.status, [code for code, _ in r.notes], r.rounded


class Published(unittest.TestCase):
    def test_formats(self):
        for text, decimal, expected in [("45,027", ".", (45027, 0)), ("45\u202f027,50", ",", (45027.5, 2)), ("\u22123.10", ".", (-3.1, 2)), ("10.47%", ".", (10.47, 2)),
                                        ("1.2e-5", ".", (1.2e-5, 6)), ("1.2 × 10^5", ".", (120000, -4)), (".05", ".", (0.05, 2)), ("45,027", ",", (45.027, 3)), ("1'234", ".", (1234, 0))]:
            value, decimals = parse_published(text, decimal)
            self.assertAlmostEqual(value, expected[0], places=9, msg=text)
            self.assertEqual(decimals, expected[1], text)

    def test_refused(self):
        for text in ("10,47", "abc", "", "1,23,456", "<0.001", "p = 0.05", "12.", "1.2.3", "0,5"):
            with self.assertRaises(CannotCheck, msg=text):
                parse_published(text)


class Checks(unittest.TestCase):
    def test_operations(self):
        for published, op, cells, of in [("23.3", "mean", "B1:D1", ""), ("70", "sum", "B1:D1", ""), ("20", "median", "B1:D1", ""), ("15.28", "sd", "B1:D1", ""), ("8.82", "sem", "B1:D1", ""),
                                         ("10", "min", "B1:D1", ""), ("40", "max", "B1:D1", ""), ("3", "count", "B1:D1", ""), ("25.0%", "percent", "B1", "D1"), ("100", "percent_change", "C1", "B1"), ("0.50", "ratio", "B1", "C1")]:
            self.assertEqual(run(published, cells, op, of=of)[0], "match", (op, published))

    def test_rounding(self):
        self.assertEqual(run("0.11", "B2")[:2], ("match", ["TIE"]))
        self.assertEqual(run("0.10", "B2")[:2], ("match", ["TIE"]))
        self.assertEqual(run("23.4", "B1:D1", "mean")[:2], ("no match", ["LAST_DIGIT"]))
        self.assertEqual(run("23.2", "B1:D1", "mean")[0], "no match")
        self.assertEqual(run("15.27", "B1:D1", "sd")[:2], ("no match", ["TRUNCATED"]))

    def test_long_numbers(self):
        def one(cell, published, **more):
            r = check({"S": {(1, 1): ("number", cell)}}, Claim(published=published, cells="A1", **more))
            return r.status, [code for code, _ in r.notes]
        for cell, published, more in [(1000000000001.0, "1000000000000", {}), (1000000000000.0, "1000000000001", {}), (-1000000000001.0, "-1,000,000,000,000", {}),
                                      (49572.0, "49572.00000001", {}), (49572.00000001, "49572", {"decimals": "8"}), (123456789012345.0, "123456789012344", {})]:
            self.assertEqual(one(cell, published, **more), ("no match", ["LAST_DIGIT"]), (cell, published))
        for cell, published in [(1000000000001.0, "1000000000001"), (49572.00000001, "49572.00000001"), (999999999999999.0, "999999999999999"), (0.1 + 0.2, "0.3")]:
            self.assertEqual(one(cell, published), ("match", []), (cell, published))
        for cell, published in [(1.005, "1.01"), (1.005, "1.00"), (2.675, "2.68"), (2.6749999999999994, "2.68"), (123456789.005, "123456789.01"), (0.30000000000000004 / 2, "0.2")]:
            self.assertEqual(one(cell, published), ("match", ["TIE"]), (cell, published))
        self.assertEqual(one(0.1 + 0.2, "0.30000000000000000"), ("cannot check", ["TOO_PRECISE"]))
        self.assertEqual(one(1e16, "10000000000000001"), ("cannot check", ["TOO_PRECISE"]))

    def test_error_follows_the_cells(self):
        book = {"S": {(1, 1): ("number", 1000000000.1), (1, 2): ("number", 1000000000.2), (1, 3): ("number", 1000000000.3)}}
        ask = lambda published: check(book, Claim(published=published, cells="A1:C1", operation="sd")).status
        self.assertEqual([ask(p) for p in ("0.10", "0.11", "0.10000000")], ["match", "no match", "cannot check"])

    def test_tiny_and_huge_numbers(self):
        def one(cell, published, **more):
            r = check({"S": {(1, 1): ("number", cell)}}, Claim(published=published, cells="A1", **more))
            return r.status, r.rounded or r.notes[0][0]
        for cell, published, expected in [
                (3.24e-120, "3.2e-120", ("match", "3.2e-120")), (4.1e-120, "3.2 × 10^-120", ("no match", "4.1e-120")), (9.97e-31, "1.0e-30", ("match", "1e-30")),
                (5.0, "3.2e-120", ("no match", "5.000000000000000")), (0.04, "3.2e-30", ("no match", "0.040000000000000")), (6e-122, "0.1e-120", ("match", "1e-121")),
                (3.2e-130, "3.2e-120", ("no match", "0")), (1.5e-305, "1.5e-305", ("match", "1.5e-305")), (5.0, "1e22", ("no match", "0")), (1e300, "1e300", ("match", "1" + "0" * 300))]:
            self.assertEqual(one(cell, published), expected, (cell, published))
        for published in ("1e999", "-1e999", "1e-999", "1e-308", "9" * 400, "0." + "0" * 400 + "1"):
            self.assertEqual(one(5.0, published), ("cannot check", "OUT_OF_RANGE"), published)
        self.assertEqual(one(1e300, "5", scale="1e300"), ("cannot check", "OUT_OF_RANGE"))
        book = {"S": {(1, 1): ("number", 1e308), (1, 2): ("number", 1e308), (1, 3): ("number", 1.5e308), (2, 1): ("number", 1e-170), (2, 2): ("number", 3e-170)}}
        for op, cells, expected in [("mean", "A1:C1", "cannot check"), ("sd", "A1:C1", "cannot check"), ("sd", "A2:B2", "cannot check"), ("max", "A1:C1", "no match")]:
            self.assertEqual(check(book, Claim(published="5", cells=cells, operation=op)).status, expected, op)

    def test_hints(self):
        self.assertIn("OTHER_OP", run("8.82", "B1:D1", "sd")[1])
        self.assertIn("TIMES_100", run("10.5", "B2")[1])
        self.assertEqual(run("10.5", "B2", scale="100")[0], "match")
        self.assertIn("SIGN", run("-20", "C1")[1])

    def test_cannot_check(self):
        for args, code in [(("1", "C2"), "ERROR_CELL"), (("1", "D2"), "UNCACHED"), (("1", "B1:D1"), "ONE_CELL"), (("1", "Z9"), "NO_NUMBERS"), (("1", "B"), "BAD_CELLS"), (("1", "B1:C"), "BAD_CELLS"),
                           (("1", "B1", "mode"), "BAD_OP"), (("1", "B1", "percent"), "NEED_OF"), (("1", "B1", "sd"), "TWO_VALUES"), (("1", "Other!B1"), "NO_SHEET"), (("1", ""), "BAD_CELLS"), (("1", "A1:XFD1048576", "sum"), "TOO_LARGE")]:
            status, notes, _ = run(*args)
            self.assertEqual((status, notes), ("cannot check", [code]), args)

    def test_cells(self):
        self.assertEqual(run("12.5", "E2")[1], ["NO_NUMBERS"])
        self.assertEqual(run("30", "'data'!B1, $C$1", "sum")[0], "match")
        self.assertEqual(run("2", "G2")[0], "match")
        self.assertEqual(run("70", "A1:E1", "sum"), ("match", ["TEXT_IGNORED", "BLANKS"], "70"))
        self.assertEqual(run("10.105", "B:B", "sum")[0], "match")


class Files(unittest.TestCase):
    def test_csv(self):
        table = read_csv("a;b\n1,5;\"1.234\"\n".encode("cp1252"), ",")["CSV"]
        self.assertEqual(table[(2, 1)], ("number", 1.5))
        self.assertEqual(read_csv(b'x,"1,234"\n')["CSV"][(1, 2)][0], "numtext")

    def test_unreadable(self):
        for data in (b"PK\x03\x04broken", xlsx({"S": '<row r="1"><c r="A1" t="s"><v>9</v></c></row>'}), xlsx({"S": "<oops"})):
            with self.assertRaises(UnreadableFile):
                read_xlsx(data)

    def test_scientific_passages(self):
        for decimal, passage, expected in json.loads(Path(__file__).with_name("passages.json").read_text("utf-8")):
            with self.subTest(passage=passage):
                self.assertEqual([n for n, _ in extract_numbers(passage, decimal)], expected)
        for bound in ("< 1.25e-06", "<1.25e-06", "≤ 1.25 × 10^−6"):
            [(value, label)] = extract_numbers("p" + bound)
            self.assertEqual((value, label), (bound, "p"))
            with self.assertRaises(CannotCheck) as exc:
                parse_published(value)
            self.assertEqual(exc.exception.code, "INEQUALITY")

    def test_passage(self):
        found = [n for n, _ in extract_numbers("In Figure 3a, 45,027 cells (10.5%) and −2.1 (doi 10.1038/s41467, p < 0.05) in 2024.")]
        self.assertEqual(found, ["45,027", "10.5%", "−2.1", "< 0.05", "2024"])


class CommandLine(unittest.TestCase):
    def test_numbers_in(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "passage.txt"
            path.write_text("p < 1,25e−06. Seuil 1,25 × 10^−6.", encoding="utf-8")
            code, out, err = self.call("--numbers-in", path, "--decimal", ",")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([r["published"] for r in csv.DictReader(io.StringIO(out))],
                             ["< 1,25e−06", "1,25 × 10^−6"])

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def test_example(self):
        code, out, _ = self.call("--example", "--json")
        self.assertEqual((code, [r["status"] for r in json.loads(out)]), (1, ["match", "match", "no match"]))

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            data, claims = Path(d, "d.csv"), Path(d, "c.csv")
            data.write_text("1,2,3\n")
            for body, expected in [("published,cells\n2,B1\n", 0), ("published,cells\n5,B1\n", 1), ("published,cells\n2,Z1\n", 3), ("cells\nB1\n", 2)]:
                claims.write_text(body)
                self.assertEqual(self.call(data, claims, "--out", Path(d, "o.csv"))[0], expected, body)
            self.assertEqual(self.call(Path(d, "none.csv"), claims)[0], 2)


if __name__ == "__main__":
    unittest.main()
