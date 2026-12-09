"""Reading RSS feeds and pulling the full text of articles."""
import calendar
import html
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit

import feedparser
import requests
import trafilatura

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
SKIP_PATTERNS = re.compile(r"/live/|live-updates|/video/|/videos/|/podcast|/av/|/sport/|/quiz", re.I)


def clean(text: str, limit: int | None = None) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return text


def normalize(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), "", ""))


def fetch_feed(feed: dict, cutoff_ts: float) -> list[dict]:
    url, name = feed["url"], feed.get("name")
    try:
        resp = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
    except Exception as e:
        print(f"  ! feed failed: {url} ({e})")
        return []
    source = name or clean(parsed.feed.get("title", "")) or urlsplit(url).netloc
    items = []
    for e in parsed.entries[:50]:
        link, title = e.get("link"), clean(e.get("title", ""))
        if not link or not title or SKIP_PATTERNS.search(link):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        ts = calendar.timegm(t) if t else None
        if ts and ts < cutoff_ts:
            continue
        content = clean(e["content"][0].get("value", "")) if e.get("content") else ""
        items.append({
            "title": title,
            "link": link,
            "source": source,
            "desc": clean(e.get("summary", ""), 350),
            "feed_text": content,
            "ts": ts or 0,
        })
    print(f"  {source}: {len(items)} items")
    return items


def fetch_feeds(feeds: list[dict], cutoff_ts: float) -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = list(pool.map(lambda f: fetch_feed(f, cutoff_ts), feeds))
    seen, items = set(), []
    for batch in batches:
        for it in batch:
            key = normalize(it["link"])
            if key not in seen:
                seen.add(key)
                items.append(it)
    items.sort(key=lambda i: i["ts"], reverse=True)
    return items


def article_text(item: dict, max_chars: int = 5000) -> str:
    """Full article text; falls back to whatever the feed gave us (paywalls, blocks)."""
    text = ""
    try:
        r = requests.get(item["link"], headers={"User-Agent": UA}, timeout=25)
        if r.ok:
            text = trafilatura.extract(r.text, include_comments=False, include_tables=False) or ""
    except Exception:
        pass
    if len(text) < 400:
        text = item.get("feed_text") or item.get("desc", "")
    return text[:max_chars]
