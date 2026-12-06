"""Shared helpers of the universal-agents site gates (G-F1 ... G-F5): a local static server and the page list.

Stdlib + playwright. Every gate serves the working tree on 127.0.0.1 and never touches the network.
"""
from __future__ import annotations

import functools
import http.server
import re
import socketserver
import sys
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://ai-vibes.ru"

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class Served:
    """with Served(root) as base: ...  (base = http://127.0.0.1:<port>)"""

    def __init__(self, root: Path = ROOT):
        self.root = Path(root)

    def __enter__(self) -> str:
        handler = functools.partial(_Quiet, directory=str(self.root))
        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self.srv.daemon_threads = True
        self.srv.handle_error = lambda *a: None   # a page closed in the middle of a download is not an error of the gate
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.srv.server_address[1]}"

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()


def sitemap_paths(root: Path = ROOT) -> list[str]:
    """URL paths ('/', '/oferta.html', '/blog/') of sitemap.xml."""
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    out = []
    for loc in ET.parse(root / "sitemap.xml").getroot().iter(f"{ns}loc"):
        out.append(re.sub(r"^https://ai-vibes\.ru", "", loc.text.strip()) or "/")
    return out


def file_of(path: str, root: Path = ROOT) -> Path:
    p = path.split("#")[0].split("?")[0]
    f = root / p.lstrip("/")
    return f / "index.html" if p.endswith("/") or f.is_dir() else f


def block_metrika(page) -> None:
    """The counter is not loaded in a gate: an empty script instead of a blocked request (no console error)."""
    page.route(re.compile(r"https://(mc|yastatic)\.(yandex|net)[^/]*/.*"), lambda r: r.fulfill(status=200, body="", content_type="text/javascript"))
