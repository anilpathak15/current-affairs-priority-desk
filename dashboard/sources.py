"""News source catalogue for the Current Affairs Priority Desk.

No API keys are required. We combine:
  * direct RSS feeds from major Indian newsrooms (national, business, sport, sci-tech);
  * Google News RSS topic queries (which also surface PIB and exam-prep desks);
  * Wikipedia's Portal:Current events (fetched by the collector, not RSS).

Every source carries an authority weight (0-10) that feeds the ranking engine.
"""
from __future__ import annotations

import urllib.parse

GNEWS_TEMPLATE = (
    "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
)


def _gnews(query: str) -> str:
    return GNEWS_TEMPLATE.format(q=urllib.parse.quote(query, safe=""))


# ---------------------------------------------------------------------------
# Direct RSS feeds
# ---------------------------------------------------------------------------
_DIRECT = [
    # The Hindu
    ("hindu_national", "The Hindu · National", "The Hindu", "National", "National",
     "https://www.thehindu.com/news/national/feeder/default.rss", 8.5, 60),
    ("hindu_business", "The Hindu · Business", "The Hindu", "Business", "Business",
     "https://www.thehindu.com/business/feeder/default.rss", 8.5, 50),
    ("hindu_sport", "The Hindu · Sport", "The Hindu", "Sport", "Sports",
     "https://www.thehindu.com/sport/feeder/default.rss", 8.5, 50),
    ("hindu_scitech", "The Hindu · Sci-Tech", "The Hindu", "Sci-Tech", "Science",
     "https://www.thehindu.com/sci-tech/feeder/default.rss", 8.5, 40),
    # Indian Express
    ("ie_india", "Indian Express · India", "Indian Express", "National", "National",
     "https://indianexpress.com/section/india/feed/", 8.0, 60),
    ("ie_world", "Indian Express · World", "Indian Express", "World", "World",
     "https://indianexpress.com/section/world/feed/", 8.0, 40),
    ("ie_sport", "Indian Express · Sports", "Indian Express", "Sport", "Sports",
     "https://indianexpress.com/section/sports/feed/", 8.0, 60),
    ("ie_business", "Indian Express · Business", "Indian Express", "Business", "Business",
     "https://indianexpress.com/section/business/feed/", 8.0, 40),
    ("ie_explained", "Indian Express · Explained", "Indian Express", "Explained", "Explained",
     "https://indianexpress.com/section/explained/feed/", 8.0, 40),
    ("ie_science", "Indian Express · Science", "Indian Express", "Science", "Science",
     "https://indianexpress.com/section/technology/science/feed/", 8.0, 30),
    # LiveMint
    ("mint_news", "LiveMint · News", "LiveMint", "National", "Business",
     "https://www.livemint.com/rss/news", 7.5, 40),
    ("mint_politics", "LiveMint · Politics", "LiveMint", "Politics", "National",
     "https://www.livemint.com/rss/politics", 7.5, 40),
    ("mint_money", "LiveMint · Money", "LiveMint", "Money", "Business",
     "https://www.livemint.com/rss/money", 7.5, 40),
    # Times of India
    ("toi_top", "Times of India · Top Stories", "The Times of India", "Top", "National",
     "https://timesofindia.indiatimes.com/rssfeedstopstories.cms", 6.5, 50),
    ("toi_india", "Times of India · India", "The Times of India", "National", "National",
     "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms", 6.5, 40),
    ("toi_sport", "Times of India · Sports", "The Times of India", "Sport", "Sports",
     "https://timesofindia.indiatimes.com/rssfeeds/4719148.cms", 6.5, 40),
    # NDTV
    ("ndtv_india", "NDTV · India", "NDTV", "National", "National",
     "https://feeds.feedburner.com/ndtvnews-india-news", 6.5, 30),
    # Business Standard
    ("bs_top", "Business Standard · Top", "Business Standard", "Top", "Business",
     "https://www.business-standard.com/rss/home_page_top_stories.rss", 7.5, 40),
    ("bs_economy", "Business Standard · Economy", "Business Standard", "Economy", "Business",
     "https://www.business-standard.com/rss/economy-policy-10201.rss", 7.5, 40),
    # Hindustan Times
    ("ht_india", "Hindustan Times · India", "Hindustan Times", "National", "National",
     "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml", 7.0, 50),
    ("ht_world", "Hindustan Times · World", "Hindustan Times", "World", "World",
     "https://www.hindustantimes.com/feeds/rss/world-news/rssfeed.xml", 7.0, 40),
    ("ht_sport", "Hindustan Times · Sports", "Hindustan Times", "Sport", "Sports",
     "https://www.hindustantimes.com/feeds/rss/sports/rssfeed.xml", 7.0, 40),
    ("ht_business", "Hindustan Times · Business", "Hindustan Times", "Business", "Business",
     "https://www.hindustantimes.com/feeds/rss/business/rssfeed.xml", 7.0, 30),
]

