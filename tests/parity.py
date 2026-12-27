"""Compare the Python package, the browser code and openpyxl on random workbooks. Needs node and openpyxl."""
import json, math, random, subprocess, sys, tempfile
from pathlib import Path
import openpyxl
from check_paper_numbers import Claim, check, extract_numbers, load
from check_paper_numbers.core import OPERATIONS
rng, root = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1), Path(__file__).parent.parent
def number():
    k = rng.random()
    return rng.uniform(1, 10) * 10 ** rng.randint(-305, -7) if rng.random() < .08 else rng.randint(-50, 200) if k < .3 else round(rng.uniform(-100, 1000), rng.randint(0, 4)) if k < .8 else rng.uniform(-1, 1) * 10 ** rng.randint(-6, 9)
def cell():
    k = rng.random()
    return number() if k < .85 else None if k < .9 else rng.choice(["text", "12.5", "1,234", "é & <b>", "0.5%", True])
def ref():
    a, b, r, s = rng.randint(1, 8), rng.randint(1, 8), rng.randint(1, 22), rng.randint(1, 22); L = "ABCDEFGH"
    k = rng.random()
    return f"{L[a-1]}{r}" if k < .35 else f"{L[a-1]}{r}:{L[b-1]}{s}" if k < .8 else f"{L[a-1]}:{L[a-1]}" if k < .88 else f"{L[a-1]}{r}, ${L[b-1]}${s}" if k < .95 else rng.choice(["A", "1A", "A1:B", "'Sheet 2'!A1", "", "A0"])
def write(v, d, dec):
    s = f"{v:.{d}e}" if 0 < abs(v) < 1e-6 and rng.random() < .8 else f"{v:,.{d}f}" if rng.random() < .6 else f"{v:.{d}f}" if rng.random() < .8 else f"{v:.{d}e}"
    return s.replace(",", "§").replace(".", dec).replace("§", "." if dec == "," else ",") + rng.choice(["", "", "", "%"])
cases, results, tmp = [], [], Path(tempfile.mkdtemp())
for w in range(40):
    wb = openpyxl.Workbook(); wb.active.title = "Sheet 1"; wb.create_sheet("Sheet 2")
    for ws in wb:
        for r in range(1, 21):
            for c in range(1, 8): ws.cell(r, c, cell())
    path = tmp / f"{w}.xlsx"; wb.save(path); book = load(path)
    again = openpyxl.load_workbook(path, data_only=True)
    for ws in again:
        for row in ws.iter_rows():
            for c in row:
                kind, v = book[ws.title].get((c.row, c.column), ("blank", None))
                expected = "blank" if c.value is None else "text" if isinstance(c.value, bool) else "number" if isinstance(c.value, (int, float)) else "text"
                assert {"numtext": "text"}.get(kind, kind) == expected and (kind != "number" or v == c.value), (path, c.coordinate, kind, v, c.value)
    for _ in range(150):
        dec, op = rng.choice(".,"), rng.choice(OPERATIONS)
        q = dict(cells=ref(), operation=op, of=ref() if rng.random() < .9 else "", sheet=rng.choice(["Sheet 1", "sheet 2", "Sheet 1", ""]), scale=rng.choice(["", "", "", "100", "0.01"]), published="1")
        first = check(book, Claim(**q)); base = first.computed if first.computed is not None else number()
        base *= rng.choice([1, 1, 1, 1, 1.0004, 100, .01, -1]); d = rng.randint(0, 4)
        if first.n > 1 and rng.random() < .15:
            other = check(book, Claim(**{**q, "operation": rng.choice(["mean", "median", "sd", "sem"])})); base = other.computed if other.computed is not None else base
        if rng.random() < .1: base = math.trunc(base * 10 ** d) / 10 ** d
        q["published"] = write(base, d, dec) if rng.random() < .97 else rng.choice(["<0.05", "n.s.", "", "1.2.3", "1e999", "2e-400"])
        r = check(book, Claim(**q), dec); cases.append([str(path), q, dec]); results.append([r.status, [[c, p] for c, p in r.notes], r.n, r.rounded, r.computed])
texts = ["".join(rng.choice(["a", " ", "12", "3.5", ",", "045", "%", "\u202f", "(", "−", "/", "é", "1,234", "<", "≥ "]) for _ in range(30)) for _ in range(500)]
(tmp / "in.json").write_text(json.dumps([cases, texts]))
js = """const C=require(process.argv[1]),fs=require('fs');(async()=>{const [cases,texts]=JSON.parse(fs.readFileSync(process.argv[2])),B={},out=[];
for(const [p,q,d] of cases){if(!B[p]){const b=fs.readFileSync(p);B[p]=await C.load(b.buffer.slice(b.byteOffset,b.byteOffset+b.length))}const r=C.check(B[p],q,d);out.push([r.status,r.notes,r.n,r.rounded,r.computed])}
fs.writeFileSync(process.argv[3],JSON.stringify([out,texts.map(t=>C.extractNumbers(t))]))})()"""
subprocess.run(["node", "-e", js, str(root / "web/core.js"), str(tmp / "in.json"), str(tmp / "out.json")], check=True)
browser, found = json.loads((tmp / "out.json").read_text()); bad = 0
for case, p, b in zip(cases, results, browser):
    same = json.loads(json.dumps(p[:4])) == b[:4] and (p[4] is None) == (b[4] is None) and (p[4] is None or math.isclose(p[4], b[4], rel_tol=1e-9, abs_tol=1e-12))
    if not same:
        bad += 1
        if bad <= 6: print("DIFF", case[1:], "\n  py", p, "\n  js", b)
diff = sum(json.loads(json.dumps(extract_numbers(t))) != f for t, f in zip(texts, found))
count = {s: sum(r[0] == s for r in results) for s in ("match", "no match", "cannot check")}; codes = sorted({c for r in results for c, _ in r[1]})
print(len(cases), "cases", count, "| differences", bad, "| passages", len(texts), "differences", diff, "| codes seen", len(codes), codes)
sys.exit(bool(bad or diff))
