"""Serve the Amazing Spider-Man legacy issues as a Vega comic extension."""

import argparse
import io
import json
import re
import sys
from functools import cache
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

TITLE = "The Amazing Spider-Man (2025)"
ISSUES = {1000: 102, 1001: 31, 1002: 29, 1003: 28, 1004: 30, 1005: 30, 1006: 30}
ISSUE_LOCKS = {issue: Lock() for issue in ISSUES}
SITE = "https://getcomics.org"
COVER = "https://i0.wp.com/getcomics.org/share/uploads/2026/09/The-Amazing-Spider-Man-1000-2026.jpg?fit=400%2C607&ssl=1"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
               ".webp": "image/webp", ".gif": "image/gif", ".avif": "image/avif"}
MAX_PAGE = 24 * 1024 * 1024


class DownloadLink(HTMLParser):
    url = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        if tag == "a" and attrs.get("title") == "DOWNLOAD NOW" and href.startswith(SITE + "/dls/"):
            self.url = href


def fetch(url, referer=None, span=None):
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    if referer:
        headers["Referer"] = referer
    if span:
        headers["Range"] = f"bytes={span[0]}-{span[1]}"
    return urlopen(Request(url, headers=headers), timeout=20)


class ArchiveRanges(io.RawIOBase):
    """Read a remote CBZ by byte range. Only its index and requested pages are transferred."""

    def __init__(self, url, referer):
        self.referer = referer
        with fetch(url, referer, (0, 31)) as response:
            match = re.fullmatch(r"bytes 0-31/(\d+)", response.headers.get("Content-Range", ""))
            if response.status != 206 or not match or response.read(4) != b"PK\x03\x04":
                raise BadZipFile("GetComics did not return a ranged CBZ")
            self.size = int(match[1])
            self.url = response.url
        self.position = self.buffer_start = 0
        self.buffer = b""

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        if base + offset < 0:
            raise OSError("Seek before the archive")
        self.position = base + offset
        return self.position

    def read(self, size=-1):
        start = self.position
        end = self.size if size < 0 else min(self.size, start + size)
        if start >= end:
            return b""
        if end - start > MAX_PAGE:
            raise BadZipFile("Archive entry is too large")
        offset = start - self.buffer_start
        if offset >= 0 and offset + (end - start) <= len(self.buffer):
            data = self.buffer[offset:offset + (end - start)]
        else:
            stop = min(self.size, max(end, start + 65536))
            with fetch(self.url, self.referer, (start, stop - 1)) as response:
                expected = f"bytes {start}-{stop - 1}/{self.size}"
                if response.status != 206 or response.headers.get("Content-Range") != expected:
                    raise BadZipFile("The archive did not return the requested range")
                block = response.read(stop - start)
            if len(block) != stop - start:
                raise BadZipFile("Incomplete archive range")
            self.buffer_start, self.buffer = start, block if len(block) <= 65536 else b""
            data = block[:end - start]
        self.position = end
        return data


def file_extension(name):
    return "." + name.rsplit(".", 1)[-1].lower()


def page_order(entry):
    return [int(part) if part.isascii() and part.isdigit() else part
            for part in re.split(r"([0-9]+)", entry.filename.lower())]


@cache
def open_archive(issue):
    post = f"{SITE}/marvel/the-amazing-spider-man-{issue}-2026/"
    parser = DownloadLink()
    with fetch(post) as response:
        parser.feed(response.read(2 * 1024 * 1024).decode("utf-8"))
    if not parser.url:
        raise BadZipFile("GetComics has no archive link for this issue")
    reader = ArchiveRanges(parser.url, post)
    archive = ZipFile(reader)
    pages = sorted((entry for entry in archive.infolist()
                    if file_extension(entry.filename) in IMAGE_TYPES
                    and 0 < entry.file_size <= MAX_PAGE
                    and not any(part.startswith(".") or part == "__MACOSX"
                                for part in re.split(r"[/\\]", entry.filename))), key=page_order)
    if not pages:
        raise BadZipFile("The issue has no supported images")
    return archive, pages


def issue_archive(issue):
    with ISSUE_LOCKS[issue]:
        return open_archive(issue)


