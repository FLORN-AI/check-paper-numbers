"""Build the browser pages (one self-contained file each). Usage: python web/build.py"""
import base64, hashlib, html, json, re
from pathlib import Path
from strings import EN, FR
here = Path(__file__).parent
css, core, page, template = ((here / n).read_text("utf-8") for n in ("page.css", "core.js", "page.js", "template.html"))
js = core.replace("if (typeof module !== 'undefined') module.exports = CPN;\n", "") + page
sha = lambda s: "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
site = "https://florn.ai"
PAGES = {"en": (EN, "check-paper-numbers.html"), "fr": (FR, "verifier-les-chiffres-d-un-article.html")}
def build(s, other, links, target, space=""):
    ld = json.dumps({"@context": "https://schema.org", "@type": "WebApplication", "name": s["t"]["h1"], "url": space or site + s["path"], "description": s["description"], "inLanguage": s["lang"], "applicationCategory": "BusinessApplication", "operatingSystem": "Any", "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "publisher": {"@type": "Organization", "name": "FLORN AI", "url": site + "/"}}, ensure_ascii=False).replace("<", "\\u003c")
    csp = f"default-src 'none'; script-src {sha(js)}; style-src {sha(css)}; base-uri 'none'; form-action 'none'"
    values = {"csp": csp, "css": css, "js": js, "jsonld": ld, "links": links, "body": s["body"], "other": other, "strings": json.dumps(s["strings"], ensure_ascii=False).replace("<", "\\u003c")}
    values.update(base='<base target="_blank">\n' if space else "", self=' target="_self"' if space else "")
    def sub(m):
        k = m[1]
        if k in values: return values[k]
        return html.escape(s["t"][k[2:]] if k.startswith("t.") else s[k])
    target.parent.mkdir(exist_ok=True); page_html = re.sub(r"\{\{([\w.]+)\}\}", sub, template)
    if space:
        page_html = re.sub(r'href="(https://florn\.ai/[^"?]*)"', r'href="\1?utm_source=huggingface"', page_html)
    target.write_text(page_html, "utf-8")
alt = "".join(f'<link rel="alternate" hreflang="{l}" href="{site}{s["path"]}">\n' for l, (s, _) in PAGES.items()) + f'<link rel="alternate" hreflang="x-default" href="{site}{EN["path"]}">\n'
for lang, (s, name) in PAGES.items():
    o = FR if lang == "en" else EN
    build(s, site + o["path"], f'<link rel="canonical" href="{site}{s["path"]}">\n' + alt, here / "dist" / name)
hub = "https://huggingface.co/spaces/FLORNAI/check-paper-numbers"
build(EN, "fr.html", "", here / "space" / "index.html", hub)
build(FR, "index.html", "", here / "space" / "fr.html", hub)
