"""Latest Hearts2Hearts news: Google News, K-pop sites (Soompi, Koreaboo) and YouTube RSS.
No API key, no Groq quota."""
import asyncio
import re
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import aiohttp

FEEDS = {
    "vi": "hl=vi&gl=VN&ceid=VN:vi",
    "en": "hl=en-US&gl=US&ceid=US:en",
}
# H2H-only feeds of K-pop sites (allkpop blocks bots with 403, so it's not here)
SITE_FEEDS = [
    ("Soompi", "https://www.soompi.com/tag/hearts2hearts/feed"),
    ("Koreaboo", "https://www.koreaboo.com/artist/hearts2hearts/feed/"),
]
# SMTOWN uploads many artists' MVs/teasers: keep only titles naming the group
SMTOWN_CHANNEL_ID = "UCEf_Bc-KVd7onSeifS3py9g"
H2H_KEYWORDS = ("hearts2hearts", "하츠투하츠")
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; S2Umi Discord bot)"}

# not bare "tin": "tóm tắt tin nhắn" must stay a summary
_VI_RE = re.compile(r"\btin\s+(tức|mới|gì)|\bbản\s+tin\b", re.IGNORECASE)
_EN_RE = re.compile(r"\bnews\b", re.IGNORECASE)


@dataclass
class Headline:
    title: str
    link: str
    source: str
    published: datetime


def news_lang(request: str) -> str | None:
    """'vi' / 'en' if the request asks for news, else None."""
    if _VI_RE.search(request):
        return "vi"
    if _EN_RE.search(request):
        return "en"
    return None


def parse_feed(xml_text: str, limit: int, default_source: str = "") -> list[Headline]:
    """RSS 2.0 → newest items. default_source names feeds without a <source> tag."""
    out = []
    for item in ET.fromstring(xml_text).iterfind("./channel/item"):
        title, link = item.findtext("title", "").strip(), item.findtext("link", "").strip()
        if not title or not link:
            continue
        source = item.findtext("source", "").strip() or default_source
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        try:
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
        except (TypeError, ValueError):
            published = datetime.min.replace(tzinfo=timezone.utc)
        out.append(Headline(title, link, source, published))
    out.sort(key=lambda h: h.published, reverse=True)  # Google returns relevance order
    return out[:limit]


_ATOM = {"a": "http://www.w3.org/2005/Atom"}


def parse_youtube(xml_text: str, limit: int, keywords: tuple[str, ...] = ()) -> list[Headline]:
    """YouTube channel Atom feed → newest videos; source is "Shorts" or "YouTube".
    keywords: keep only titles containing one of them (case-insensitive)."""
    out = []
    for entry in ET.fromstring(xml_text).iterfind("a:entry", _ATOM):
        title = (entry.findtext("a:title", "", _ATOM) or "").strip()
        link_el = entry.find("a:link", _ATOM)
        link = link_el.get("href", "") if link_el is not None else ""
        if not title or not link:
            continue
        if keywords and not any(k in title.lower() for k in keywords):
            continue
        try:
            published = datetime.fromisoformat(entry.findtext("a:published", "", _ATOM))
        except ValueError:
            published = datetime.min.replace(tzinfo=timezone.utc)
        out.append(Headline(title, link, "Shorts" if "/shorts/" in link else "YouTube", published))
    out.sort(key=lambda h: h.published, reverse=True)
    return out[:limit]


async def _get(url: str) -> str:
    """Raises aiohttp.ClientError / asyncio.TimeoutError on failure."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.get(url, headers=_HEADERS) as resp:
            resp.raise_for_status()
            return await resp.text()


async def fetch_headlines(query: str, lang: str, limit: int = 5) -> list[Headline]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{FEEDS[lang]}"
    return parse_feed(await _get(url), limit)


async def fetch_videos(channel_id: str, limit: int = 5, keywords: tuple[str, ...] = ()) -> list[Headline]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(channel_id)}"
    return parse_youtube(await _get(url), limit, keywords)


async def fetch_site_articles(limit: int = 4) -> list[Headline]:
    """Newest from each of SITE_FEEDS (equal share, so a busy site can't crowd out the rest),
    merged newest first. Raises only if every site fails."""
    per_site = max(1, limit // len(SITE_FEEDS))
    results = await asyncio.gather(*(_get(url) for _, url in SITE_FEEDS), return_exceptions=True)
    items, errors = [], []
    for (name, _), r in zip(SITE_FEEDS, results):
        if isinstance(r, BaseException):
            errors.append(r)
            continue
        try:
            items += parse_feed(r, per_site, default_source=name)
        except ET.ParseError as e:
            errors.append(e)
    if errors and len(errors) == len(SITE_FEEDS):
        raise errors[0]
    return merge(items, limit)


def merge(items: list[Headline], limit: int) -> list[Headline]:
    """Newest first, drop duplicate links."""
    seen, out = set(), []
    for h in sorted(items, key=lambda h: h.published, reverse=True):
        if h.link not in seen:
            seen.add(h.link)
            out.append(h)
    return out[:limit]
