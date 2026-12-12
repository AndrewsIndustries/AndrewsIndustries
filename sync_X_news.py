"""Refresh the ticker's static cache from public RSS and Atom feeds."""

import hashlib
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import URLError
from urllib.request import Request, urlopen

FEEDS = {
    "BBC WORLD": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "GOOGLE NEWS": "https://news.google.com/rss/search?q=geopolitics%20OR%20conflict&hl=en-US&gl=US&ceid=US:en",
    "USGS": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_week.atom",
}
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "x_news.json")
ATOM = "{http://www.w3.org/2005/Atom}"


def clean_text(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", text or "")).split())


def parse_date(value):
    if not value:
        return ""
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
        except (TypeError, ValueError, IndexError, OverflowError):
            return ""
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_feed(content, source):
    root = ET.fromstring(content)
    if root.tag == "rss":
        if root.find("channel") is None:
            raise ValueError("RSS channel is missing")
        entries = root.findall("./channel/item")
        atom = False
    elif root.tag == ATOM + "feed":
        entries = root.findall(ATOM + "entry")
        atom = True
    else:
        raise ValueError("Response is not an RSS or Atom feed")

    items = []
    for entry in entries[:5]:
        if atom:
            headline = clean_text(entry.findtext(ATOM + "title"))
            link_element = next(
                (link for link in entry.findall(ATOM + "link")
                 if link.get("rel", "alternate") == "alternate" and link.get("href")),
                None,
            )
            link = link_element.get("href", "") if link_element is not None else ""
            published = entry.findtext(ATOM + "published") or entry.findtext(ATOM + "updated")
        else:
            headline = clean_text(entry.findtext("title"))
            link = (entry.findtext("link") or "").strip()
            published = entry.findtext("pubDate")
        if not headline or not link.startswith(("https://", "http://")):
            continue
        items.append({
            "id": hashlib.sha256(link.encode()).hexdigest(),
            "timestamp_z": parse_date(published),
            "link": link,
            "source": source,
            "headline": headline,
        })
    if entries and not items:
        raise ValueError("Feed contains no usable entries")
    return items


def sync_x_news():
    """Write successful updates, retaining cached items for failed sources."""
    try:
        with open(OUTPUT_FILE, encoding="utf-8") as file:
            previous = json.load(file)
        if not isinstance(previous, list):
            raise ValueError("Cached feed must be a JSON array")
    except FileNotFoundError:
        previous = []

    items = []
    fresh_items = 0
    for source, url in FEEDS.items():
        try:
            request = Request(url, headers={"User-Agent": "AndrewsIndustriesFeedSync/1.0"})
            with urlopen(request, timeout=15) as response:
                feed_items = parse_feed(response.read(), source)
            items.extend(feed_items)
            fresh_items += len(feed_items)
            print(f"[+] {source}: {len(feed_items)} items")
        except (URLError, OSError, ET.ParseError, ValueError) as error:
            print(f"[!] {source} failed: {error}", file=sys.stderr)
            items.extend(item for item in previous
                         if isinstance(item, dict) and item.get("source") == source)

    if not fresh_items:
        raise RuntimeError("No usable feed updates; existing cache was not changed")

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    temporary = OUTPUT_FILE + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(items, file, indent=2, ensure_ascii=False)
            file.write("\n")
        os.replace(temporary, OUTPUT_FILE)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    print(f"[+] Feed sync complete: {len(items)} items")


if __name__ == "__main__":
    sync_x_news()
