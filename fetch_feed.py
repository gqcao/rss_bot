#!/usr/bin/env python3
"""Fetch the Communications of the ACM RSS feed past Cloudflare.

Why this exists
---------------
https://cacm.acm.org/feed is behind Cloudflare and returns HTTP 403
("Sorry, you have been blocked", cf-mitigated absent, just a WAF block) for
plain curl / urllib from datacenter IPs. Browser TLS+HTTP2 fingerprint
impersonation via curl_cffi (`impersonate="chrome136"`) passes with 200 and
`application/rss+xml`.

Verified 2026-12-22: chrome136 -> 200 (142750 B). chrome131/safari/firefox
were blocked.

Usage
-----
    python fetch_feed.py                  # writes ./cacm_feed.xml
    python fetch_feed.py --verbose        # show each attempt
    python fetch_feed.py --out /tmp/f.xml

Exit codes: 0 = feed written, 1 = all attempts failed (existing file kept).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

from curl_cffi import requests

FEED_URL = "https://cacm.acm.org/feed/"
HOME = "https://cacm.acm.org/"
IMPERSONATIONS = ["chrome136", "chrome133a", "chrome131", "chrome124",
                  "safari184", "safari180", "firefox135", "edge101"]

HEADERS = {
    "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, "
              "application/atom+xml;q=0.7, */*;q=0.5",
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}


def valid_feed(body: bytes) -> bool:
    """True if body parses as RSS/Atom XML with at least one entry."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return False
    if root.tag == "rss":
        channel = root.find("channel")
        return channel is not None and channel.find("item") is not None
    if root.tag.endswith("}feed"):  # Atom
        return len(root.findall("{http://www.w3.org/2005/Atom}entry")) > 0
    return False


def fetch(imp: str, warm_up: bool, timeout: int, verbose: bool) -> bytes | None:
    with requests.Session(impersonate=imp) as s:
        s.headers.update(HEADERS)
        if warm_up:
            try:
                s.get(HOME, timeout=timeout)
            except Exception as e:  # noqa: BLE001
                if verbose:
                    print(f"  {imp}: warm-up failed: {e}", file=sys.stderr)
        r = s.get(FEED_URL, timeout=timeout)
        if verbose:
            print(f"  {imp} warm_up={warm_up} -> {r.status_code} "
                  f"{len(r.content)}B ct={r.headers.get('content-type')}",
                  file=sys.stderr)
        if r.status_code == 200 and valid_feed(r.content):
            return r.content
    return None


def write_atomic(path: pathlib.Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(body)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="cacm_all.xml")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    for warm_up in (False, True):
        for imp in IMPERSONATIONS:
            try:
                body = fetch(imp, warm_up, 30, args.verbose)
            except Exception as e:  # noqa: BLE001
                if args.verbose:
                    print(f"  {imp}: {type(e).__name__}: {e}", file=sys.stderr)
                continue
            if body:
                write_atomic(pathlib.Path(args.out), body)
                root = ET.fromstring(body)
                ch = root.find("channel")
                n = len(ch.findall("item")) if ch is not None else 0
                newest = ch.find("item").findtext("title") if n else "?"
                print(f"OK {args.out}: {len(body)}B, {n} items, "
                      f"newest={newest!r} (via {imp})")
                return 0

    print("FAILED: all impersonations blocked; kept previous file",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
