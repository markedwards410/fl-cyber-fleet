#!/usr/bin/env python3
"""Refresh data/ticker.json from the public Google News RSS feed.

Uses only the Python standard library. Headlines are copied verbatim from the
feed (title, publisher, date, link). The curated Florida status block is kept
as-is. The file is rewritten only when the headline list actually changes, so
the daily workflow makes no commit on quiet days.
"""
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

FEED = (
    "https://news.google.com/rss/search?"
    "q=%22Tesla+Robotaxi%22+OR+%22Tesla+Cybercab%22+Florida"
    "&hl=en-US&gl=US&ceid=US:en"
)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "ticker.json")
MAX_HEADLINES = 8
MAX_AGE_DAYS = 120

SKIP_WORDS = ("licensable picture", "stock photo")


def fetch(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; flcyberfleet-ticker/1.0; +https://flcyberfleet.com/)",
            "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def relevant(title):
    t = title.lower()
    if any(w in t for w in SKIP_WORDS):
        return False
    return ("robotaxi" in t or "cybercab" in t) and (
        "florida" in t or "miami" in t or "tampa" in t or "orlando" in t
        or "jacksonville" in t or " fl" in t
    )


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    now = datetime.now(timezone.utc)
    seen = set()
    rows = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        src_el = item.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if not title or not link or not pub:
            continue
        # Google News appends " - Publisher" to titles; drop it for display.
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        try:
            dt = parsedate_to_datetime(pub)
        except (TypeError, ValueError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if (now - dt).days > MAX_AGE_DAYS:
            continue
        if not relevant(title + " " + source):
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "title": title,
            "source": source,
            "date": dt.astimezone(timezone.utc).strftime("%Y-%m-%d"),
            "url": link,
            "_ts": dt.timestamp(),
        })
    rows.sort(key=lambda r: r["_ts"], reverse=True)
    for r in rows:
        del r["_ts"]
    return rows[:MAX_HEADLINES]


def main():
    try:
        with open(OUT, encoding="utf-8") as f:
            current = json.load(f)
    except (OSError, ValueError):
        current = {}

    try:
        headlines = parse(fetch(FEED))
    except Exception as exc:  # network or parse failure: keep the last good file
        print("Ticker fetch failed, keeping existing data:", exc, file=sys.stderr)
        return 0

    if not headlines:
        print("No matching headlines returned; keeping existing data.", file=sys.stderr)
        return 0

    if current.get("headlines") == headlines:
        print("No headline changes.")
        return 0

    current["headlines"] = headlines
    current["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    current["headline_source"] = "Google News RSS: \"Tesla Robotaxi\" OR \"Tesla Cybercab\" Florida"
    current["headline_source_url"] = FEED
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("Updated", OUT, "with", len(headlines), "headlines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
