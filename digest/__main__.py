"""Build today's issue:  python -m digest   (writes into docs/, which GitHub Pages serves)."""
import argparse
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .editor import market_note, pick_long_read, select_stories, summarize_all
from .fetch import fetch_feeds
from .llm import LLM
from .markets import fetch_markets
from .epub import render_opds, write_epub
from .render import issue_chapters, render_feed, render_index, render_issue

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"


def site_url(cfg: dict) -> str:
    if cfg.get("site_url"):
        return cfg["site_url"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        if name.lower() == f"{owner.lower()}.github.io":
            return f"https://{owner.lower()}.github.io/"
        return f"https://{owner.lower()}.github.io/{name}/"
    return "http://localhost:8000/"


def daily_quote(cfg: dict, now) -> dict | None:
    """A different quote each day: walks a fixed shuffled order, so no repeats until the list is used up."""
    path = cfg.get("daily_quote")
    if not path:
        return None
    try:
        quotes = json.loads((ROOT / path).read_text(encoding="utf-8"))["quotes"]
    except Exception as e:
        print(f"  ! quote file unreadable: {e}")
        return None
    order = list(range(len(quotes)))
    random.Random(1634).shuffle(order)
    return quotes[order[now.date().toordinal() % len(quotes)]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text())
    tz = ZoneInfo(cfg.get("timezone", "UTC"))
    now = datetime.now(tz)
    date_id = now.strftime("%Y-%m-%d")
    date_label = now.strftime("%A %-d %B %Y")
    OUT.mkdir(exist_ok=True)
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    if scheduled and (OUT / f"{date_id}.html").exists():
        print(f"Issue {date_id} already exists; this backup run has nothing to do.")
        return
    llm = LLM(cfg.get("llm", {}))
    parallel = cfg.get("llm", {}).get("max_parallel", 4)
    OUT.mkdir(exist_ok=True)

    state_path = OUT / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    history = set(state.get("long_reads", []))

    print("Markets…")
    markets = fetch_markets(cfg.get("markets", []))

    sections, covered = [], []
    for sec in cfg["sections"]:
        print(f"Section: {sec['title']}")
        hours = sec.get("lookback_hours", cfg.get("lookback_hours", 26))
        items = fetch_feeds(sec["feeds"], time.time() - hours * 3600)
        stories = select_stories(llm, sec, items, covered)
        done = summarize_all(llm, stories, sec.get("words_per_story", 80), parallel, sec.get("translate_to"))
        covered += [s["headline"] for s in done]
        print(f"  -> {len(done)} stories")
        note = market_note(llm, markets, items) if sec.get("market_note") else ""
        if done or note or (sec["id"] == "markets" and markets):
            sections.append({"id": sec["id"], "title": sec["title"], "stories": done,
                             "lang": sec.get("lang", ""), "note": note})

    long_read = None
    today = state.get("today", {})
    if today.get("date") == date_id and today.get("long_read"):
        long_read = today["long_read"]
        print(f"Long read: keeping today's pick ({long_read['title']})")
    elif cfg.get("long_read"):
        print("Long read…")
        lr = cfg["long_read"]
        items = fetch_feeds(lr["feeds"], time.time() - lr.get("lookback_days", 10) * 86400)
        long_read = pick_long_read(llm, items, history)

    quote = daily_quote(cfg, now)
    title = cfg.get("title", "Morning Edition")
    page, minutes = render_issue(title, date_label, markets, sections, long_read,
                                 cfg.get("reading_wpm", 230), quote)
    (OUT / f"{date_id}.html").write_text(page, encoding="utf-8")
    print(f"Wrote docs/{date_id}.html ({minutes} min read)")

    base = site_url(cfg)

    # EPUB + OPDS catalog for the Xteink X3 (CrossInk)
    if cfg.get("epub", True):
        book_title = f"{title} - {now.strftime('%a %-d %b %Y')}"
        chapters, _ = issue_chapters(markets, sections, long_read, cfg.get("reading_wpm", 230), quote, epub=True)
        write_epub(OUT / "epub" / f"morning-edition-{date_id}.epub", book_title, date_id, date_label, minutes, chapters)
        catalog = state.setdefault("issues", {})
        catalog[date_id] = {"title": book_title, "minutes": minutes,
                            "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        listed = [dict(date_id=d, **catalog[d]) for d in sorted(catalog, reverse=True)
                  if (OUT / "epub" / f"morning-edition-{d}.epub").exists()][: cfg.get("opds_issues", 14)]
        (OUT / "opds.xml").write_text(render_opds(title, base, listed), encoding="utf-8")
        print(f"Wrote docs/epub/morning-edition-{date_id}.epub and docs/opds.xml ({len(listed)} issues)")
    entries = [{
        "title": f"{title} – {now.strftime('%a %-d %b')}",
        "link": f"{base}{date_id}.html",
        "guid": f"digest-{date_id}",
        "date": now,
        "description": f"{minutes} min read",
    }]
    if long_read:
        entries.append({
            "title": long_read["title"],
            "link": long_read["link"],
            "guid": f"longread-{date_id}",
            "date": now,
            "description": long_read.get("blurb", ""),
        })
        history.add(long_read["link"])
        state["today"] = {"date": date_id, "long_read": long_read}
    (OUT / "feed.xml").write_text(render_feed(title, base, entries), encoding="utf-8")

    issues = sorted((p.stem for p in OUT.glob("20*.html")), reverse=True)
    (OUT / "index.html").write_text(render_index(title, issues[:60]), encoding="utf-8")
    state["long_reads"] = list(history)[-200:]
    state_path.write_text(json.dumps(state, indent=1))
    (OUT / ".nojekyll").touch()


if __name__ == "__main__":
    main()
