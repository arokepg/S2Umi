"""Turn chat messages into a sanitized, size-capped transcript for the LLM.

Pure functions, no Discord/Groq imports, so they're easy to test.
"""
import re
from dataclasses import dataclass
from datetime import datetime

from .knowledge import code_hints, nickname_hints

PER_MESSAGE_CHARS = 300
_TAG_RE = re.compile(r"</?\s*(chat_log|request)\s*>", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


@dataclass
class Msg:
    author: str
    content: str
    created_at: datetime
    is_bot: bool = False


def sanitize(text: str, limit: int = PER_MESSAGE_CHARS) -> str:
    text = _TAG_RE.sub("", text)  # user can't close/open our delimiter tags
    text = text.replace("@everyone", "@​everyone").replace("@here", "@​here")
    text = _WS_RE.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_transcript(messages: list[Msg], max_chars: int) -> tuple[str, int]:
    """messages: oldest→newest. Returns (wrapped transcript, number of messages used).
    Keeps the newest messages that fit in max_chars."""
    lines: list[str] = []
    total = 0
    for m in reversed(messages):
        if m.is_bot:
            continue
        content = sanitize(m.content)
        if not content:
            continue
        line = f"[{m.created_at:%H:%M}] {sanitize(m.author, 40)}: {content}"
        if total + len(line) + 1 > max_chars:
            break
        lines.append(line)
        total += len(line) + 1
    lines.reverse()
    return "<chat_log>\n" + "\n".join(lines) + "\n</chat_log>", len(lines)


def build_user_prompt(transcript: str, request: str, asker: str = "", duos: dict[str, str] | None = None,
                      names: dict[str, tuple[str, ...]] | None = None) -> str:
    request = sanitize(request, 500) or "Tóm tắt cuộc trò chuyện gần đây giúp mình nhé."
    asker = sanitize(asker, 40)
    who = f"Người hỏi: {asker}\n" if asker else ""
    hints = nickname_hints(request, names or {}) + duo_hints(request, duos or {}) + code_hints(request, duos or {})
    note = f"\n(Tra cứu: {'; '.join(hints)}; thành viên đều là nữ)" if hints else ""
    return f"{transcript}\n\n<request>\n{who}{request}{note}\n</request>"


_DUO_LINE_RE = re.compile(r"^- ([^:&\n]+) & ([^:\n]+): ([^.\n]+)", re.MULTILINE)


def parse_duos(knowledge: str) -> dict[str, str]:
    """Duo lines of knowledge/duos.md ("- Yuha & A-na: HaNaz (Ha + Na). ...") →
    {"hanaz": "HaNaz = Yuha & A-na", ...}. The model misses names typed in lowercase, so we look them up."""
    out = {}
    for a, b, names in _DUO_LINE_RE.findall(knowledge):
        for name in names.split("/"):
            name = re.sub(r"\(.*?\)", "", name).strip().strip('"').strip()
            if name:
                out[name.lower()] = f"{name} = {a.strip()} & {b.strip()}"
    return out


def duo_hints(request: str, duos: dict[str, str]) -> list[str]:
    low = request.lower()
    return [hint for key, hint in duos.items() if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", low)][:3]


def build_turns(chain: list[tuple[str, str]], max_turns: int = 3, answer_chars: int = 3000) -> list[tuple[str, str]]:
    """chain: (question, bot answer) pairs, oldest first. Keeps the newest max_turns,
    wraps questions like build_user_prompt does and trims long answers to save tokens."""
    out = []
    for question, answer in chain[-max_turns:]:
        q = f"<request>\n{sanitize(question, 500) or 'Tóm tắt cuộc trò chuyện gần đây giúp mình nhé.'}\n</request>"
        a = answer if len(answer) <= answer_chars else answer[: answer_chars - 1] + "…"
        out.append((q, a))
    return out


_URL_RE = re.compile(r"https?://[^\s<>()\[\]\"'*`|]+")


def shared_links(answer: str, chain: list[tuple[str, str]], limit: int = 3) -> list[str]:
    """URLs in the new answer that also appeared in an earlier bot answer of the chain.
    Used to post them as plain links (Discord then shows the YouTube player / article preview).
    Only previously shown links pass, so the model can't invent or inject new ones."""
    known = {u.rstrip(".,!?:;") for _, prev in chain for u in _URL_RE.findall(prev)}
    out = []
    for u in _URL_RE.findall(answer):
        u = u.rstrip(".,!?:;")
        if u in known and u not in out:
            out.append(u)
    return out[:limit]
