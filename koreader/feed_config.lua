-- Copy to the Kindle as: koreader/news/feed_config.lua
-- (or paste the line below via Tools → News downloader → Settings → Edit news feeds)
-- Replace YOUR-GITHUB-USERNAME with yours. The feed has two entries per day:
-- today's digest and today's long read (fetched straight from its publisher).
return {
    { "https://YOUR-GITHUB-USERNAME.github.io/morning-digest/feed.xml",
      limit = 2,
      download_full_article = true,
      include_images = false,
      enable_filter = false,
      filter_element = "" },
}