SOURCES = [
    {
        "id": sid,
        "kind": "rss",
        "name": name,
        "url": url,
        "publisher": publisher,
        "category": category,
        "section": section,
        "authority": authority,
        "max_items": max_items,
    }
    for sid, name, publisher, category, section, url, authority, max_items in _DIRECT
]

# ---------------------------------------------------------------------------
# Google News RSS topic queries (keyless aggregation across Indian outlets)
# ---------------------------------------------------------------------------
_GOOGLE = [
    ("g_pib", "PIB · Google News", "site:pib.gov.in when:3d", "Official", "National", 40),
    ("g_bihar_focus", "Bihar · schemes/governance", "Bihar (cabinet OR scheme OR budget OR government OR BPSC OR BSSC OR education OR politics) when:3d", "Bihar", "National", 50),
    ("g_bihar", "Bihar · broad", "Bihar when:2d", "Bihar", "National", 50),
    ("g_defence", "Defence & Space", '(ISRO OR DRDO OR "Indian Army" OR "Indian Navy" OR "Indian Air Force" OR defence) when:3d', "Defence", "National", 50),
    ("g_economy", "Economy & Policy", 'India (economy OR RBI OR GST OR "repo rate" OR inflation OR exports OR "economic survey" OR budget) when:2d', "Economy", "Business", 50),
    ("g_awards", "Awards & Honours", 'India (award OR awards OR Padma OR Nobel OR Oscar OR "Khel Ratna" OR "Bharat Ratna" OR honour) when:3d', "Awards", "National", 50),
    ("g_appointments", "Appointments", 'India (appointed OR elected OR "took oath" OR resigns OR "chief minister" OR chairman) when:3d', "Appointments", "National", 50),
    ("g_polity", "Parliament & Polity", 'India (Parliament OR "Supreme Court" OR bill OR ordinance OR scheme OR governor) when:2d', "Polity", "National", 50),
    ("g_bpsc", "BPSC / BSSC", '(BPSC OR BSSC OR "Bihar Public Service Commission") when:5d', "Exams", "Education", 30),
    ("g_science", "Science, Health & Env", "India (science OR health OR environment OR climate OR ISRO OR vaccine) when:3d", "Science", "Science", 40),
    ("g_gktoday", "GKToday", "site:gktoday.in when:3d", "Prep desk", "Education", 25),
    ("g_drishti", "Drishti IAS", "site:drishtiias.com when:3d", "Prep desk", "Education", 25),
]

SOURCES += [
    {
        "id": sid,
        "kind": "google",
        "name": name,
        "url": _gnews(query),
        "publisher": None,
        "category": category,
        "section": section,
        "authority": None,
        "max_items": max_items,
        "query": query,
    }
    for sid, name, query, category, section, max_items in _GOOGLE
]

# Wikipedia Current Events (fetched directly by the collector)
WIKI_SOURCE = {
    "id": "wikipedia",
    "kind": "wiki",
    "name": "Wikipedia · Current Events",
    "publisher": "Wikipedia Current Events",
    "category": "World",
    "section": "World",
    "authority": 7.0,
}

if __name__ == "__main__":
    print(len(SOURCES), "RSS/Google sources +", WIKI_SOURCE["name"])
    for s in SOURCES[:3] + SOURCES[-2:]:
        print(s["id"], s["name"], s["url"][:110])
