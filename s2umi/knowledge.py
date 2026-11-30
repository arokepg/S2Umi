"""H2H fact sheets in knowledge/*.md: load them and pick only what a question needs.

core.md always goes to the model; members/duos/music only when the question touches them,
so a plain summary doesn't pay ~3k tokens for facts it never uses (Groq free tier: 8k tokens/min).
Pure functions, no Discord/Groq imports.
"""
import re
from functools import lru_cache
from pathlib import Path

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

# members in age order: fans write duo codes as XYYX, e.g. 3663 = Yuha & A-na
MEMBERS = ["Carmen", "Jiwoo", "Yuha", "Stella", "Juun", "A-na", "Ian", "Ye-on"]
# Member names live in knowledge/core.md ("Bảng tên"), parsed by parse_names(); admins edit only that file.
_NAME_LINE_RE = re.compile(r"^- ([^(:\n]+?) \(([^)]*)\): (.+)$", re.MULTILINE)
# one-syllable Vietnamese names (Tèo, An, Lam, Nhã...) are also everyday words, so they're "soft": skipped inside
# these phrases, and their hint says "nếu là tên". Only the question is scanned, never the chat log.
_STOP_PHRASES = (
    "an toàn", "bình an", "an tâm", "an ninh", "an ủi", "bất an", "an nhiên", "an lành", "an khang", "công an",
    "an cư", "an dưỡng", "trị an", "an phận", "bảo an", "vũ trụ", "khiêu vũ", "vũ khí", "vũ điệu", "vũ đạo",
    "vũ công", "vũ lực", "vũ trường", "xanh lam", "tham lam", "lam lũ", "màu lam", "ngọc lam", "nhã nhặn", "tao nhã",
    "thanh nhã", "lịch nhã", "thi đậu", "đậu xe", "đậu phụ", "đậu hũ", "đậu đen", "đậu xanh", "đỗ đậu", "ân hận",
    "ân cần", "ân nhân", "ân tình", "ân huệ", "uyên bác", "uyên ương", "uyên thâm", "mẫn cảm", "cần mẫn",
    "huyền thoại", "huyền bí", "huyền ảo", "dấu huyền", "khỉ gió", "đồ khỉ", "khỉ thật", "tèo teo",
)
_PREFIX_RE = r"(?:(bé|em|chị|con|nhỏ|thằng|bạn|cô|nàng)\s+)?"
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


@lru_cache(maxsize=4)
def parse_names(core: str) -> dict[str, tuple[str, ...]]:
    """'- Stella (스텔라): Kim Đa Huyền, Tèo, ...' lines → {"Stella": ("stella", "스텔라", "kim đa huyền", "tèo", ...)}."""
    out = {}
    for member, korean, rest in _NAME_LINE_RE.findall(core):
        member = member.strip()
        if member in MEMBERS:
            out[member] = tuple(dict.fromkeys(
                [member.lower(), korean.strip().lower()] + [n.strip().lower() for n in rest.split(",") if n.strip()]))
    return out


def _is_soft(alias: str, member: str) -> bool:
    """One Vietnamese syllable or a 2-3 letter word: could be an everyday word, not a name."""
    if alias == member.lower() or re.search(r"[\uac00-\ud7a3]", alias) or " " in alias:
        return False
    return len(alias) <= 3 or not alias.isascii()


def find_names(text: str, names: dict[str, tuple[str, ...]]) -> list[tuple[str, str, bool]]:
    """(member, alias as written, soft?) for every name in the text, longest aliases first so 'lam lưu' isn't also
    'lam', and soft names inside _STOP_PHRASES ("an toàn") are ignored."""
    low = " " + text.lower() + " "
    found = []
    aliases = sorted(((a, m) for m, al in names.items() for a in al), key=lambda x: -len(x[0]))
    for alias, member in aliases:
        if _is_soft(alias, member):
            continue
        for match in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", low):
            found.append((match.start(), member, alias, False))
            low = low[:match.start()] + " " * len(alias) + low[match.end():]
    for phrase in _STOP_PHRASES:
        low = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", lambda m: " " * len(m.group(0)), low)
    for alias, member in aliases:
        if not _is_soft(alias, member):
            continue
        for match in re.finditer(rf"(?<!\w){_PREFIX_RE}({re.escape(alias)})(?!\w)", low):
            prefixed = match.group(1) is not None
            found.append((match.start(), member, match.group(0).strip(), not prefixed))
            low = low[:match.start()] + " " * (match.end() - match.start()) + low[match.end():]
    return [(m, a, soft) for _, m, a, soft in sorted(found)]


def mentioned_members(text: str, names: dict[str, tuple[str, ...]]) -> list[str]:
    hit = {m for m, _, _ in find_names(text, names)}
    return [m for m in MEMBERS if m in hit]


def nickname_hints(text: str, names: dict[str, tuple[str, ...]]) -> list[str]:
    """'tèo và bé an' → ['tèo = Stella (nếu là tên)', 'bé an = Ian']. Stage names need no hint.
    The model mixes up look-alikes (bé dâu / bé Đậu) and doesn't know Vietnamese nicknames, so resolve them."""
    out = []
    for member, alias, soft in find_names(text, names):
        if alias in (member.lower(), names[member][1]):
            continue
        hint = f"{alias} = {member}" + (" (nếu là tên)" if soft else "")
        if hint not in out:
            out.append(hint)
    return out[:4]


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
    members = mentioned_members(text, parse_names(sections.get("core", "")))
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
