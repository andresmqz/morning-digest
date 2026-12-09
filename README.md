# Morning Edition — a daily digest for KOReader

Every morning a GitHub Action:

1. reads ~25 RSS feeds across World, Markets, AI & Tech, Crypto, Belgium and Coffee
2. has a light LLM **group duplicate stories** (3 outlets reporting the same thing → 1 story) and pick the most important ones
3. pulls the full text of up to 3 sources per story and has the LLM **condense** them: facts only, attributed, no interpretation
4. adds a market table straight from Yahoo Finance (numbers never go through the LLM)
5. picks one long-form essay, and links it rather than copying it
6. publishes a plain HTML issue + an RSS feed on GitHub Pages

Your Kindle's KOReader News Downloader grabs the feed when the Kindle wakes up. You get the digest (~10 min) plus the essay as two articles.

## Setup (one time, ~15 min)

### 1. Get an API key
- **Gemini (default, cheapest):** create a key at https://aistudio.google.com/apikey
- or **Claude:** create a key at https://console.anthropic.com and set the repo variable `LLM_PROVIDER` to `anthropic` (step 3)

### 2. Create the repo
1. On GitHub create a new **public** repo called `morning-digest` (free GitHub Pages needs a public repo; the issues only contain summaries and links).
2. Upload everything in this folder, including the hidden `.github` folder. Easiest: GitHub Desktop, or `git init && git add . && git commit -m init && git push`.

### 3. Add the key
Repo → **Settings → Secrets and variables → Actions**
- *Secrets* tab → New secret `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`)
- optional, *Variables* tab → `LLM_PROVIDER` = `anthropic`

### 4. Turn on Pages
Repo → **Settings → Pages** → Source: *Deploy from a branch* → Branch `main`, folder `/docs` → Save.

### 5. Run it once
Repo → **Actions → Morning digest → Run workflow**. After ~3–5 minutes, open
`https://YOUR-USERNAME.github.io/morning-digest/` to see the first issue.
If a feed fails, the log shows `! feed failed: …`. Swap that URL in `config.yaml`.

### 6. Kindle / KOReader
1. Put `koreader/feed_config.lua` (with your username filled in) at `koreader/news/feed_config.lua` on the Kindle, or add the URL via *Tools → News downloader → Settings → Edit news feeds*.
2. *Settings → Network → Action when Wi-Fi is off* → **turn on**.
3. *Tools → Profiles → New* → add action **Download news** → set auto-execute **on wake-up**.
4. In News downloader settings, turn on deleting older items so old issues don't pile up.

## Customizing (all in `config.yaml`)
- **Length:** `max_stories` × `words_per_story` per section. The total is set to ~2,000 words ≈ 10 min.
- **Sources:** add or remove feeds per section. Anything with RSS works.
- **New section:** copy a block, give it an `id`, `title`, `scope` (tells the editor what belongs there) and feeds.
- **Markets:** any Yahoo Finance ticker.
- **Moving to Belgium:** set `timezone: Europe/Brussels` and change the cron in `.github/workflows/digest.yml` to `0 5 * * *`.
- **Dutch later:** add a section with Dutch-language output by changing its summary instruction. Ask Claude.

## Run locally
```bash
pip install -r requirements.txt
GEMINI_API_KEY=... python -m digest     # writes docs/YYYY-MM-DD.html
```
