#!/usr/bin/env python3
"""Verify every URL in data/references.yml and print the live page title for human review.

Exit code 1 on dead links (404/410/DNS). Hosts that block bots (403/429/5xx) are only reported.
"""
import concurrent.futures as cf, html, pathlib, re, sys, urllib.error, urllib.request
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
REFS = yaml.safe_load((ROOT / "data/references.yml").read_text())
UA = "Mozilla/5.0 (compatible; docs-link-check)"


def check(item):
    key, ref = item
    try:
        req = urllib.request.Request(ref["url"], headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read(200_000).decode("utf-8", "ignore")
            m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
            title = " ".join(html.unescape(m.group(1)).split()) if m else r.headers.get_content_type()
            return key, r.status, title, r.url
    except urllib.error.HTTPError as e:
        return key, e.code, "", ref["url"]
    except Exception as e:  # noqa: BLE001 - report anything network related
        return key, 0, repr(e), ref["url"]


def main():
    dead = blocked = 0
    with cf.ThreadPoolExecutor(12) as pool:
        for key, status, title, url in pool.map(check, REFS.items()):
            ok = status == 200
            if not ok:
                if status in (404, 410):
                    dead += 1
                else:
                    blocked += 1
            if not ok or "-v" in sys.argv:
                print(f"{status:>3} {key:<16} {title[:90]}  <{url}>")
    print(f"{len(REFS)} references: {dead} dead, {blocked} unverifiable from here")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
