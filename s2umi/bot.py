"""Discord side: mention handling, allowlist, cooldown, permissions, pastel embeds."""
import itertools
import logging
import re
import time

import discord

from .ai import AIClient, AIError
from .config import Config
from .history import Msg, build_transcript, build_user_prompt
from .news import fetch_headlines, news_lang

log = logging.getLogger(__name__)

PASTELS = itertools.cycle([0xFFB7D5, 0xC8B6FF, 0xB5EAD7, 0xFFDAC1])
ERROR_COLOR = 0xFFC9C9
EMBED_LIMIT = 4096
NO_PINGS = discord.AllowedMentions.none()


def make_embed(text: str, footer: str | None = None, color: int | None = None) -> discord.Embed:
    if len(text) > EMBED_LIMIT:
        text = text[: EMBED_LIMIT - 1] + "…"
    embed = discord.Embed(
        title="💌 S2Umi", description=text, color=color or next(PASTELS),
        timestamp=discord.utils.utcnow(),
    )
    if footer:
        embed.set_footer(text=footer)
    return embed


class S2Umi(discord.Client):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        intents.message_content = True  # privileged: enable in the Developer Portal
        super().__init__(intents=intents, allowed_mentions=NO_PINGS)
        self.config = config
        self.ai = AIClient(config.groq_api_key, config.groq_model, config.max_response_tokens)
        # ponytail: in-memory per-user cooldown, resets on restart; fine for one process
        self._last_used: dict[int, float] = {}

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s)", self.user, self.user.id)
        if not self.config.allowed_channel_ids:
            log.info("ALLOWED_CHANNEL_IDS is empty: S2Umi answers in every channel it can see.")

    def _allowed(self, channel: discord.abc.Messageable) -> bool:
        ids = self.config.allowed_channel_ids
        if not ids:  # empty = every channel the bot can see (Discord permissions still apply)
            return True
        return channel.id in ids or getattr(channel, "parent_id", None) in ids  # threads inherit

    def _cooldown_left(self, user_id: int) -> float:
        last = self._last_used.get(user_id)
        if last is None:
            return 0
        return max(0.0, self.config.cooldown_seconds - (time.monotonic() - last))

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        # Discord autocomplete often picks the bot's auto-created role "@S2Umi" instead of the user
        own_role = message.guild.self_role
        role_hit = own_role is not None and own_role in message.role_mentions
        if self.user not in message.mentions and not role_hit:
            return
        log.info("Mentioned by %s in #%s", message.author, message.channel)

        channel = message.channel
        perms = channel.permissions_for(message.guild.me)
        if not perms.send_messages:
            log.warning("No Send Messages permission in #%s (%s)", channel, channel.id)
            return
        missing = [
            name for name, ok in (
                ("Read Message History", perms.read_message_history),
                ("Embed Links", perms.embed_links),
            ) if not ok
        ]
        if missing:
            await self._safe_send(message, content=f"🥺 S2Umi thiếu quyền / missing permissions: **{', '.join(missing)}**")
            return

        if not self._allowed(channel):
            await self._safe_send(message, embed=make_embed(
                "Mình chưa được phép đọc kênh này nha 🥺\nI'm not allowed to read this channel.",
                color=ERROR_COLOR))
            return

        left = self._cooldown_left(message.author.id)
        if left > 0:
            await self._safe_send(message, embed=make_embed(
                f"Đợi mình {left:.0f}s nữa nha ⏳ / Please wait {left:.0f}s 💗", color=ERROR_COLOR))
            return
        self._last_used[message.author.id] = time.monotonic()

        request = re.sub(rf"<@!?{self.user.id}>", "", message.content)
        if own_role is not None:
            request = request.replace(own_role.mention, "")
        request = request.strip()
        lang = news_lang(request)
        if lang:
            await self._send_news(message, lang)
            return
        try:
            async with channel.typing():
                history = [
                    Msg(m.author.display_name, m.content, m.created_at, m.author.bot)
                    async for m in channel.history(limit=self.config.history_limit, before=message)
                ]
                history.reverse()  # history() yields newest first
                transcript, used = build_transcript(history, self.config.max_context_chars)
                answer = await self.ai.ask(self.config.system_prompt, build_user_prompt(transcript, request))
        except discord.Forbidden:
            log.warning("Forbidden reading history in #%s (%s)", channel, channel.id)
            await self._safe_send(message, content="🥺 Mình không đọc được lịch sử kênh này / can't read history here.")
            return
        except AIError as e:
            log.error("AI error: %s", e)
            text = {
                "rate_limit": "S2Umi hơi mệt rồi, thử lại sau xíu nha 💗\nI'm being rate limited, try again soon!",
                "auth": "S2Umi đang gặp lỗi cấu hình, báo admin giúp mình nha 🛠️",
            }.get(e.kind, "Ui, có lỗi khi nghĩ câu trả lời 😵 Thử lại sau nhé! / Something went wrong, try again later.")
            self._last_used.pop(message.author.id, None)  # don't punish the user for our error
            await self._safe_send(message, embed=make_embed(text, color=ERROR_COLOR))
            return

        await self._safe_send(message, embed=make_embed(
            answer, footer=f"S2Umi • đọc {used} tin nhắn • {self.config.groq_model}"))

    async def _send_news(self, message: discord.Message, lang: str) -> None:
        try:
            async with message.channel.typing():
                headlines = await fetch_headlines(self.config.news_query, lang)
        except Exception as e:  # network / HTTP / bad XML: all mean "feed unavailable"
            log.error("News fetch failed: %s", e)
            self._last_used.pop(message.author.id, None)
            await self._safe_send(message, embed=make_embed(
                "Ui, mình chưa lấy được tin tức lúc này 😵 Thử lại sau nhé! / Couldn't fetch news, try again later.",
                color=ERROR_COLOR))
            return
        if not headlines:
            await self._safe_send(message, embed=make_embed("Chưa thấy tin mới nào 🥺 / No news found."))
            return
        lines = []
        for h in headlines:
            title = discord.utils.escape_markdown(h.title).replace("[", "(").replace("]", ")")
            meta = " · ".join(x for x in (h.source, f"{h.published:%d/%m}" if h.published.year > 1 else "") if x)
            line = f"• [{title}]({h.link})\n  *{discord.utils.escape_markdown(meta)}*"
            if sum(len(x) + 1 for x in lines) + len(line) > EMBED_LIMIT - 200:  # never cut a link in half
                break
            lines.append(line)
        heading = "📰 Tin mới về Hearts2Hearts nè 💗" if lang == "vi" else "📰 Latest Hearts2Hearts news 💗"
        await self._safe_send(message, embed=make_embed(
            heading + "\n\n" + "\n".join(lines), footer="S2Umi • Google News"))

    async def _safe_send(self, message: discord.Message, **kwargs) -> None:
        try:
            await message.reply(mention_author=False, allowed_mentions=NO_PINGS, **kwargs)
        except discord.HTTPException as e:
            log.warning("Failed to reply in %s: %s", message.channel.id, e)
