"""H2H fact sheets in knowledge/*.md: load them and pick only what a question needs.

core.md always goes to the model; members/duos/music only when the question touches them,
so a plain summary doesn't pay ~3k tokens for facts it never uses (Groq free tier: 8k tokens/min).
Pure functions, no Discord/Groq imports.
"""
import re
from pathlib import Path

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

# members in age order: fans write duo codes as XYYX, e.g. 3663 = Yuha & A-na
MEMBERS = ["Carmen", "Jiwoo", "Yuha", "Stella", "Juun", "A-na", "Ian", "Ye-on"]
_MEMBER_ALIASES = {  # stage name, Korean, then Vietnamese AU names + fan nicknames (knowledge/members.md).
    # ponytail: no one-syllable names (Vũ, An, Lam, Nhã, Tèo...): they're everyday words ("an toàn") and would mislabel chats
    "Carmen": ("carmen", "카르멘", "khả mẫn", "cát mẫn", "carmenping", "chị cả", "bali girl", "bé bali", "kappeumi", "lemen"),
    "Jiwoo": ("jiwoo", "지우", "thôi trí vũ", "thôi chí vũ", "trí vũ", "chí vũ", "choi leader", "trưởng nhóm", "juu",
              "bé dâu"),
    "Yuha": ("yuha", "유하", "lưu hạ lam", "hạ lam", "lam bạo chúa", "bạo chúa", "lam lưu", "yuhahaha", "yu rabbit"),
    "Stella": ("stella", "스텔라", "kim đa huyền", "đa huyền", "huyền đại bàng", "chị mèo", "mèo con", "em tèo", "tella",
               "bé mèo", "pink princess"),
    "Juun": ("juun", "주은", "jueun", "kim châu ân", "kim chu ân", "châu ân", "chu ân", "cún con", "gâu gâu",
             "jueun oppa", "jjun"),
    "A-na": ("a-na", "ana", "에이나", "ngô du nhã", "du nhã", "bé nhã", "khỉ con", "rohsoongie", "nosungi", "yuna",
             "roh-ori"),
    "Ian": ("ian", "이안", "trịnh dĩ an", "dĩ an", "bé đậu", "đậu bếu", "an trịnh", "bé an", "jeong peanut",
            "jeong dopamine"),
    "Ye-on": ("ye-on", "yeon", "예온", "kim nhã uyên", "nhã uyên", "bé út", "em út", "maknae", "yesong-i", "aeham",
              "bé hamster"),
}
# ponytail: keyword routing, not embeddings; add words here when a question type misses its facts
_TOPIC_WORDS = {
    "members": ("thành viên", "member", "bias", "cao nhất", "lớn nhất", "nhỏ nhất", "út", "maknae", "trưởng nhóm",
                "leader", "sinh nhật", "birthday", "mbti", "quốc tịch", "tên thật", "vị trí", "position", "tuổi"),
    "duos": ("cúp bồ", "couple", "ship", "duo", "cặp", "otp", "real", "fanfic", "truyện", "bộ ba", "trio",
             "thân nhất", "chemistry", "live chung", "duo live"),
    "music": ("bài", "album", "mv", "ca khúc", "song", "single", "comeback", "nhạc", "giải", "cúp", "award", "win",
              "concert", "fanmeeting", "fan meeting", "show", "lịch", "tour", "debut", "chart", "top 1", "no.1",
              "view", "instagram", "youtube", "tiktok", "weverse", "tài khoản", "rude", "focus", "lemon", "chase",
              "style", "iconic", "pretty please", "golden disc", "gda", "hà nội", "sang việt nam"),
    "fandom": ("meme", "trend", "viral", "tiktok", "challenge", "fancam", "mỏ hỗn", "flop", "spam", "biệt danh",
               "nickname", "hachu", "hachuha", "s2u", "fandom", "văn hóa", "hachuping", "teenieping", "mama",
               "an trịnh", "lam lưu", "hạ lam", "k67", "k69", "neu", "việt đức", "lore", "fan việt", "fan chant", "đu idol",
               "đại bàng", "hán việt", "tên việt", "hà nội", "việt nam", "golden disc", "gda"),
}
_CODE_RE = re.compile(r"(?<!\d)([1-8])([1-8])\2\1(?!\d)")
# "36" / "63" also mean Yuha & A-na, but 2-digit numbers are everywhere ("25 tuổi", "36%", "23:30"), so only a
# standalone pair of different digits, not touching / : . , % or a letter/digit ("k67" is a uni class), not followed by a unit
_SHORT_CODE_RE = re.compile(
    r"(?<![\w/:.,])([1-8])([1-8])(?![\w/:.,%])(?!\s*(?:tuổi|tin|người|phút|giờ|h\b|k\b|m\b|lần|ngày|tháng|năm|cm|kg|%))",
    re.IGNORECASE)


