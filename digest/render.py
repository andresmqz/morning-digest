"""Turns the finished issue into:
- a plain HTML page + RSS feed (for KOReader on the Kindle), and
- the pieces the EPUB/OPDS builder needs (for CrossInk on the Xteink X3).
All markup here is also valid XHTML, so the same fragments go into the EPUB.
"""
from email.utils import format_datetime
from html import escape

FOOTER = ("Summaries are condensed by an AI model from the sources named under each story. "
          "Market data: Yahoo Finance, previous close vs the close before.")

CSS = """
 body { font-family: Georgia, serif; line-height: 1.5; }
 h1 { margin-bottom: 0; } h2 { border-bottom: 1px solid #000; padding-bottom: .15em; margin-top: 1.6em; }
 h3 { margin-bottom: .2em; } p { margin-top: .2em; }
 .src { font-size: .8em; color: #555; } .meta { color: #555; }
 blockquote.quote { margin: 1.2em 0 1.6em; padding: .2em 1em; border-left: 3px solid #000; font-style: italic; font-size: 1.05em; }
 blockquote.quote .src { font-style: normal; }
 .tr { font-style: italic; border-left: 2px solid #999; padding-left: .7em; }
 table.markets { border-collapse: collapse; width: 100%; font-size: .9em; }
 table.markets td, table.markets th { padding: .15em .4em; text-align: right; border-bottom: 1px solid #ccc; }
 table.markets td:first-child, table.markets th:first-child { text-align: left; }
"""


def _words(text: str) -> int:
    return len(text.split())


def issue_chapters(markets: list[dict], sections: list[dict], long_read: dict | None,
                   wpm: int, quote: dict | None, epub: bool = False) -> tuple[list[dict], int]:
    """Returns ([{id, title, html}], word_count). One chapter per section, so the X3 gets a real table of contents."""
    chapters, words = [], 0

    # Opening chapter: quote + in brief
    opening = []
    if quote:
        opening.append(f'<blockquote class="quote"><p>“{escape(quote["text"])}”</p>'
                       f'<p class="src">— Marcus Aurelius, <i>Meditations</i>, Book {escape(quote["book"])}</p></blockquote>')
        words += _words(quote["text"])
    brief = []
    for sec in sections[:3]:
        brief += sec["stories"][:2]
    if brief:
        opening.append("<h2>In brief</h2><ul>")
        for st in brief:
            opening.append(f"<li>{escape(st['headline'])}</li>")
            words += _words(st["headline"])
        opening.append("</ul>")
    if opening:
        chapters.append({"id": "today", "title": "Today", "html": "\n".join(opening)})

    for sec in sections:
        body = [f'<h2 id="{sec["id"]}">{escape(sec["title"])}</h2>']
        if sec["id"] == "markets" and markets:
            body.append('<table class="markets"><tr><th>Market</th><th>Last</th><th>1 day</th></tr>')
            for m in markets:
                sign = "+" if m["change"] >= 0 else "−"
                body.append(
                    f"<tr><td>{escape(m['name'])}</td><td>{escape(m['value'])}</td>"
                    f"<td>{sign}{abs(m['change']):.2f}%</td></tr>"
                )
            body.append("</table>")
            words += 3 * len(markets)
        if sec.get("note"):
            body.append(f"<p><b>Market note.</b> {escape(sec['note'])}</p>")
            words += _words(sec["note"])
        for st in sec["stories"]:
            body.append(f"<h3>{escape(st['headline'])}</h3>")
            body.append(f"<p>{escape(st['summary'])}</p>")
            if st.get("summary_tr"):
                tr_head = f"<b>{escape(st['headline_tr'])}</b><br/>" if st.get("headline_tr") else ""
                lang = escape(sec.get("lang", "") or "und")
                body.append(f'<p class="tr" lang="{lang}" xml:lang="{lang}">{tr_head}{escape(st["summary_tr"])}</p>')
                words += _words(st.get("headline_tr", "")) + _words(st["summary_tr"])
            body.append(f'<p class="src">{escape(", ".join(st["sources"]))}</p>')
            words += _words(st["headline"]) + _words(st["summary"])
        chapters.append({"id": sec["id"], "title": sec["title"], "html": "\n".join(body)})

    if long_read:
        mins = max(1, round(long_read["words"] / wpm)) if long_read.get("words", 0) > 300 else None
        meta = f"{escape(long_read['source'])}" + (f" · about {mins} min" if mins else "")
        body = ['<h2 id="longread">Today\'s long read</h2>',
                f"<h3>{escape(long_read['title'])}</h3>",
                f'<p class="src">{meta}</p>']
        if long_read.get("blurb"):
            body.append(f"<p>{escape(long_read['blurb'])}</p>")
        if epub:
            body.append(f'<p class="src">Read it at {escape(long_read["link"])}</p>')
        else:
            body.append("<p><i>Downloaded as its own article next to this issue.</i></p>")
        chapters.append({"id": "longread", "title": "Long read", "html": "\n".join(body)})

    return chapters, words


def render_issue(title: str, date_label: str, markets: list[dict], sections: list[dict],
                 long_read: dict | None, wpm: int, quote: dict | None = None) -> tuple[str, int]:
    chapters, words = issue_chapters(markets, sections, long_read, wpm, quote)
    minutes = max(1, round(words / wpm))
    body = "\n".join(c["html"] for c in chapters)
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{escape(title)} — {escape(date_label)}</title>
<style>{CSS} body {{ max-width: 38em; margin: 1.5em auto; padding: 0 1em; }}</style></head>
<body><article>
<h1>{escape(title)}</h1>
<p class="meta">{escape(date_label)} · {minutes} min read</p>
{body}
<p class="src">{FOOTER}</p>
</article></body></html>"""
    return doc, minutes


def render_feed(title: str, site_url: str, entries: list[dict]) -> str:
    """entries: dicts with title, link, guid, date (datetime), description"""
    items = []
    for e in entries:
        items.append(f"""<item>
<title>{escape(e['title'])}</title>
<link>{escape(e['link'])}</link>
<guid isPermaLink="false">{escape(e['guid'])}</guid>
<pubDate>{format_datetime(e['date'])}</pubDate>
<description>{escape(e.get('description', ''))}</description>
</item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>{escape(title)}</title>
<link>{escape(site_url)}</link>
<description>Daily digest</description>
{chr(10).join(items)}
</channel></rss>
"""


def render_index(title: str, issues: list[str]) -> str:
    links = "\n".join(f'<li><a href="{d}.html">{d}</a> · <a href="epub/morning-edition-{d}.epub">EPUB</a></li>'
                      for d in issues)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/><title>{escape(title)}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"/></head>
<body style="font-family: Georgia, serif; max-width: 38em; margin: 2em auto; padding: 0 1em">
<h1>{escape(title)}</h1><p><a href="feed.xml">RSS feed (KOReader)</a> · <a href="opds.xml">OPDS catalog (Xteink)</a></p>
<ul>{links}</ul></body></html>"""
