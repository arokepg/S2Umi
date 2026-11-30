"""Latest Hearts2Hearts headlines (Google News RSS) and videos (YouTube RSS). No API key, no Groq quota."""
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


def parse_feed(xml_text: str, limit: int) -> list[Headline]:
    out = []
    for item in ET.fromstring(xml_text).iterfind("./channel/item"):
        title, link = item.findtext("title", "").strip(), item.findtext("link", "").strip()
        if not title or not link:
            continue
        source = item.findtext("source", "").strip()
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


def parse_youtube(xml_text: str, limit: int) -> list[Headline]:
    """YouTube channel Atom feed → newest videos; source is "Shorts" or "YouTube"."""
    out = []
    for entry in ET.fromstring(xml_text).iterfind("a:entry", _ATOM):
        title = (entry.findtext("a:title", "", _ATOM) or "").strip()
        link_el = entry.find("a:link", _ATOM)
        link = link_el.get("href", "") if link_el is not None else ""
        if not title or not link:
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
        async with session.get(url) as resp:
            resp.raise_for_status()
            return await resp.text()


async def fetch_headlines(query: str, lang: str, limit: int = 5) -> list[Headline]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{FEEDS[lang]}"
    return parse_feed(await _get(url), limit)


async def fetch_videos(channel_id: str, limit: int = 5) -> list[Headline]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(channel_id)}"
    return parse_youtube(await _get(url), limit)
