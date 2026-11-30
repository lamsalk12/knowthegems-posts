#!/usr/bin/env python3
"""Render a Know The Gems .dc.html card to a PNG.

Usage: render_card.py CARD.dc.html OUT.png [--blob ID=/path/to/image ...]
Evaluates the card's renderVals() with node, expands {{holes}} and <sc-for>,
inlines the Geist font, and screenshots the root element with headless Chrome.
"""
import json, os, re, subprocess, sys, tempfile, html

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "package/dist/fonts/geist-sans")


def render_vals(src):
    m = re.search(r'data-props=\'(.*?)\'', src, re.S)
    props = json.loads(html.unescape(m.group(1))) if m else {}
    defaults = {k: v.get("default") for k, v in props.items() if isinstance(v, dict) and "default" in v}
    js = re.search(r'<script type="text/x-dc"[^>]*>(.*?)</script>', src, re.S).group(1)
    prog = ("class DCLogic { constructor(p){ this.props = p; this.state = {}; } setState(){} }\n" + js +
            "\nconst c = new Component(" + json.dumps(defaults) + ");\n"
            "process.stdout.write(JSON.stringify(c.renderVals(), (k, v) => typeof v === 'function' ? undefined : v));")
    out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def lookup(ctx, path):
    cur = ctx
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part, "")
        else:
            return ""
    return cur


def fill(text, ctx):
    return re.sub(r"\{\{\s*([\w.$]+)\s*\}\}", lambda m: html.escape(str(lookup(ctx, m.group(1))), quote=False), text)


def expand(text, ctx):
    pat = re.compile(r'<sc-for list="\{\{\s*([\w.]+)\s*\}\}" as="(\w+)"[^>]*>(.*?)</sc-for>', re.S)
    def rep(m):
        items = lookup(ctx, m.group(1)) or []
        return "".join(fill(m.group(3), {**ctx, m.group(2): it, "$index": i}) for i, it in enumerate(items))
    return fill(pat.sub(rep, text), ctx)


def main():
    card, out_png = sys.argv[1], sys.argv[2]
    blobs = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a and not a.startswith("--"))
    src = open(card, encoding="utf-8").read()
    ctx = render_vals(src)
    body = re.search(r"<x-dc>(.*)</x-dc>", src, re.S).group(1)
    body = re.sub(r"<helmet>.*?</helmet>", "", body, flags=re.S)
    body = expand(body, ctx)
    for blob_id, path in blobs.items():
        body = body.replace(f"/_blob/{blob_id}", "file://" + os.path.abspath(path))
    faces = "".join(
        f"@font-face{{font-family:Geist;font-weight:{w};src:url('file://{FONT_DIR}/Geist-{n}.woff2')}}"
        for w, n in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold"), (800, "ExtraBold")])
    page = f"<!doctype html><html><head><meta charset='utf-8'><style>{faces} body{{margin:0}}</style></head><body>{body}</body></html>"
    tmp = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
    tmp.write(page); tmp.close()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--allow-file-access-from-files"])
        p = b.new_page(viewport={"width": 1700, "height": 1400})
        p.goto("file://" + tmp.name)
        p.evaluate("document.fonts.ready")
        p.wait_for_timeout(300)
        p.locator("body > div").first.screenshot(path=out_png)
        b.close()
    print(out_png)


if __name__ == "__main__":
    main()