def modules(origin, bundle=None):
    storage = f"""
const series = {{ id: 'asm-2025', name: {json.dumps(TITLE)}, poster: {json.dumps(COVER)} }};
const issues = {json.dumps(ISSUES)};
const origin = {json.dumps(origin)};
const numbers = Object.keys(issues).reverse();
const matches = query => {{
  const q = query.toLowerCase();
  return /spider|\\basm\\b/.test(q) || numbers.some(number => q.includes(number));
}};
const pages = id => Array.from({{length: issues[id] || 0}}, (_, i) => origin + '/page/' + id + '/' + (i + 1));
"""
    if bundle is not None:
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        manifest["scrapers"].insert(0, {
            "id": "asmlegacy", "name": "Amazing Spider-Man", "version": "1",
            "filename": "asm-legacy.js", "supportedTypes": ["comic"], "resources": ["catalog", "meta", "stream"],
            "catalogs": [
                {"id": "legacy", "name": "Legacy issues", "type": "comic"},
                {"id": "search", "name": "Search", "type": "comic", "extra": [{"name": "search", "isRequired": True}]},
            ],
        })
        return {
            "/manifest.json": json.dumps(manifest),
            "/providers.js": (bundle / "providers.js").read_text(encoding="utf-8"),
            "/asm-legacy.js": storage + """
exports.getCatalog = ({page, search}) => ({metas: page === 1 && (!search || matches(search)) ? [series] : []});
exports.getMeta = ({id}) => id === series.id ? {meta: {
  ...series, videos: numbers.map(number => ({id: number, title: 'Issue #' + number, episode: Number(number)}))
}} : null;
exports.getStreams = id => pages(id).map(url => ({url}));
""",
        }
    prefix = "/dist/asmlegacy/"
    return {
        "/manifest.json": json.dumps([{"value": "asmlegacy", "display_name": "Amazing Spider-Man",
                                       "version": "1", "type": "comic"}]),
        prefix + "catalog.js": "exports.catalog = [{title: 'Legacy issues', filter: 'issues'}];",
        prefix + "posts.js": storage + """
const item = {link: series.id, title: series.name, image: series.poster};
exports.getPosts = ({page}) => page === 1 ? [item] : [];
exports.getSearchPosts = ({page, searchQuery}) => page === 1 && matches(searchQuery) ? [item] : [];
""",
        prefix + "meta.js": storage + """
exports.getMeta = ({link}) => link === series.id ? {
  title: series.name, image: series.poster,
  linkList: [{directLinks: numbers.map(number => ({
    link: number, title: 'Issue #' + number, chapterNumber: Number(number)
  }))}]
} : null;
""",
        prefix + "stream.js": storage + """
exports.getPages = ({link}) => pages(link).map(imageUrl => ({imageUrl}));
""",
    }


def handler(origin, bundle=None):
    files = modules(origin, bundle)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = urlsplit(self.path).path
            if route in files:
                mime = "application/json" if route.endswith(".json") else "text/javascript"
                return self.reply(mime, files[route].encode())
            match = re.fullmatch(r"/page/(\d{4})/([1-9]\d{0,2})", route)
            if not match:
                return self.send_error(404)
            issue, number = map(int, match.groups())
            if issue not in ISSUES or number > ISSUES[issue]:
                return self.send_error(404)
            try:
                archive, pages = issue_archive(issue)
                page = pages[number - 1]
                content = archive.read(page)
            except (OSError, ValueError, BadZipFile, IndexError) as error:
                print(f"Issue #{issue}, page {number}: {error}", file=sys.stderr, flush=True)
                return self.send_error(502, "Could not read the upstream comic page")
            self.reply(IMAGE_TYPES[file_extension(page.filename)], content)

        def reply(self, mime, content):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "private, max-age=86400" if mime.startswith("image/") else "no-store")
            self.end_headers()
            self.wfile.write(content)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8774)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--public-host", help="Address to use for reader images when serving another device")
    parser.add_argument("--bundle", type=Path, help="Directory containing the main comic pack")
    parser.add_argument("--check-pages", action="store_true", help="Check page counts at the source")
    args = parser.parse_args()
    if args.check_pages:
        for issue, expected in ISSUES.items():
            count = len(issue_archive(issue)[1])
            if count != expected:
                raise SystemExit(f"Issue #{issue} has {count} pages, expected {expected}")
            print(issue, count, flush=True)
        return
    if args.host == "0.0.0.0" and not args.public_host:
        parser.error("--public-host is required when serving another device")
    origin = f"http://{args.public_host or args.host}:{args.port}"
    with ThreadingHTTPServer((args.host, args.port), handler(origin, args.bundle)) as server:
        print(f"Paste {origin}/manifest.json in VyseTV Settings > Addons.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
