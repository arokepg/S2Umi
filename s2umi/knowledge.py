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
_MEMBER_ALIASES = {
    "Carmen": ("carmen", "카르멘"), "Jiwoo": ("jiwoo", "지우"), "Yuha": ("yuha", "유하"),
    "Stella": ("stella", "스텔라"), "Juun": ("juun", "주은", "jueun"), "A-na": ("a-na", "ana", "에이나"),
    "Ian": ("ian", "이안"), "Ye-on": ("ye-on", "yeon", "예온"),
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
              "style", "iconic", "pretty please"),
}
_CODE_RE = re.compile(r"(?<!\d)([1-8])([1-8])\2\1(?!\d)")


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


def code_hints(text: str, duos: dict[str, str]) -> list[str]:
    """'3663' → ['3663 = Yuha (3) & A-na (6) = HaNaz']; the duo name comes from duos.md if known."""
    by_pair = {}
    for hint in duos.values():  # "HaNaz = Yuha & A-na"
        name, pair = hint.split(" = ", 1)
        by_pair.setdefault(frozenset(pair.split(" & ")), name)
    out = []
    for m in _CODE_RE.finditer(text):
        a, b = int(m.group(1)), int(m.group(2))
        if a == b:
            continue
        x, y = MEMBERS[a - 1], MEMBERS[b - 1]
        name = by_pair.get(frozenset((x, y)))
        out.append(f"{m.group(0)} = {x} ({a}) & {y} ({b})" + (f" = {name}" if name else ""))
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
    return [n for n in names if n in sections]


def facts_block(sections: dict[str, str], names: list[str]) -> str:
    if not names:
        return ""
    body = "\n\n".join(sections[n] for n in names)
    return ("\n\n<facts>\n" + body + "\n</facts>\n"
            "Thông tin trong <facts> là nguồn đáng tin nhất về Hearts2Hearts. "
            "Nếu hỏi một sự thật về nhóm mà <facts> không có, hãy nói là bạn không chắc thay vì đoán.")