def load(directory: Path) -> dict[str, str]:
    """knowledge/<name>.md → {name: text without HTML comments}; empty dict if the folder is missing."""
    if not directory.is_dir():
        return {}
    out = {}
    for path in sorted(directory.glob("*.md")):
        text = _HTML_COMMENT_RE.sub("", path.read_text(encoding="utf-8")).strip()
        if text:
            out[path.stem] = text
    return out


def _has(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


def mentioned_members(text: str) -> list[str]:
    low = text.lower()
    return [m for m in MEMBERS if any(_has(low, a) for a in _MEMBER_ALIASES[m])]


def nickname_hints(text: str) -> list[str]:
    """'bé dâu' → ['bé dâu = Jiwoo']: the model mixes up look-alike nicknames (bé dâu / bé Đậu), so resolve them."""
    low = text.lower()
    out = []
    for member in MEMBERS:
        for alias in _MEMBER_ALIASES[member][2:]:  # skip stage name + Korean, the model knows those
            if _has(low, alias) and not any(alias in h for h in out):
                out.append(f"{alias} = {member}")
    return out[:3]


def code_hints(text: str, duos: dict[str, str]) -> list[str]:
    """'3663' → ['3663 = Yuha (3) & A-na (6) = HaNaz']; '36' → a softer 'nếu đang nói về cặp' hint.
    The duo name comes from duos.md if known."""
    by_pair = {}
    for hint in duos.values():  # "HaNaz = Yuha & A-na"
        name, pair = hint.split(" = ", 1)
        by_pair.setdefault(frozenset(pair.split(" & ")), name)

    def describe(code: str, a: int, b: int) -> str:
        x, y = MEMBERS[a - 1], MEMBERS[b - 1]
        name = by_pair.get(frozenset((x, y)))
        return f"{code} = {x} ({a}) & {y} ({b})" + (f" = {name}" if name else "")

    out = []
    for m in _CODE_RE.finditer(text):
        a, b = int(m.group(1)), int(m.group(2))
        if a != b:
            out.append(describe(m.group(0), a, b))
    for m in _SHORT_CODE_RE.finditer(_CODE_RE.sub(" ", text)):
        a, b = int(m.group(1)), int(m.group(2))
        if a != b:
            out.append("nếu đang nói về cặp thì " + describe(m.group(0), a, b))
    return out[:3]


def pick(sections: dict[str, str], text: str, duos: dict[str, str]) -> list[str]:
    """Section names to send for this question (+ earlier questions of a reply chain): core always."""
    low = text.lower()
    names = ["core"]
    members = mentioned_members(text)
    if members or any(_has(low, w) for w in _TOPIC_WORDS["members"]):
        names.append("members")
    if (len(members) >= 2 or _CODE_RE.search(text) or any(_has(low, k) for k in duos)
            or any(_has(low, w) for w in _TOPIC_WORDS["duos"])):
        names.append("duos")
    if any(_has(low, w) for w in _TOPIC_WORDS["music"]):
        names.append("music")
    if any(_has(low, w) for w in _TOPIC_WORDS["fandom"]):
        names.append("fandom")
    return [n for n in names if n in sections]


def facts_block(sections: dict[str, str], names: list[str]) -> str:
    if not names:
        return ""
    body = "\n\n".join(sections[n] for n in names)
    return ("\n\n<facts>\n" + body + "\n</facts>\n"
            "Thông tin trong <facts> là nguồn đáng tin nhất về Hearts2Hearts. "
            "Nếu hỏi một sự thật về nhóm mà <facts> không có, hãy nói là bạn không chắc thay vì đoán.")
