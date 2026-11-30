"""Turn chat messages into a sanitized, size-capped transcript for the LLM.

Pure functions, no Discord/Groq imports, so they're easy to test.
"""
import re
from dataclasses import dataclass
from datetime import datetime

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


def build_user_prompt(transcript: str, request: str) -> str:
    request = sanitize(request, 500) or "Tóm tắt cuộc trò chuyện gần đây giúp mình nhé."
    return f"{transcript}\n\n<request>\n{request}\n</request>"


def build_turns(chain: list[tuple[str, str]], max_turns: int = 3, answer_chars: int = 1500) -> list[tuple[str, str]]:
    """chain: (question, bot answer) pairs, oldest first. Keeps the newest max_turns,
    wraps questions like build_user_prompt does and trims long answers to save tokens."""
    out = []
    for question, answer in chain[-max_turns:]:
        q = f"<request>\n{sanitize(question, 500) or 'Tóm tắt cuộc trò chuyện gần đây giúp mình nhé.'}\n</request>"
        a = answer if len(answer) <= answer_chars else answer[: answer_chars - 1] + "…"
        out.append((q, a))
    return out
