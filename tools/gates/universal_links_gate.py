#!/usr/bin/env python
"""G-F5: internal links and assets answer 200 on the local server, and every #anchor exists on its page.

Pages: sitemap.xml + /spasibo/ + /soglasie-dostup.html. Checked: a[href], link[href], script[src], img[src], source[srcset]
that point inside the site. External links are listed, not fetched (the gate never leaves the machine).
Last line: G-F5 status=ok|fail pages=N links=L failed=F external=E.
"""
from __future__ import annotations

import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _site import ROOT, Served, file_of, sitemap_paths  # noqa: E402


class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if a.get("name") and tag == "a":
            self.ids.add(a["name"])
        if tag in ("a", "link") and a.get("href"):
            self.refs.append(a["href"])
        if tag in ("script", "img") and a.get("src"):
            self.refs.append(a["src"])
        if tag == "source" and a.get("srcset"):
            self.refs += [x.strip().split(" ")[0] for x in a["srcset"].split(",") if x.strip()]


def parse(path: Path) -> P:
    p = P()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def main() -> int:
    paths = list(dict.fromkeys(sitemap_paths() + ["/spasibo/", "/soglasie-dostup.html", "/poluchateli.html"]))
    failed, total, external = [], 0, set()
    cache: dict[str, int] = {}
    with Served() as base:
        def status(u: str) -> int:
            if u not in cache:
                try:
                    cache[u] = urllib.request.urlopen(base + u, timeout=10).status
                except urllib.error.HTTPError as e:
                    cache[u] = e.code
            return cache[u]

        for page in paths:
            doc = parse(file_of(page))
            for ref in doc.refs:
                if re.match(r"^(mailto:|tel:|javascript:|data:)", ref):
                    continue
                if re.match(r"^https?://", ref) or ref.startswith("//"):
                    external.add(ref)
                    continue
                u = urllib.parse.urljoin(page, ref)
                path_only, _, frag = u.partition("#")
                path_only = path_only.split("?")[0]
                total += 1
                st = status(path_only)
                if st != 200:
                    failed.append(f"{page}: {ref} -> {st}")
                    continue
                if frag and path_only.endswith((".html", "/")):
                    target = parse(file_of(path_only))
                    if frag not in target.ids:
                        failed.append(f"{page}: {ref} -> anchor #{frag} not found")
    for f in failed:
        print("FAIL", f)
    print(f"G-F5 status={'ok' if not failed else 'fail'} pages={len(paths)} links={total} failed={len(failed)} external={len(external)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
