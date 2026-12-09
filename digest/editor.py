"""The two LLM jobs: (1) group duplicate stories and pick the important ones, (2) condense each story."""
import re
from concurrent.futures import ThreadPoolExecutor

from .fetch import article_text

SELECT_SYSTEM = (
    "You are the editor of a short daily news briefing. You select and group stories. "
    "You never add commentary."
)

SUMMARY_SYSTEM = """You condense news reports for a daily briefing.
Rules:
- Report only what the sources state. Do not interpret, speculate, predict, editorialise, or add background the sources do not contain.
- No judgemental or dramatic adjectives unless they are inside a quote.
- Attribute claims, allegations and disputed figures to whoever made them.
- Keep the essential facts: who, what, where, when, key numbers, and next steps if the sources give them.
- If sources disagree on a fact, give both versions with attribution.
- Write in plain English even when the sources are in another language. One paragraph, no bullet points."""

LONGREAD_SYSTEM = "You pick one essay for a curious, well-read generalist. You describe it neutrally."


def select_stories(llm, section: dict, items: list[dict], covered: list[str]) -> list[dict]:
    if not items:
        return []
    items = items[:90]  # enough for a day; keeps the prompt small
    lines = [f"[{i}] ({it['source']}) {it['title']} — {it['desc'][:220]}" for i, it in enumerate(items)]
    covered_txt = "\n".join(f"- {h}" for h in covered) or "none"
    prompt = f"""Section: {section['title']} (scope: {section['scope']})

Below are {len(items)} items from several outlets.

1. Group items that report the same story or event, including follow-ups of the same event.
2. Drop opinion and analysis columns, live blogs, podcasts, reviews, how-tos, deals and shopping, sponsored posts, sport, celebrity gossip, and anything outside the section scope.
3. Drop stories that are already covered by these headlines from earlier sections:
{covered_txt}
{('Editor instructions for this section (follow strictly): ' + section['notes'].strip() + chr(10)) if section.get('notes') else ''}4. Rank what is left by significance for a reader who wants to stay informed on this section's scope. Stories reported by several outlets usually matter more.

Return the top {section['max_stories']} at most, most important first:
{{"stories": [{{"headline": "neutral factual headline, max 12 words", "items": [item numbers, best source first]}}]}}

Items:
""" + "\n".join(lines)
    try:
        data = llm.json(SELECT_SYSTEM, prompt, max_tokens=1500)
    except Exception as e:
        print(f"  ! selection failed for {section['id']}: {e}")
        return []
    raw = data.get("stories", []) if isinstance(data, dict) else data
    stories = []
    for s in (raw or [])[: section["max_stories"]]:
        if not isinstance(s, dict):
            continue
        idx = []
        for ref in s.get("items") or s.get("item_numbers") or s.get("ids") or []:
            # models sometimes return 3, "3", "[3]" or {"id": 3}
            if isinstance(ref, dict):
                ref = ref.get("id", ref.get("item", ""))
            m = re.search(r"\d+", str(ref))
            if m and int(m.group()) < len(items) and int(m.group()) not in idx:
                idx.append(int(m.group()))
        headline = s.get("headline") or s.get("title")
        if idx and headline:
            stories.append({"headline": headline, "items": [items[i] for i in idx]})
    if not stories:
        print(f"  ! no usable stories in selection for {section['id']}; model returned: {str(data)[:600]}")
    return stories


def summarize_story(llm, story: dict, words: int, translate: str | None = None) -> dict | None:
    sources = story["items"][:3]
    blocks = []
    for n, it in enumerate(sources, 1):
        blocks.append(f"Source {n} — {it['source']} — {it['title']}\n{article_text(it)}")
    if translate:
        fmt = ('{"headline": "neutral factual headline, max 12 words", "summary": "...", '
               '"headline_translation": "...", "summary_translation": "..."}')
        extra = (f"\nAlso translate the headline and the summary into {translate}. The translation must say exactly "
                 "what the English says, in plain, everyday language with short sentences, suitable for a learner.")
    else:
        fmt = '{"headline": "neutral factual headline, max 12 words", "summary": "..."}'
        extra = ""
    prompt = f"""Story: {story['headline']}

Combine the sources below into one summary in English of about {words} words (never more than {words + 25}).{extra}
Return {fmt}

""" + "\n\n---\n\n".join(blocks)
    try:
        data = llm.json(SUMMARY_SYSTEM, prompt, max_tokens=1400 if translate else 700)
    except Exception as e:
        print(f"  ! summary failed: {story['headline']} ({e})")
        return None
    if not (data.get("summary") or "").strip():
        print(f"  ! empty summary for '{story['headline']}'; model returned: {str(data)[:300]}")
    names = []
    for it in story["items"]:
        if it["source"] not in names:
            names.append(it["source"])
    return {
        "headline": data.get("headline") or story["headline"],
        "summary": data.get("summary", "").strip(),
        "sources": names,
        "link": story["items"][0]["link"],
        "headline_tr": (data.get("headline_translation") or "").strip() if translate else "",
        "summary_tr": (data.get("summary_translation") or "").strip() if translate else "",
    }


def summarize_all(llm, stories: list[dict], words: int, parallel: int, translate: str | None = None) -> list[dict]:
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        results = list(pool.map(lambda s: summarize_story(llm, s, words, translate), stories))
    return [r for r in results if r and r["summary"]]


def pick_long_read(llm, items: list[dict], history: set[str]) -> dict | None:
    items = [i for i in items if i["link"] not in history][:40]
    if not items:
        return None
    lines = [f"[{i}] ({it['source']}) {it['title']} — {it['desc'][:250]}" for i, it in enumerate(items)]
    prompt = (
        "Pick the single most rewarding long-form essay from this list. Skip newsletters, round-ups, "
        "book lists, event notices and anything that is not a standalone essay.\n"
        'Return {"item": number, "blurb": "one neutral sentence on what the piece is about"}\n\n'
        + "\n".join(lines)
    )
    try:
        data = llm.json(LONGREAD_SYSTEM, prompt, max_tokens=300)
        it = items[int(data["item"])]
    except Exception as e:
        print(f"  ! long read pick failed: {e}")
        return None
    text = article_text(it, max_chars=200_000)
    return {**it, "blurb": data.get("blurb", ""), "words": len(text.split())}


NOTE_SYSTEM = (
    "You write the short market note at the top of a daily briefing. Factual and neutral: "
    "no predictions, no advice, no adjectives of judgement."
)


def market_note(llm, markets: list[dict], items: list[dict], words: int = 80) -> str:
    if not markets:
        return ""
    table = "\n".join(f"- {m['name']}: {m['value']} ({m['change']:+.2f}% vs previous close)" for m in markets)
    heads = "\n".join(f"- ({it['source']}) {it['title']} — {it['desc'][:200]}" for it in items[:40])
    prompt = f"""Market data (latest close vs the close before):
{table}

Recent market headlines:
{heads}

Write a market note of about {words} words: how the main markets moved and, where the headlines say so,
what drove the moves (attribute it, e.g. "according to CNBC"). Only use figures from the market data above;
do not calculate or invent other numbers. If the headlines do not explain a move, just state the move.
Return {{"note": "..."}}"""
    try:
        return (llm.json(NOTE_SYSTEM, prompt, max_tokens=500).get("note") or "").strip()
    except Exception as e:
        print(f"  ! market note failed: {e}")
        return ""
