"""Self-check for s2umi.knowledge: python test_knowledge.py"""
from pathlib import Path

from s2umi.history import build_user_prompt, parse_duos
from s2umi.knowledge import MEMBERS, code_hints, facts_block, load, parse_names, pick
from s2umi import knowledge

sections = load(Path(__file__).parent / "knowledge")
assert set(sections) == {"core", "members", "duos", "music", "fandom"}, sections.keys()
assert all("<!--" not in t for t in sections.values())
duos = parse_duos(sections["duos"])
names = parse_names(sections["core"])
assert list(names) == MEMBERS, names.keys()


def mentioned_members(text):
    return knowledge.mentioned_members(text, names)


def nickname_hints(text):
    return knowledge.nickname_hints(text, names)


assert duos["hanaz"] == "HaNaz = Yuha & A-na"

# routing: summaries pay only for core
assert pick(sections, "", duos) == ["core"]
assert pick(sections, "tóm tắt tin nhắn giúp mình", duos) == ["core"]
assert "duos" in pick(sections, "3663 có real ko", duos)
assert "duos" in pick(sections, "hanaz có real ko", duos)
assert "duos" in pick(sections, "Yuha với A-na thân không", duos)
assert pick(sections, "Ye-on sinh năm nào", duos) == ["core", "members"]
assert "music" in pick(sections, "bài debut là gì", duos)
assert "music" in pick(sections, "Rude! có gì hay", duos)
assert "fandom" in pick(sections, "mỏ hỗn là bài nào", duos)
assert "fandom" in pick(sections, "sao fan việt spam rude vậy", duos)
assert pick(sections, "Yuhahaha là ai", duos) == ["core", "members"]
assert "members" in pick(sections, "an trịnh là ai", duos)
assert mentioned_members("bé đậu với lưu hạ lam") == ["Yuha", "Ian"]
assert mentioned_members("du nhã đáng yêu ghê") == ["A-na"]
assert mentioned_members("bé dâu với bé mèo, châu ân, bé hamster, chị cả") == ["Carmen", "Jiwoo", "Stella", "Juun", "Ye-on"]
# Sino-Vietnamese names (2+ syllables) route; one-syllable ones are everyday words and must not
assert mentioned_members("trí vũ, khả mẫn, kim đa huyền, ngô du nhã, trịnh dĩ an, nhã uyên, lưu hạ lam, kim chu ân") == MEMBERS
# admin's nickname table
for nick, who in [("lam bạo chúa", "Yuha"), ("đậu bếu", "Ian"), ("khỉ con", "A-na"), ("em tèo", "Stella"), ("chị mèo", "Stella"),
                  ("carmenping", "Carmen"), ("gâu gâu", "Juun"), ("jueun oppa", "Juun"), ("cherry", "Jiwoo"), ("bé nhã", "A-na")]:
    assert mentioned_members(nick) == ([who] if who else []), (nick, mentioned_members(nick))
# AU names only: the hanja readings were dropped
for gone in ("lưu hà lãm", "lô duy na", "kim chủ ân", "kim nại diên", "崔志宇"):
    assert all(gone not in t.lower() for t in sections.values()), gone
assert mentioned_members("huyền đại bàng với choi leader") == ["Jiwoo", "Stella"]
assert mentioned_members("an toàn là bạn, đi làm về, vũ trụ, nhã nhặn, na ná") == []
assert nickname_hints("huyền đại bàng là ai") == ["huyền đại bàng = Stella"]
assert "fandom" in pick(sections, "h2h có sang hà nội không", duos) and "music" in pick(sections, "golden disc 2027 ở đâu", duos)
# nicknames the admin asked to drop stay dropped
for gone in ("bé alien", "happy virus", "telnyangi", "jamkuromi", "bé cupcake", "mychuu"):
    assert all(gone not in t.lower() for t in sections.values()), gone
    assert mentioned_members(gone) == [], gone
assert "fandom" in pick(sections, "lam lưu k67 luật kinh tế neu là ai", duos)
assert "duos" in pick(sections, "bé an với hạ lam có thân không", duos)  # 2 members → duo facts
assert "ian" not in [n for n in pick(sections, "tóm tắt cuộc trò chuyện", duos)]  # "trò" isn't a member

