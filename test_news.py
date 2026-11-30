"""Self-check: python test_news.py"""
from s2umi.news import win_show, H2H_KEYWORDS, Headline, merge, news_lang, parse_feed, parse_youtube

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

# site feeds without <source> get the site name
site = "<rss><channel><item><title>H2H wins</title><link>https://s/1</link><pubDate>Mon, 30 Nov 2026 01:00:00 GMT</pubDate></item></channel></rss>"
assert parse_feed(site, 5, default_source="Soompi")[0].source == "Soompi"

# SMTOWN filter: only titles naming the group (case-insensitive, Korean too)
smt = """<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>aespa 'MV'</title><link rel="alternate" href="https://www.youtube.com/watch?v=x"/><published>2026-11-30T00:00:00+00:00</published></entry>
<entry><title>HEARTS2HEARTS 'Rude!' MV</title><link rel="alternate" href="https://www.youtube.com/watch?v=y"/><published>2026-11-29T00:00:00+00:00</published></entry>
<entry><title>하츠투하츠 티저</title><link rel="alternate" href="https://www.youtube.com/watch?v=z"/><published>2026-11-28T00:00:00+00:00</published></entry>
</feed>"""
assert [x.link[-1] for x in parse_youtube(smt, 10, H2H_KEYWORDS)] == ["y", "z"]
assert len(parse_youtube(smt, 10)) == 3

# merge: newest first, duplicate links dropped, limit applied
from datetime import datetime, timezone
d = lambda day: datetime(2026, 11, day, tzinfo=timezone.utc)
m = merge([Headline("a", "L1", "", d(1)), Headline("b", "L2", "", d(3)), Headline("a again", "L1", "", d(2))], 5)
assert [h.link for h in m] == ["L2", "L1"]
assert len(merge(m, 1)) == 1

# music-show win detection: H2H must be the winner, a show must be named
W = {
    'Watch: Hearts2Hearts Takes 1st Win For "Lemon Tang" On "M Countdown"; Performances By SEVENTEEN': "m_countdown",
    "Hearts2Hearts wins on this week's 'Show Champion' with \"Lemon Tang\"": "show_champion",
    'Watch: KickFlip Takes 1st Win For "Puzzle Piece" On "Music Bank"; Performances By Hearts2Hearts': None,
    "Hearts2Hearts Win Worldwide Fans' Choice award": None,
    "Hearts2Hearts celebrate comeback with first music show win": None,
    "하츠투하츠, '엠카운트다운' 1위…'레몬탱' 첫 트로피": "m_countdown",
    "하츠투하츠, 신곡 Lemon Tang 음반 차트 1위 직행": None,
    "하츠투하츠 이안, 흑발이 잘 어울리는 여돌 1위": None,
}
for title, want in W.items():
    assert win_show(title) == want, (title, win_show(title))

print("ok")
