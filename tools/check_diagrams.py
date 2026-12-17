#!/usr/bin/env python3
"""Render every ```mermaid block with the vendored Mermaid build in headless Chrome."""
import html, json, os, pathlib, re, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = os.environ.get("CHROME") or next((c for c in (
    shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if c and pathlib.Path(c).exists()), None)
BLOCK = re.compile(r"^( *)```mermaid\s*\n(.*?)^\1```", re.S | re.M)


def main():
    if not CHROME:
        sys.exit("Chrome or Chromium not found; set CHROME=/path/to/browser")
    items = []
    for page in sorted((ROOT / "docs").rglob("*.md")):
        text = page.read_text("utf-8")
        for m in BLOCK.finditer(text):
            pad = len(m.group(1))
            src = "\n".join(l[pad:] for l in m.group(2).splitlines())
            items.append({"at": f"{page.relative_to(ROOT)}:{text[:m.start()].count(chr(10)) + 1}", "src": src})
    lib = (ROOT / "docs/assets/js/vendor/mermaid.min.js").as_uri()
    doc = f"""<!doctype html><meta charset=utf-8><body><script src="{lib}"></script>
<script>(async()=>{{const items={json.dumps(items).replace('</', '<\\/')};const bad=[];
mermaid.initialize({{startOnLoad:false,securityLevel:'strict',theme:'base'}});
for(const [i,x] of items.entries()){{try{{await mermaid.render('d'+i,x.src)}}catch(e){{bad.push({{at:x.at,err:String(e.message||e).slice(0,400)}})}}}}
document.body.innerHTML='';const p=document.createElement('pre');p.id='result';p.textContent=JSON.stringify({{n:items.length,bad}});document.body.append(p);}})()</script>"""
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp, "check.html")
        f.write_text(doc, "utf-8")
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/profile",
                              "--allow-file-access-from-files", "--virtual-time-budget=600000", "--dump-dom", f.as_uri()],
                             capture_output=True, text=True, timeout=900).stdout
    m = re.search(r'<pre id="result">(.*?)</pre>', out, re.S)
    if not m:
        sys.exit("No result from browser")
    res = json.loads(html.unescape(m.group(1)))
    for b in res["bad"]:
        print(f"FAIL {b['at']}\n  {b['err']}\n")
    print(f"{res['n']} diagrams rendered, {len(res['bad'])} failures")
    return 1 if res["bad"] else 0


if __name__ == "__main__":
    sys.exit(main())