# number codes: age order, either direction, unknown digits ignored
assert code_hints("3663 có real ko", duos) == ["3663 = Yuha (3) & A-na (6) = HaNaz"]
assert code_hints("6336", duos) == ["6336 = A-na (6) & Yuha (3) = HaNaz"]
assert code_hints("4774 với 2552", duos) == ["4774 = Stella (4) & Ian (7) = DaJeongz", "2552 = Jiwoo (2) & Juun (5) = Ujuz"]
assert code_hints("1881", duos) == ["1881 = Carmen (1) & Ye-on (8) = Crayeonz"]
assert code_hints("18 với 81", duos)[0].endswith("= Crayeonz") and code_hints("52 nha", duos)[0].endswith("= Ujuz")
assert duos["crayeonz"] == "Crayeonz = Carmen & Ye-on" and duos["eldest makz"] == "Eldest Makz = Carmen & Ye-on"
assert code_hints("1234 1991 3333 13663", duos) == []

# short codes: 36 = 63 = 3663, but ordinary numbers stay numbers
assert code_hints("36 có real ko", duos) == ["nếu đang nói về cặp thì 36 = Yuha (3) & A-na (6) = HaNaz"]
assert code_hints("63", duos) == ["nếu đang nói về cặp thì 63 = A-na (6) & Yuha (3) = HaNaz"]
assert code_hints("3663 nha", duos) == ["3663 = Yuha (3) & A-na (6) = HaNaz"]
for plain in ("lam lưu k67 luật kinh tế neu", "an trịnh k69 việt đức", "mình 25 tuổi", "36%", "hẹn 12/08", "lúc 23:30", "sinh 1999", "11", "99", "90", "đọc 47 tin nhắn", "45 phút", "2.5"):
    assert code_hints(plain, duos) == [], (plain, code_hints(plain, duos))
assert "duos" in pick(sections, "36 có real ko", duos)
# every pair has its code written in duos.md
assert sections["duos"].count(" Mã ") == 28 and "Mã 4774 (47 / 74)" in sections["duos"]

p = build_user_prompt("<chat_log>\n</chat_log>", "4774 là ai", duos=duos)
assert "4774 = Stella (4) & Ian (7) = DaJeongz" in p, p

assert facts_block(sections, ["core"]).startswith("\n\n<facts>\n## Nhóm") and facts_block(sections, []) == ""

assert nickname_hints("bé dâu là ai") == ["bé dâu = Jiwoo"]
assert nickname_hints("bé đậu với lam lưu") == ["bé đậu = Ian", "lam lưu = Yuha"], nickname_hints("bé đậu với lam lưu")
assert nickname_hints("Yuha với Ian") == []  # stage names need no hint
p = build_user_prompt("<chat_log>\n</chat_log>", "lam lưu k67 neu là ai", duos=duos, names=names)
assert "lam lưu k67 = Yuha" in p and "A-na (6)" not in p, p

# short (one-syllable) names: recognised, softly hinted, never inside everyday phrases (screenshot 01:03)
assert mentioned_members("tèo và an có phải vợ chồng không") == ["Stella", "Ian"]
assert nickname_hints("tèo và an có phải vợ chồng không") == ["tèo = Stella (nếu là tên)", "an = Ian (nếu là tên)"]
assert nickname_hints("bé tèo và bé an có phải hai vợ chồng không?") == ["bé tèo = Stella", "bé an = Ian"]
assert {"members", "duos"} <= set(pick(sections, "tèo và an có phải vợ chồng không", duos))
assert mentioned_members("lam với nhã thân ko") == ["Yuha", "A-na"]
assert mentioned_members("nhã uyên với bé nhã") == ["A-na", "Ye-on"]  # "nhã uyên" isn't also "nhã"
assert mentioned_members("vũ, huyền, ân, khỉ, đậu, uyên, mẫn") == MEMBERS[:1] + MEMBERS[1:2] + ["Stella", "Juun", "A-na", "Ian", "Ye-on"]
for plain in ("an toàn giao thông", "vũ trụ bao la", "xanh lam", "nhã nhặn ghê", "thi đậu đại học", "tham lam quá",
              "huyền thoại", "đi làm về", "tóm tắt", "bình an nhé", "đồ khỉ"):
    assert mentioned_members(plain) == [], (plain, mentioned_members(plain))
assert pick(sections, "an toàn là gì", duos) == ["core"]
p = build_user_prompt("<chat_log>\n</chat_log>", "tèo và an có phải vợ chồng không", duos=duos, names=names)
assert "tèo = Stella (nếu là tên); an = Ian (nếu là tên)" in p, p
# every name in the table is recognised as its own member (no drift between table and code)
for member, aliases in names.items():
    for alias in aliases:
        assert member in mentioned_members(alias), (member, alias, mentioned_members(alias))
# the name table is in core, so it reaches the model on every question
assert "## Bảng tên" in facts_block(sections, ["core"])
print("ok")
