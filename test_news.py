"""Self-check: python test_news.py"""
from s2umi.news import news_lang, parse_feed, parse_youtube

# routing: news keywords only, summaries stay summaries
assert news_lang("tin tức mới nhất") == "vi"
assert news_lang("có tin gì mới không") == "vi"
assert news_lang("bản tin hôm nay") == "vi"
assert news_lang("latest news pls") == "en"
assert news_lang("tóm tắt tin nhắn") is None
assert news_lang("tóm tắt") is None
assert news_lang("newspaper") is None

xml = """<rss><channel>
<item><title>Old story - Herald</title><link>https://a</link><source>Herald</source>
  <pubDate>Mon, 01 Jun 2026 07:00:00 GMT</pubDate></item>
<item><title>New story - Kenh14</title><link>https://b</link><source>Kenh14</source>
  <pubDate>Tue, 24 Nov 2026 07:00:00 GMT</pubDate></item>
<item><title>No date</title><link>https://c</link></item>
<item><title></title><link>https://d</link></item>
</channel></rss>"""
h = parse_feed(xml, 10)
assert [x.title for x in h] == ["New story", "Old story", "No date"]  # newest first, suffix stripped, empty dropped
assert h[0].source == "Kenh14" and h[0].link == "https://b"
assert len(parse_feed(xml, 1)) == 1

yt = """<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Old MV</title><link rel="alternate" href="https://www.youtube.com/watch?v=a"/><published>2026-06-01T00:00:00+00:00</published></entry>
<entry><title>New short</title><link rel="alternate" href="https://www.youtube.com/shorts/b"/><published>2026-11-30T13:00:00+00:00</published></entry>
<entry><title></title><link rel="alternate" href="https://www.youtube.com/watch?v=c"/></entry>
</feed>"""
v = parse_youtube(yt, 10)
assert [(x.title, x.source) for x in v] == [("New short", "Shorts"), ("Old MV", "YouTube")]
assert v[0].link == "https://www.youtube.com/shorts/b"

print("ok")
